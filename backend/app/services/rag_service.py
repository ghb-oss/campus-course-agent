"""课程资料 RAG：文本提取、分块、Embedding、向量入库与检索。

Embedding 策略：
- 配置了 LLM_API_KEY 时调用 OpenAI 兼容的 /embeddings 接口；
- 无 key 或调用失败时，用本地确定性哈希词向量（中英文 token，L2 归一化）。

存储/检索策略：
- 优先 Chroma PersistentClient；
- Chroma 不可用（未安装/初始化失败/维度冲突等）时，用数据库
  MaterialChunk.embedding_json 做余弦相似度检索降级。
"""

import hashlib
import io
import json
import math
import re
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import (
    CHROMA_COLLECTION_NAME,
    CHROMA_DIR,
    LOCAL_EMBEDDING_DIM,
    RAG_CHUNK_OVERLAP,
    RAG_CHUNK_SIZE,
    settings,
)
from app.models.material import CourseMaterial, MaterialChunk

# ---------------------------------------------------------------------------
# 文本提取
# ---------------------------------------------------------------------------


def extract_text(data: bytes, file_type: str) -> str:
    """从文件字节提取纯文本。file_type 为 txt/md/pdf（不带点）。"""
    file_type = file_type.lower().lstrip(".")
    if file_type == "pdf":
        return _extract_pdf_text(data)
    if file_type in ("txt", "md"):
        return _decode_text(data)
    raise ValueError(f"不支持的文件类型：{file_type}")


def extract_text_from_file(path: Path, file_type: str) -> str:
    return extract_text(Path(path).read_bytes(), file_type)


def _decode_text(data: bytes) -> str:
    for encoding in ("utf-8-sig", "gb18030"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", errors="replace")


def _extract_pdf_text(data: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    pages = []
    for page in reader.pages:
        try:
            pages.append(page.extract_text() or "")
        except Exception:
            pages.append("")
    return "\n".join(pages)


# ---------------------------------------------------------------------------
# 分块：约 600 字，重叠 100 字，尽量在段落/句子边界断开
# ---------------------------------------------------------------------------

_SEPARATORS = ("\n\n", "\n", "。", "；", ";", "，", ",", " ")


def split_text(
    text: str,
    chunk_size: int = RAG_CHUNK_SIZE,
    overlap: int = RAG_CHUNK_OVERLAP,
) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= chunk_size:
        return [text]

    overlap = max(0, min(overlap, chunk_size - 1))
    chunks: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + chunk_size, len(text))
        if end < len(text):
            # 在后半段里找最近的分隔符，避免把句子拦腰截断
            cut = -1
            for sep in _SEPARATORS:
                pos = text.rfind(sep, start + chunk_size // 2, end)
                if pos > cut:
                    cut = pos + len(sep)
            if cut > start:
                end = cut
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


# ---------------------------------------------------------------------------
# Embedding
# ---------------------------------------------------------------------------

_TOKEN_RE = re.compile(r"[a-z0-9]+|[一-鿿]")


def tokenize(text: str) -> list[str]:
    """英文/数字按词切，中文按单字切并补相邻双字组，提高召回。"""
    raw = _TOKEN_RE.findall((text or "").lower())
    tokens: list[str] = []
    prev_cjk = ""
    for tok in raw:
        tokens.append(tok)
        if len(tok) == 1 and "一" <= tok <= "鿿":
            if prev_cjk:
                tokens.append(prev_cjk + tok)
            prev_cjk = tok
        else:
            prev_cjk = ""
    return tokens


def local_embedding(text: str, dim: int = LOCAL_EMBEDDING_DIM) -> list[float]:
    """确定性哈希词向量：同一文本永远得到同一向量，已 L2 归一化。"""
    vector = [0.0] * dim
    for token in tokenize(text):
        digest = hashlib.sha256(token.encode("utf-8")).digest()
        index = int.from_bytes(digest[:4], "big") % dim
        sign = 1.0 if digest[4] % 2 == 0 else -1.0
        vector[index] += sign
    return _normalize(vector)


def _normalize(vector: list[float]) -> list[float]:
    norm = math.sqrt(sum(v * v for v in vector))
    if norm == 0:
        return vector
    return [v / norm for v in vector]


def _remote_embeddings(texts: list[str]) -> list[list[float]]:
    """调用 OpenAI 兼容 /embeddings，失败抛异常由调用方降级。"""
    import httpx

    url = settings.LLM_BASE_URL.rstrip("/") + "/embeddings"
    headers = {"Authorization": f"Bearer {settings.LLM_API_KEY}"}
    payload = {"model": settings.EMBEDDING_MODEL, "input": texts}
    with httpx.Client(timeout=30.0) as client:
        response = client.post(url, headers=headers, json=payload)
        response.raise_for_status()
        body = response.json()
    data = sorted(body["data"], key=lambda item: item["index"])
    vectors = [[float(v) for v in item["embedding"]] for item in data]
    if len(vectors) != len(texts) or not vectors or not vectors[0]:
        raise ValueError("Embedding 接口返回数据不完整")
    return [_normalize(v) for v in vectors]


def embed_texts(texts: list[str]) -> list[list[float]]:
    """批量向量化：有 key 走远程接口，失败/无 key 降级本地哈希向量。"""
    if not texts:
        return []
    if settings.LLM_API_KEY:
        try:
            return _remote_embeddings(texts)
        except Exception:
            pass  # 降级本地向量，保证上传/检索不中断
    return [local_embedding(text) for text in texts]


def embed_query(query: str) -> list[float]:
    return embed_texts([query])[0]


def cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


# ---------------------------------------------------------------------------
# Chroma（优先）—— 全部 best-effort，失败返回 None/False 由 DB 降级兜底
# ---------------------------------------------------------------------------

_chroma_collection = None
_chroma_unavailable = False


def _get_chroma_collection():
    global _chroma_collection, _chroma_unavailable
    if _chroma_collection is not None:
        return _chroma_collection
    if _chroma_unavailable:
        return None
    try:
        import chromadb

        client = chromadb.PersistentClient(path=str(CHROMA_DIR))
        _chroma_collection = client.get_or_create_collection(
            name=CHROMA_COLLECTION_NAME,
            metadata={"hnsw:space": "cosine"},
        )
    except Exception:
        _chroma_unavailable = True
        return None
    return _chroma_collection


def _chroma_id(material_id: int, chunk_index: int) -> str:
    return f"material-{material_id}-chunk-{chunk_index}"


def _add_to_chroma(
    material: CourseMaterial,
    chunks: list[MaterialChunk],
    embeddings: list[list[float]],
) -> bool:
    collection = _get_chroma_collection()
    if collection is None or not chunks:
        return False
    try:
        collection.upsert(
            ids=[chunk.chroma_id for chunk in chunks],
            embeddings=embeddings,
            documents=[chunk.content for chunk in chunks],
            metadatas=[
                {
                    "material_id": material.id,
                    "material_name": material.original_name,
                    "chunk_index": chunk.chunk_index,
                }
                for chunk in chunks
            ],
        )
        return True
    except Exception:
        return False


def delete_material_from_chroma(material_id: int) -> bool:
    """删除某资料在 Chroma 中的全部记录（best-effort）。"""
    collection = _get_chroma_collection()
    if collection is None:
        return False
    try:
        collection.delete(where={"material_id": material_id})
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# 入库：分块 -> 向量化 -> 写 DB chunks -> 写 Chroma
# ---------------------------------------------------------------------------


def index_material(db: Session, material: CourseMaterial, text: str) -> int:
    """把资料文本分块入库，返回分块数。调用方负责提交/更新 status。

    本函数只 flush 不 commit：DB 中的 chunks 是降级检索的兜底，
    Chroma 写入失败不影响入库结果。
    """
    pieces = split_text(text)
    if not pieces:
        raise ValueError("未能从文件中提取到文本内容")

    # 重新入库时先清掉旧分块与旧向量记录
    db.query(MaterialChunk).filter(MaterialChunk.material_id == material.id).delete(
        synchronize_session=False
    )
    delete_material_from_chroma(material.id)

    embeddings = embed_texts(pieces)
    chunks = [
        MaterialChunk(
            material_id=material.id,
            chunk_index=index,
            content=piece,
            embedding_json=json.dumps(embedding),
            chroma_id=_chroma_id(material.id, index),
        )
        for index, (piece, embedding) in enumerate(zip(pieces, embeddings))
    ]
    db.add_all(chunks)
    db.flush()

    _add_to_chroma(material, chunks, embeddings)
    return len(chunks)


# ---------------------------------------------------------------------------
# 检索：优先 Chroma，不足/不可用时用 DB embedding_json 余弦检索补齐
# ---------------------------------------------------------------------------


def _search_in_chroma(
    db: Session, query_vector: list[float], top_k: int
) -> list[dict]:
    collection = _get_chroma_collection()
    if collection is None:
        return []
    try:
        if collection.count() == 0:
            return []
        result = collection.query(
            query_embeddings=[query_vector],
            n_results=top_k,
            include=["documents", "metadatas", "distances"],
        )
    except Exception:
        return []

    documents = (result.get("documents") or [[]])[0]
    metadatas = (result.get("metadatas") or [[]])[0]
    distances = (result.get("distances") or [[]])[0]

    items: list[dict] = []
    for document, metadata, distance in zip(documents, metadatas, distances):
        metadata = metadata or {}
        material_id = metadata.get("material_id")
        if material_id is None:
            continue
        # 以 DB 为准过滤已删除/未入库的资料，避免 Chroma 残留记录
        material = (
            db.query(CourseMaterial)
            .filter(
                CourseMaterial.id == material_id,
                CourseMaterial.status == "indexed",
            )
            .first()
        )
        if not material:
            continue
        score = max(0.0, min(1.0, 1.0 - float(distance)))
        if score <= 0:
            continue
        items.append(
            {
                "material_id": material.id,
                "material_name": material.original_name,
                "chunk_index": int(metadata.get("chunk_index", 0)),
                "content": document or "",
                "score": round(score, 6),
            }
        )
    return items


def _search_in_db(
    db: Session, query: str, query_vector: list[float], top_k: int
) -> list[dict]:
    rows = (
        db.query(MaterialChunk, CourseMaterial.original_name)
        .join(CourseMaterial, MaterialChunk.material_id == CourseMaterial.id)
        .filter(CourseMaterial.status == "indexed")
        .all()
    )
    local_query_vector: list[float] | None = None
    scored: list[dict] = []
    for chunk, material_name in rows:
        embedding: list[float] = []
        if chunk.embedding_json:
            try:
                embedding = [float(v) for v in json.loads(chunk.embedding_json)]
            except (ValueError, TypeError):
                embedding = []
        if not embedding:
            embedding = local_embedding(chunk.content)

        if len(embedding) == len(query_vector):
            score = cosine_similarity(query_vector, embedding)
        elif len(embedding) == LOCAL_EMBEDDING_DIM:
            # 入库时走的本地向量、查询时走的远程向量（或反之）：用本地查询向量比
            if local_query_vector is None:
                local_query_vector = local_embedding(query)
            score = cosine_similarity(local_query_vector, embedding)
        else:
            continue
        if score <= 0:
            continue
        scored.append(
            {
                "material_id": chunk.material_id,
                "material_name": material_name,
                "chunk_index": chunk.chunk_index,
                "content": chunk.content,
                "score": round(score, 6),
            }
        )
    scored.sort(key=lambda item: item["score"], reverse=True)
    return scored[:top_k]


def search_materials(db: Session, query: str, top_k: int = 5) -> list[dict]:
    """检索课程资料，返回 [{material_id, material_name, chunk_index, content, score}]。"""
    query = (query or "").strip()
    if not query:
        return []
    top_k = max(1, min(int(top_k or 5), 20))

    query_vector = embed_query(query)
    items = _search_in_chroma(db, query_vector, top_k)

    if len(items) < top_k:
        # Chroma 不可用、为空或命中不足时，用 DB 余弦检索补齐并去重
        seen = {(item["material_id"], item["chunk_index"]) for item in items}
        for item in _search_in_db(db, query, query_vector, top_k):
            key = (item["material_id"], item["chunk_index"])
            if key not in seen:
                items.append(item)
                seen.add(key)
        items.sort(key=lambda item: item["score"], reverse=True)

    return items[:top_k]

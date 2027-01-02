"""课程资料管理：上传入库、分页列表、删除、检索。"""

import os
import time
import uuid
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from app.common.exceptions import BusinessException
from app.common.response import PageResponse
from app.config import MATERIAL_ALLOWED_EXTENSIONS, MATERIAL_DIR, MATERIAL_MAX_FILE_SIZE
from app.models.material import CourseMaterial, MaterialChunk
from app.models.user import User
from app.schemas.material import MaterialResponse
from app.services import rag_service

_READ_CHUNK = 1024 * 1024


def upload_material(
    db: Session, file: UploadFile, current_user: User
) -> MaterialResponse:
    """保存文件并立即分块入库；入库失败时 status=failed，文件保留可删除。"""
    if not file.filename:
        raise BusinessException(message="文件名不能为空")

    original_name = os.path.basename(file.filename)
    ext = Path(original_name).suffix.lower()
    if ext not in MATERIAL_ALLOWED_EXTENSIONS:
        raise BusinessException(message="仅支持 txt/md/pdf 格式的课程资料")
    file_type = ext.lstrip(".")

    MATERIAL_DIR.mkdir(parents=True, exist_ok=True)
    stored_name = f"{int(time.time() * 1000)}_{uuid.uuid4().hex}{ext}"
    save_path = MATERIAL_DIR / stored_name

    size = 0
    try:
        with open(save_path, "wb") as out:
            while True:
                block = file.file.read(_READ_CHUNK)
                if not block:
                    break
                size += len(block)
                if size > MATERIAL_MAX_FILE_SIZE:
                    raise BusinessException(
                        message=f"文件不能超过 {MATERIAL_MAX_FILE_SIZE // 1024 // 1024}MB"
                    )
                out.write(block)
    except BusinessException:
        save_path.unlink(missing_ok=True)
        raise
    except Exception as exc:
        save_path.unlink(missing_ok=True)
        raise BusinessException(message=f"文件保存失败：{exc}")

    if size == 0:
        save_path.unlink(missing_ok=True)
        raise BusinessException(message="文件内容不能为空")

    material = CourseMaterial(
        original_name=original_name,
        stored_name=stored_name,
        file_type=file_type,
        size=size,
        chunk_count=0,
        status="pending",
        uploaded_by=current_user.id,
    )
    db.add(material)
    db.commit()
    db.refresh(material)

    try:
        text = rag_service.extract_text_from_file(save_path, file_type)
        material.chunk_count = rag_service.index_material(db, material, text)
        material.status = "indexed"
        material.error_message = None
    except Exception as exc:
        db.rollback()
        material.chunk_count = 0
        material.status = "failed"
        material.error_message = str(exc)[:500]
    db.commit()
    db.refresh(material)
    return MaterialResponse.model_validate(material)


def list_page_materials(
    db: Session,
    page: int = 1,
    page_size: int = 10,
    keywords: str | None = None,
) -> PageResponse:
    """分页查询课程资料列表，可按文件名模糊搜索。"""
    query = db.query(CourseMaterial)
    if keywords and keywords.strip():
        query = query.filter(
            CourseMaterial.original_name.ilike(f"%{keywords.strip()}%")
        )
    total = query.count()
    rows = (
        query.order_by(CourseMaterial.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )
    return PageResponse(
        list=[MaterialResponse.model_validate(row) for row in rows], total=total
    )


def get_material(db: Session, material_id: int) -> CourseMaterial:
    material = db.query(CourseMaterial).filter(CourseMaterial.id == material_id).first()
    if not material:
        raise BusinessException(message="课程资料不存在")
    return material


def delete_material(db: Session, material_id: int) -> None:
    """删除资料：Chroma 记录、DB 分块与记录、磁盘文件一并清理。"""
    material = get_material(db, material_id)
    stored_name = material.stored_name

    rag_service.delete_material_from_chroma(material_id)
    db.query(MaterialChunk).filter(MaterialChunk.material_id == material_id).delete(
        synchronize_session=False
    )
    db.delete(material)
    db.commit()

    # 只删 MATERIAL_DIR 下的文件，防止 stored_name 被篡改后误删他处
    file_path = MATERIAL_DIR / Path(stored_name).name
    file_path.unlink(missing_ok=True)


def search_materials(db: Session, query: str, top_k: int = 5) -> list[dict]:
    """检索课程资料（委托 rag_service）。"""
    return rag_service.search_materials(db, query, top_k)

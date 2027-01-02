from pydantic_settings import BaseSettings, SettingsConfigDict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent  # 后端项目的根路径


class Settings(BaseSettings):
    DATABASE_URL: str
    JWT_SECRET_KEY: str
    JWT_EXPIRE_HOURS: int = 24
    JWT_ALGORITHM: str = "HS256"

    MCP_HOST: str = "127.0.0.1"
    MCP_PORT: int = 8001
    MCP_PATH: str = "/mcp"

    # LLM / Embedding（OpenAI 兼容接口；无 key 时 RAG 自动降级为本地哈希向量）
    LLM_BASE_URL: str = "https://api.openai.com/v1"
    LLM_API_KEY: str = ""
    LLM_MODEL: str = "gpt-4o-mini"
    EMBEDDING_MODEL: str = "text-embedding-3-small"

    # 课程资料与向量库目录（可填绝对路径或相对 backend/ 的路径）
    MATERIAL_DIR: str = "materials"
    CHROMA_DIR: str = "chroma_db"

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env", env_file_encoding="utf-8", extra="ignore"
    )


settings = Settings()

UPLOAD_DIR = BASE_DIR / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
MAX_FILE_SIZE = 100 * 1024 * 1024  # 100M


ALLOWED_EXTENSIONS = {
    ".jpg",
    ".jpeg",
    ".png",
    ".gif",
    ".webp",
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".zip",
}

STUDY_PLAN_MAX_LENGTH = 2000


def _resolve_dir(value: str) -> Path:
    """相对路径按 backend/ 解析，绝对路径原样使用。"""
    path = Path(value).expanduser()
    return path if path.is_absolute() else BASE_DIR / path


# 课程资料文件目录：backend/materials
MATERIAL_DIR = _resolve_dir(settings.MATERIAL_DIR)
MATERIAL_DIR.mkdir(parents=True, exist_ok=True)

# Chroma 持久化目录：backend/chroma_db
CHROMA_DIR = _resolve_dir(settings.CHROMA_DIR)
CHROMA_DIR.mkdir(parents=True, exist_ok=True)
CHROMA_COLLECTION_NAME = "course_materials"

# 课程资料上传限制：仅 txt/md/pdf，单文件最大 20MB
MATERIAL_ALLOWED_EXTENSIONS = {".txt", ".md", ".pdf"}
MATERIAL_MAX_FILE_SIZE = 20 * 1024 * 1024

# RAG 分块与本地降级向量参数
RAG_CHUNK_SIZE = 600
RAG_CHUNK_OVERLAP = 100
LOCAL_EMBEDDING_DIM = 384

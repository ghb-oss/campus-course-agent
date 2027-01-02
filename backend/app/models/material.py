from sqlalchemy import BigInteger, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


class CourseMaterial(Base):
    """课程资料文件：一条记录对应一个上传的 txt/md/pdf 文件。"""

    __tablename__ = "course_materials"
    __table_args__ = {"comment": "课程资料表"}

    original_name: Mapped[str] = mapped_column(
        String(255), nullable=False, comment="原始文件名"
    )
    stored_name: Mapped[str] = mapped_column(
        String(255), nullable=False, unique=True, comment="磁盘上的唯一文件名"
    )
    file_type: Mapped[str] = mapped_column(
        String(20), nullable=False, comment="文件类型：txt/md/pdf"
    )
    size: Mapped[int] = mapped_column(
        BigInteger, nullable=False, default=0, comment="文件大小（字节）"
    )
    chunk_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, comment="分块数量"
    )
    status: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        default="pending",
        comment="入库状态：pending/indexed/failed",
    )
    error_message: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="入库失败原因"
    )
    uploaded_by: Mapped[int | None] = mapped_column(
        Integer, ForeignKey("users.id"), nullable=True, comment="上传管理员ID"
    )

    chunks: Mapped[list["MaterialChunk"]] = relationship(
        back_populates="material", cascade="all, delete-orphan"
    )


class MaterialChunk(Base):
    """资料分块：保存文本块与向量（JSON 文本，兼容 SQLite/MySQL）。"""

    __tablename__ = "material_chunks"
    __table_args__ = (
        UniqueConstraint("material_id", "chunk_index", name="uq_material_chunk_index"),
        {"comment": "课程资料分块表"},
    )

    material_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("course_materials.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
        comment="资料ID",
    )
    chunk_index: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="分块序号，从0开始"
    )
    content: Mapped[str] = mapped_column(Text, nullable=False, comment="分块文本")
    # 向量以 JSON 数组文本存储，Chroma 不可用时靠它做余弦检索降级
    embedding_json: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="Embedding向量JSON"
    )
    chroma_id: Mapped[str | None] = mapped_column(
        String(100), nullable=True, unique=True, comment="Chroma中的记录ID"
    )

    material: Mapped["CourseMaterial"] = relationship(back_populates="chunks")

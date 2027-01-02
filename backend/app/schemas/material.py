from datetime import datetime

from pydantic import BaseModel, ConfigDict


class MaterialResponse(BaseModel):
    """课程资料返回数据。"""

    id: int
    original_name: str
    file_type: str
    size: int
    chunk_count: int
    status: str
    create_time: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class MaterialSearchItem(BaseModel):
    """资料检索命中的一个分块。"""

    material_id: int
    material_name: str
    chunk_index: int
    content: str
    score: float


class MaterialSearchResponse(BaseModel):
    """资料检索返回数据：{items, count}。"""

    items: list[MaterialSearchItem] = []
    count: int = 0

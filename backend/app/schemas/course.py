from pydantic import BaseModel, ConfigDict


class CourseCreaterequest(BaseModel):
    "新增课程的请求对象"

    name: str
    code: str
    description: str | None = None
    status: int = 1


class CourseUpdaterequest(BaseModel):
    "更新课程（可选）"

    name: str | None = None
    code: str | None = None
    description: str | None = None
    status: int | None = None


class Courseresponse(BaseModel):
    "课程返回数据（可选）"

    id: int
    name: str
    code: str
    description: str | None = None
    status: int
    model_config = ConfigDict(from_attributes=True)

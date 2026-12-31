# 这个文件的作用是，定义好前后端交互的数据格式，规定有哪些字段，
# 每个字段的数据类型，以及哪些是必填，哪些选填，
# 前端传来JOSN数据后，在这里进行检查，通过后将JOSN数据转为python对象
from pydantic import BaseModel, ConfigDict

# 先引入BaseModel与ConfigDict
# 前者作用是让下面的类可以继承BaseModel类，进而可以实现自动检查，后者是引入一种
# 模式，可以让


class CourseCreateRequest(BaseModel):
    "新增课程的请求对象"

    name: str
    code: str
    description: str | None = None
    status: int = 1


class CourseUpdateRequest(BaseModel):
    "更新课程（可选）"

    name: str | None = None
    code: str | None = None
    description: str | None = None
    status: int | None = None


class CourseResponse(BaseModel):
    "课程返回数据（可选）"

    id: int
    name: str
    code: str
    description: str | None = None
    status: int
    model_config = ConfigDict(from_attributes=True)
    # 作用是可以

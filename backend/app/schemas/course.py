# 这个文件的作用是，定义好前后端交互的数据格式，规定有哪些字段，
# 每个字段的数据类型，以及哪些是必填，哪些选填，
# 前端传来JOSN数据后，第一步在这里进行检查，通过后将JOSN数据转为对应的python对象
from pydantic import BaseModel, ConfigDict

# 先引入BaseModel与ConfigDict
# 前者作用是让下面的类可以继承BaseModel类，进而可以实现自动检查，后者是引入一种
# 模式，可以让


# 识别到post请求，就把JOSN封装为CourseCreateRequest对象，传入api层对应的函数
class CourseCreateRequest(BaseModel):
    "新增课程的请求对象"

    name: str
    code: str
    description: str | None = None
    status: int = 1


# 识别到put请求，就把JOSN封装为CourseUpdateRequest对象，传入api层对应的函数
class CourseUpdateRequest(BaseModel):
    "更新课程的请求对象（可选）"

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

    # pydantic类默认只认识字典，比如{"name": "高等数学"}，它能读
    # 但service层直接操作的都是数据库对象
    # 二者读取方式完全不同：字典用 row["name"]，数据库对象用 row.name。
    # 当设置可以用对象方法读数据后，pydantic类便可以读取到数据库对象的数据
    # 从而将其转化为python类，也就是CourseResponse类
    model_config = ConfigDict(from_attributes=True)

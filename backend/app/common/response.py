from typing import Any
from pydantic import BaseModel


class Response(BaseModel):
    """统一封装的返回格式"""

    # 定义一个回复类，也是Python对象，相当于在之前的数据基础上，
    # 增加code与message字段，用来向前端返回该操作是否正确执行
    # 正确有正确码，错误也有错误码，用于识别是哪方面的错误
    # 当然，返回码和消息字段是必须的，但数据字段不是必须的，可以为空
    # 因为不是所有操作都会给前端返回数据，像删除操作就不必再把删除的数据再返回了
    # 因此可以为None，并且数据类型可能多种多样，因此类型指定为Any
    code: int
    message: str
    data: Any = None

    @classmethod
    # 调用该函数只用传数据
    def success(cls, message: str = "请求成功", data: Any = None):
        return cls(code=200, message=message, data=data)

    @classmethod
    def error(cls, code: int = 500, message: str = "请求失败"):
        return cls(code=code, message=message)


class PageResponse(BaseModel):
    """分页的返回结果"""

    list: Any = []
    total: int = 0

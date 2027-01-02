from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, Query
from app.common.response import Response
from app.database import get_db
from app.dependencies.auth import get_current_admin
from app.models.user import User
from app.schemas.course import CourseCreateRequest
from app.services import course_service
from app.schemas.course import CourseUpdateRequest

# 意思是当前端传来的请求路径中有course，则在本文件的路由下面寻找方法
router = APIRouter(prefix="/courses", tags=["课程相关的API接口"])

# 当数据通过schemas校验后，来到api层，此时数据已经变成了python对象
# 再根据该请求的方法路由到要执行的函数


# get方法在路由中无需参数，因此为空字符
@router.get("")
# 下面的函数虽然是定义，但框架遇到收到GET方法会创建函数实例自动执行
# 因此只需要定义就好，函数的keywords参数是前端通过网站直接传过来的
def list_course(
    # 下面一行的意思是，关键字要么传字符串，要么不传，不传就为None
    # Query是用来告诉框架，这个参数是查询参数，默认为空，说明是按照后面的要求查询
    keywords: str | None = Query(default=None, description="按名称/编码/简介模糊查询"),
    # 下面两行是api里函数的固定格式，每个函数都要写
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    # 先调用service层的函数，传入数据库与关键字
    # 返回一个CourseResponse对象组成的列表
    # 返回列表是因为可能会返回很多数据
    # 传入数据库与参数到service层，在该层执行具体的业务操作后，用data接收返回的列表
    data = course_service.list_course(db, keywords)

    # Response类定义了数据的通用返回方法，success方法收到列表后
    # 创建Response对象并返回，因此返回的是带有成功返回码，有消息，并有数据的Response对象
    return Response.success(data=data)


# post方法在路由中无需参数，因此为空字符
@router.post("")
# 本质接收一个参数，即CourseCreateRequest对象，该参数由框架自动传入
def create_course(
    data: CourseCreateRequest,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    # 由框架传入data后，函数就可以使用data，将其传入service业务层执行业务
    # 并用course存储返回的CourseResponse对象
    course = course_service.create_course(db, data)
    # 同样的，还是需要调用Response的success方法将其封装为Response对象并返回
    return Response.success(data=course)


# put方法在路径中会将待更新的课程id作为参数，因此设置如下占位符
# 同时，在函数中也一并定义了参数和类型，如果前端没传course_id或者传的不是整数就报错


@router.put("/{course_id}")
# 该更新函数本质上传两个参数，就是多传了course_id，因为如果要更新，必须传递是更新谁
def update_course(
    course_id: int,
    data: CourseUpdateRequest,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    # 依旧是传入数据库与data，但多了课程id
    course = course_service.update_course(db, course_id, data)
    return Response.success(data=course)


# 删除操作无需传数据，只用传课程id
@router.delete("/{course_id}")
def delete_course(
    course_id: int,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    course_service.delete_course(db, course_id)
    return Response.success()

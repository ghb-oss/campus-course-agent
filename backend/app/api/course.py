from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, Query
from app.common.response import Response
from app.database import get_db
from app.dependencies.auth import get_current_admin
from app.models.user import User
from app.schemas.course import CourseCreateRequest
from app.services import course_service
from app.schemas.course import CourseUpdateRequest

router = APIRouter(prefix="/course", tags=["课程相关的API接口"])

# 当数据通过schemas校验后，来到api层，此时数据已经变成了python对象
# 再根据该请求的方法路由到要执行的函数
#


# GET方法无需参数，因此参数为空字符
@router.get("")
# 先定义该函数需要的参数，前端直接将搜索词通过网址传过来，
def list_course(
    # 下面一行的意思是，关键字要么传字符串，要么不传，不传就为None
    # Query是用来告诉框架，这个参数是查询参数，默认为空，说明是按照后面的要求查询
    keywords: str | None = Query(default=None, description="按名称/编码/简介模糊查询"),
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    data = course_service.list_course(db, keywords)
    # 传入数据库与参数到service层，并用data接收返回的对象
    return Response.success(data=data)  # 再通过函数将data返回前端


@router.post("")
def create_course(
    data: CourseCreateRequest,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    course = course_service.create_course(db, data)
    return Response.success(data=course)


@router.put("/{course_id}")
def update_course(
    course_id: int,
    data: CourseUpdateRequest,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    course = course_service.update_course(db, course_id, data)
    return Response.success(data=course)


@router.delete("/{course_id}")
def delete_course(
    course_id: int,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    course_service.delete_course(db, course_id)
    return Response.success()

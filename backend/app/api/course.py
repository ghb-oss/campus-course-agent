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

# api层的作用就是，把前端发来的参数或者是数据包，
# 通过调用service里的函数执行具体的业务逻辑
# 再返回


@router.get("")
def list_course(
    keywords: str | None = Query(default=None, description="按名称编码简介模糊查询"),
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    data = course_service.list_course(
        db, keywords
    )  # 传入数据库与参数到service层，并用data接收返回的对象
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

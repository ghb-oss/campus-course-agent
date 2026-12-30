from sqlalchemy.orm import Session
from fastapi import APIRouter, Depends, Query

from app.common.response import Response
from app.database import get_db
from app.dependencies.auth import get_current_admin
from app.models.user import User
from app.services import course_service

router= APIRouter(prefix='/course', tags=['课程相关的API接口'])

@router.get()
def list_course(
    keywords:str |None =Query(default=None,description="按名称编码简介模糊查询"),
    _: User =Depends(get_current_admin),
    db: Session=Depends(get_db),
):
    data=course_service.list_course(db,keywords)
    return Response.success(data=data)
@router.post()

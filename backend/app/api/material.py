from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.common.response import Response
from app.database import get_db
from app.dependencies.auth import get_current_admin, get_current_user
from app.models.user import User
from app.services import material_service

router = APIRouter(prefix="/materials", tags=["课程资料相关的API接口"])


@router.post("/upload")
def upload_material(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """管理员上传课程资料（txt/md/pdf），上传即分块入库。"""
    data = material_service.upload_material(db, file, current_user)
    return Response.success(data=data)


@router.get("")
def list_materials(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=10, ge=1, le=100),
    keywords: str | None = Query(default=None, description="按文件名模糊查询"),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """登录用户分页查看课程资料列表。"""
    data = material_service.list_page_materials(db, page, page_size, keywords)
    return Response.success(data=data)


@router.get("/search")
def search_materials(
    query: str = Query(..., min_length=1, description="检索关键词/问题"),
    top_k: int = Query(default=5, ge=1, le=20),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """登录用户检索课程资料，data={items:[...], count}。"""
    items = material_service.search_materials(db, query, top_k)
    return Response.success(data={"items": items, "count": len(items)})


@router.delete("/{material_id}")
def delete_material(
    material_id: int,
    _: User = Depends(get_current_admin),
    db: Session = Depends(get_db),
):
    """管理员删除课程资料（文件、分块、Chroma 记录一并删除）。"""
    material_service.delete_material(db, material_id)
    return Response.success()

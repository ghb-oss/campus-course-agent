"""FastMCP Streamable HTTP 服务。在 backend/ 下执行：python mcp_server.py"""

from typing import Annotated
from fastmcp import FastMCP
from fastmcp.server.dependencies import get_http_headers
from pydantic import Field
from app.config import settings
from app.database import SessionLocal
from app.dependencies.mcp_auth import user_id_form_authorization
from app.models.user import User
from app.schemas.study_plan import StudyPlanCreateRequest
from app.services import rag_service, study_plan_service
from app.services.schedule_service import list_schedules_as_dict

mcp = FastMCP("campus-course-agent")


def _current_user_id() -> int:
    """从当前的HTTP的请求头拿到authorization 然后解析出 user_id"""

    headers = get_http_headers() or {}
    auth = headers.get("authorization") or headers.get("Authorization")
    return user_id_form_authorization(auth)


@mcp.tool()
def get_my_schedules(
    date: Annotated[
        str | None,
        Field(
            description="可选参数，上课的日期，格式：YYYY-MM-DD，不传则返回全部的列表"
        ),
    ] = None,
) -> dict:
    """查询当前登录用户个人的课程列表"""
    try:
        user_id = _current_user_id()
        db = SessionLocal()
        try:
            items = list_schedules_as_dict(db, user_id, date)
            return {"items": items, "count": len(items)}
        finally:
            db.close()
    except Exception as exc:
        return {"error": f"查询课表失败 {exc}", "items": []}



@mcp.tool()
def search_course_materials(
    query: Annotated[str, Field(description="检索关键词或问题")],
    top_k: Annotated[int, Field(description="返回的最相关分块数量，默认5")] = 5,
) -> dict:
    """在课程资料中检索与问题最相关的内容片段（RAG）。"""
    try:
        _current_user_id()  # 仅登录用户可用，资料本身为全校共享
        db = SessionLocal()
        try:
            items = rag_service.search_materials(db, query, top_k)
            return {"items": items, "count": len(items)}
        finally:
            db.close()
    except Exception as exc:
        return {"error": f"检索课程资料失败 {exc}", "items": [], "count": 0}


@mcp.tool()
def save_study_plan(
    content: Annotated[str, Field(description="要保存的学习计划内容")],
) -> dict:
    """把学习计划保存到当前登录用户自己的学习计划中。"""
    try:
        user_id = _current_user_id()
        db = SessionLocal()
        try:
            user = db.query(User).filter(User.id == user_id, User.status == 1).first()
            if not user:
                return {"error": "登录已失效或用户已被禁用"}
            plan = study_plan_service.create_study_plan(
                db, user, StudyPlanCreateRequest(content=content)
            )
            return {
                "id": plan.id,
                "content": plan.content,
                "create_time": plan.create_time.isoformat() if plan.create_time else None,
                "message": "学习计划已保存",
            }
        finally:
            db.close()
    except Exception as exc:
        return {"error": f"保存学习计划失败 {exc}"}


if __name__ == "__main__":
    mcp.run(
        transport="http",
        host=settings.MCP_HOST,
        port=settings.MCP_PORT,
        path=settings.MCP_PATH,
        uvicorn_config={"ws": "websockets"},
    )

import asyncio
import json

from fastapi import APIRouter, Depends, Header
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.common.response import Response
from app.database import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.agent import AgentChatRequest
from app.services import agent_service

router = APIRouter(prefix="/agent", tags=["AI Agent 对话"])


@router.post("/chat")
async def chat(
    data: AgentChatRequest,
    authorization: str | None = Header(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """ReAct Agent 对话（非流式）。Authorization 会转发给 MCP 工具。"""
    result = await agent_service.chat(db, current_user, authorization, data)
    return Response.success(data=result)


def _sse(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"


@router.post("/chat/stream")
async def chat_stream(
    data: AgentChatRequest,
    authorization: str | None = Header(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """SSE 流式对话：status -> tool -> token... -> done。"""

    async def event_stream():
        yield _sse("status", {"content": "正在思考…"})
        try:
            result = await agent_service.chat(db, current_user, authorization, data)
        except Exception as exc:  # 兜底，避免前端一直转圈
            yield _sse("error", {"content": f"对话失败：{exc}"})
            return
        for tool in result.tool_calls:
            yield _sse(
                "tool",
                {"name": tool.name, "status": tool.status, "detail": tool.detail},
            )
            await asyncio.sleep(0.05)
        # 按小段推送答案，模拟流式输出
        answer = result.answer or ""
        step = 12
        for index in range(0, len(answer), step):
            yield _sse("token", {"content": answer[index : index + step]})
            await asyncio.sleep(0.02)
        yield _sse(
            "done",
            {
                "answer": answer,
                "tool_calls": [tool.model_dump() for tool in result.tool_calls],
                "sources": result.sources,
                "mode": result.mode,
            },
        )

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )

"""ReAct Agent 服务。

两种模式：
- llm：配置了 LLM_API_KEY 时，用 OpenAI 兼容接口做 ReAct 循环
  （模型思考 -> 选择工具 -> MCP 调用 -> 观察结果 -> 再思考/回答）。
- fallback：无 key 或模型调用失败时，按意图规则直接调用同一批 MCP 工具，
  保证作业演示不依赖真实 key 也能查课表、查资料、存计划。

工具优先经 MCP Client 调用（JWT 转发）；MCP server 未启动时降级为
进程内直接调用 service，功能不变，tool_calls.detail 会注明来源。
"""

import json
import re
from datetime import date, timedelta

import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models.user import User
from app.schemas.agent import AgentChatRequest, AgentChatResponse, ToolCallInfo
from app.services.mcp_client import call_mcp_tool

TOOL_DEFINITIONS = [
    {
        "type": "function",
        "function": {
            "name": "get_my_schedules",
            "description": "查询当前登录学生本人的课表，可选按日期筛选（YYYY-MM-DD）",
            "parameters": {
                "type": "object",
                "properties": {
                    "date": {"type": ["string", "null"], "description": "上课日期 YYYY-MM-DD，不传查全部"}
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_course_materials",
            "description": "在课程资料库中检索与问题相关的片段，返回带出处的原文",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "检索关键词或问题"},
                    "top_k": {"type": "integer", "description": "返回片段数，默认5"},
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_study_plan",
            "description": "把一段学习计划保存到当前登录用户的学习计划列表",
            "parameters": {
                "type": "object",
                "properties": {
                    "content": {"type": "string", "description": "学习计划内容"}
                },
                "required": ["content"],
            },
        },
    },
]

SYSTEM_PROMPT = (
    "你是校园课程智能助手。你可以调用工具查询当前学生的课表、"
    "检索课程资料、保存学习计划。涉及课表必须用 get_my_schedules，"
    "涉及课程知识先用 search_course_materials 并根据检索片段回答、注明出处，"
    "用户要求保存计划时用 save_study_plan。回答简洁、中文。"
)


async def _direct_tool(db: Session, user: User, name: str, arguments: dict) -> dict:
    """MCP server 不可用时的进程内降级实现（同一套业务逻辑）。"""
    if name == "get_my_schedules":
        from app.services.schedule_service import list_schedules_as_dict

        items = list_schedules_as_dict(db, user.id, arguments.get("date"))
        return {"items": items, "count": len(items)}
    if name == "search_course_materials":
        from app.services.rag_service import search_materials

        items = search_materials(
            db, arguments.get("query", ""), int(arguments.get("top_k") or 5)
        )
        return {"items": items, "count": len(items)}
    if name == "save_study_plan":
        from app.schemas.study_plan import StudyPlanCreateRequest
        from app.services.study_plan_service import create_study_plan

        row = create_study_plan(
            db, user, StudyPlanCreateRequest(content=arguments.get("content", ""))
        )
        return {"id": row.id, "content": row.content, "saved": True}
    return {"error": f"未知工具 {name}"}


async def execute_tool(
    db: Session,
    user: User,
    authorization: str | None,
    name: str,
    arguments: dict,
    tool_calls: list[ToolCallInfo],
) -> dict:
    """执行一个工具：优先 MCP 协议调用，失败降级直连，并记录调用状态。"""
    try:
        result = await call_mcp_tool(name, arguments, authorization)
        source = "MCP"
    except Exception:
        result = await _direct_tool(db, user, name, arguments)
        source = "本地降级（MCP server 未启动）"
    if isinstance(result, dict) and result.get("error"):
        tool_calls.append(
            ToolCallInfo(name=name, status="error", detail=f"{source}：{result['error']}")
        )
    else:
        tool_calls.append(ToolCallInfo(name=name, status="success", detail=source))
    return result if isinstance(result, dict) else {"result": result}


def _sources_from(result: dict) -> list[dict]:
    items = result.get("items") or []
    return [
        {
            "material_name": item.get("material_name", ""),
            "chunk_index": item.get("chunk_index"),
            "score": item.get("score"),
        }
        for item in items
        if isinstance(item, dict) and item.get("material_name")
    ]


async def _chat_with_llm(
    db: Session, user: User, authorization: str | None, data: AgentChatRequest
) -> AgentChatResponse:
    messages: list[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]
    for item in data.history[-10:]:
        messages.append({"role": item.role, "content": item.content})
    messages.append({"role": "user", "content": data.message})

    tool_calls: list[ToolCallInfo] = []
    sources: list[dict] = []
    base_url = (settings.LLM_BASE_URL or "https://api.openai.com/v1").rstrip("/")
    headers = {"Authorization": f"Bearer {settings.LLM_API_KEY}"}

    async with httpx.AsyncClient(timeout=60) as client:
        for _ in range(5):  # ReAct 循环上限，防死循环
            resp = await client.post(
                f"{base_url}/chat/completions",
                headers=headers,
                json={
                    "model": settings.LLM_MODEL,
                    "messages": messages,
                    "tools": TOOL_DEFINITIONS,
                    "tool_choice": "auto",
                },
            )
            resp.raise_for_status()
            message = resp.json()["choices"][0]["message"]
            calls = message.get("tool_calls") or []
            if not calls:
                return AgentChatResponse(
                    answer=message.get("content") or "（模型未返回内容）",
                    tool_calls=tool_calls,
                    sources=sources,
                    mode="llm",
                )
            messages.append(message)
            for call in calls:
                fn = call.get("function") or {}
                name = fn.get("name", "")
                try:
                    arguments = json.loads(fn.get("arguments") or "{}")
                except ValueError:
                    arguments = {}
                result = await execute_tool(
                    db, user, authorization, name, arguments, tool_calls
                )
                if name == "search_course_materials":
                    sources.extend(_sources_from(result))
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": call.get("id", name),
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )
    return AgentChatResponse(
        answer="工具调用轮次已达上限，请换个问法再试。",
        tool_calls=tool_calls,
        sources=sources,
        mode="llm",
    )


def _extract_date(message: str) -> str | None:
    match = re.search(r"\d{4}-\d{2}-\d{2}", message)
    if match:
        return match.group(0)
    if "明天" in message:
        return (date.today() + timedelta(days=1)).isoformat()
    if "今天" in message:
        return date.today().isoformat()
    return None


def _extract_plan_content(message: str) -> str:
    text = re.sub(
        r"^(请|帮我|麻烦)?\s*(保存|记下|记录|添加)?\s*(一条|一个)?\s*学习计划\s*[:：]?\s*",
        "",
        message.strip(),
    )
    return text.strip() or message.strip()


async def _chat_fallback(
    db: Session, user: User, authorization: str | None, data: AgentChatRequest
) -> AgentChatResponse:
    message = data.message.strip()
    tool_calls: list[ToolCallInfo] = []

    if "学习计划" in message and any(
        word in message for word in ("保存", "记下", "记录", "添加", "存")
    ):
        content = _extract_plan_content(message)
        result = await execute_tool(
            db, user, authorization, "save_study_plan", {"content": content}, tool_calls
        )
        if result.get("error"):
            answer = f"保存失败：{result['error']}"
        else:
            answer = f"已保存到你的学习计划：\n\n{content}"
        return AgentChatResponse(answer=answer, tool_calls=tool_calls, mode="fallback")

    if any(word in message for word in ("课表", "上课", "课程安排", "什么课", "哪节课")):
        query_date = _extract_date(message)
        result = await execute_tool(
            db,
            user,
            authorization,
            "get_my_schedules",
            {"date": query_date},
            tool_calls,
        )
        if result.get("error"):
            answer = f"查询课表失败：{result['error']}"
        else:
            items = result.get("items") or []
            if not items:
                answer = "没有查到你的课表记录" + (
                    f"（{query_date}）" if query_date else ""
                ) + "。请确认管理员已为你排课。"
            else:
                lines = [
                    f"- {item.get('date')} {item.get('period')}："
                    f"{item.get('course_name')}（{item.get('location')}）"
                    for item in items
                ]
                answer = "你的课表如下：\n" + "\n".join(lines)
        return AgentChatResponse(answer=answer, tool_calls=tool_calls, mode="fallback")

    # 其余问题先检索课程资料，按片段作答并给出处
    result = await execute_tool(
        db,
        user,
        authorization,
        "search_course_materials",
        {"query": message, "top_k": 5},
        tool_calls,
    )
    items = [i for i in (result.get("items") or []) if isinstance(i, dict)]
    if items:
        parts = ["根据课程资料检索结果：\n"]
        for item in items[:3]:
            parts.append(
                f"> {item.get('content', '').strip()}\n"
                f"> ——《{item.get('material_name', '资料')}》片段 {item.get('chunk_index')}"
            )
        answer = "\n\n".join(parts)
    elif result.get("error"):
        answer = f"资料检索失败：{result['error']}"
    else:
        answer = (
            "课程资料库里暂时没有检索到相关内容。可以先让管理员在「课程资料」页"
            "上传 txt/md/pdf 资料再问；你也可以问我「查我的课表」或"
            "「保存学习计划：……」。"
        )
    return AgentChatResponse(
        answer=answer,
        tool_calls=tool_calls,
        sources=_sources_from(result),
        mode="fallback",
    )


async def chat(
    db: Session, user: User, authorization: str | None, data: AgentChatRequest
) -> AgentChatResponse:
    if settings.LLM_API_KEY:
        try:
            return await _chat_with_llm(db, user, authorization, data)
        except Exception:
            # 模型不可用时降级，保证演示可用
            result = await _chat_fallback(db, user, authorization, data)
            result.mode = "fallback（LLM 调用失败已降级）"
            return result
    return await _chat_fallback(db, user, authorization, data)

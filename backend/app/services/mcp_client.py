"""MCP Client：后端 Agent 通过 Streamable HTTP 调用 FastMCP 工具。

JWT 转发：把前端请求带来的 Authorization 原样放进 MCP 请求头，
MCP server 再校验 token 并识别当前用户，工具只能操作本人数据。
"""

import json

from app.config import settings


def _parse_result(result) -> dict:
    """把 FastMCP Client 的返回统一成 dict。"""
    data = getattr(result, "data", None)
    if isinstance(data, dict):
        return data
    structured = getattr(result, "structured_content", None)
    if isinstance(structured, dict):
        # FastMCP 对 dict 返回值可能包一层 result
        inner = structured.get("result")
        return inner if isinstance(inner, dict) else structured
    content = getattr(result, "content", None) or []
    for block in content:
        text = getattr(block, "text", None)
        if text:
            try:
                parsed = json.loads(text)
                if isinstance(parsed, dict):
                    return parsed
            except (TypeError, ValueError):
                return {"text": text}
    if isinstance(data, str):
        try:
            parsed = json.loads(data)
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            return {"text": data}
    return {"result": data}


async def call_mcp_tool(name: str, arguments: dict, authorization: str | None) -> dict:
    """通过 MCP 协议调用一个工具；连接失败时抛异常，由上层降级处理。"""
    from fastmcp import Client
    from fastmcp.client.transports import StreamableHttpTransport

    url = f"http://{settings.MCP_HOST}:{settings.MCP_PORT}{settings.MCP_PATH}"
    headers = {}
    if authorization:
        headers["Authorization"] = authorization
    transport = StreamableHttpTransport(url, headers=headers)
    async with Client(transport, timeout=30) as client:
        result = await client.call_tool(name, arguments or {})
    return _parse_result(result)

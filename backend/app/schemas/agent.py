from typing import Any

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: str = Field(pattern="^(user|assistant|system)$")
    content: str


class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    history: list[ChatMessage] = Field(default_factory=list, max_length=20)


class ToolCallInfo(BaseModel):
    name: str
    status: str
    detail: str = ""


class AgentChatResponse(BaseModel):
    answer: str
    tool_calls: list[ToolCallInfo] = Field(default_factory=list)
    sources: list[dict[str, Any]] = Field(default_factory=list)
    mode: str = "fallback"

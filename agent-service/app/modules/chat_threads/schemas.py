from datetime import datetime
from typing import Any, Literal, Optional
from uuid import UUID

from pydantic import Field, field_validator
from app.common.schemas import BaseSchemas


class ChatThreadCreate(BaseSchemas):
    """创建会话请求"""

    title: str = Field(default="新会话", min_length=1, max_length=200)

    @field_validator("title", mode="before")
    @classmethod
    def normalize_title(cls, value: str) -> str:
        return value.strip()


class ChatThreadResponse(BaseSchemas):
    """会话响应"""

    id: UUID
    title: str
    created_at: datetime
    updated_at: datetime

class ChatMessageResponse(BaseSchemas):
    """会话消息"""

    role: Literal["user", "assistant"]
    content: str
    additional_info: Optional[dict] = None

class ChatHistoryResponse(BaseSchemas):
    """会话历史响应"""

    thread_id: UUID
    messages: list[ChatMessageResponse]
    interrupt: dict[str, Any] | None = None

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.chat_threads.models import ChatThread


class ChatThreadsRepository:

    def __init__(self, session:AsyncSession):
        self.session = session

    async def add(self, chat_thread: ChatThread) :
        self.session.add(chat_thread)

    async def list_by_user_id(self, user_id: int) -> list[ChatThread]:
        # 1. 根据user_id查询会话
        # SELECT * FROM "chat_threads"where user_id = 1
        result = await self.session.scalars(
            select(ChatThread)
            .where(ChatThread.user_id == user_id)
            .order_by(ChatThread.updated_at.desc(),
                      ChatThread.created_at.desc())
        )
        # 2. 返回列表
        return list(result.all())

    async def required_owner(self, user_id: int, id: UUID) -> ChatThread:
        """校验指定会话是否属于指定用户"""

        return await self.session.scalar(
            select(ChatThread).where(
                ChatThread.user_id == user_id,
                ChatThread.id == id
            )
        )

    async def delete(self, chat_thread: ChatThread) -> None:
        await self.session.delete(chat_thread)



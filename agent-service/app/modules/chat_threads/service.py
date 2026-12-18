from langchain_core.messages import HumanMessage, ChatMessage, AIMessage
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession

from .exceptions import ChatThreadNotFoundError
from .models import ChatThread
from .repository import ChatThreadsRepository
from .schemas import ChatMessageResponse, ChatHistoryResponse


class ChatThreadService:

    def __init__(self, session: AsyncSession, agent: CompiledStateGraph):
        self.session = session
        self.repository = ChatThreadsRepository(session)
        self.agent = agent

    async def add(self, user_id: int , title: str):
        try:
            chat_thread = ChatThread(user_id=user_id, title=title)
            await self.repository.add(chat_thread)
            await self.session.commit()
            await self.session.refresh(chat_thread)
            return chat_thread
        except Exception:
            await self.session.rollback()
            raise

    async def list_by_user(self, user_id: int):
        return await self.repository.list_by_user_id(user_id)

    async def delete(self, user_id: int, thread_id: str):
        try:
            # 1. 查询会话，校验会话是否属于用户
            chat_thread = await self.repository.required_owner(user_id, thread_id)
            if not chat_thread:
                raise ChatThreadNotFoundError
            # 2. 删除会话历史
            await self.agent.checkpointer.adelete_thread(thread_id)
            # 3. 删除会话
            await self.repository.delete(chat_thread)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise

    async def rename(self, user_id: int, id: str, title: str):
        try:
            # 1. 查询会话，校验会话是否属于用户
            chat_thread = await self.repository.required_owner(user_id, id)
            if not chat_thread:
                raise ChatThreadNotFoundError

            # 2. 修改会话名
            chat_thread.title = title

            await self.session.commit()
            await self.session.refresh(chat_thread)

            return chat_thread
        except Exception:
            await self.session.rollback()
            raise

    async def get_chat_history(self, user_id: int, thread_id: str):
        # 1. 校验当前会话是否属于当前用户
        chat_thread = await self.repository.required_owner(user_id, thread_id)
        if not chat_thread:
            raise ChatThreadNotFoundError

        # 2. 查询会话历史
        config = {"configurable": {"thread_id": thread_id}}
        state_snapshot = await self.agent.aget_state(config)
        additional_infos = state_snapshot.values.get("additional_info", {})

        # 3. 封装历史消息
        messages = []
        for message in state_snapshot.values.get("messages", []):
            if isinstance(message, HumanMessage):
                role = "user"
            elif isinstance(message, AIMessage):
                role = "assistant"
            else: continue


            if message.text:
                messages.append(
                    ChatMessageResponse(
                        role=role,
                        content=message.text,
                        additional_info=additional_infos.get(message.id),
                    )
                )
        # 5.处理interrupt
        interrupts = None
        if hasattr(state_snapshot, 'interrupts') and state_snapshot.interrupts:
            interrupts = state_snapshot.interrupts
        elif hasattr(state_snapshot, 'tasks') and state_snapshot.tasks:
            for task in state_snapshot.tasks:
                if hasattr(task, 'interrupts') and task.interrupts:
                    interrupts = task.interrupts
                    break

        return ChatHistoryResponse(
            thread_id=thread_id,
            messages=messages,
            interrupt=interrupts[0].value if interrupts else None
        )








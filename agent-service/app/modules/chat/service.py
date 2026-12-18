from fastapi.sse import ServerSentEvent
from langchain_core.messages import HumanMessage, AIMessage
from langgraph.graph.state import CompiledStateGraph
from sqlalchemy.ext.asyncio import AsyncSession
from langgraph.types import Command
from langgraph.stream import CustomTransformer

from app.agents.schemas import AdditionalInfo, InsuranceAgentContext
from app.modules.chat.schemas import ChatRequest
from app.modules.chat_threads.exceptions import (
    ChatThreadInterruptedError,
    ChatThreadNotFoundError,
)
from app.modules.chat_threads.repository import ChatThreadsRepository

from app.core.logging import get_logger
logger = get_logger(__name__)
class ChatService:
    def __init__(self, session: AsyncSession, agent: CompiledStateGraph):
        self.repository = ChatThreadsRepository(session)
        self.agent = agent

    async def chat_stream(
        self,
        user_id: int,
        request: ChatRequest,
    ) -> str:
        # 1.校验会话是否属于当前用户
        thread = await self.repository.required_owner(
            user_id,
            request.thread_id,
        )
        if thread is None:
            raise ChatThreadNotFoundError

        config = {
            "configurable": {
                "thread_id": str(request.thread_id),
                "user_id": user_id,
            }
        }

        # 2.调用Agent
        # 2.1.准备Agent输入
        if request.decision is not None:
            _input = Command(resume=request.decision)
        else:
            snapshot = await self.agent.aget_state(config)
            if self._has_pending_interrupt(snapshot):
                raise ChatThreadInterruptedError
            _input = {"messages": [HumanMessage(content=request.message)]}
        # 2.3. 运行时上下文传入user.id
        context = InsuranceAgentContext(user_id=user_id)
        # 2.2.使用v3协议获取异步事件流
        stream = await self.agent.astream_events(
            _input,
            config,
            version="v3",
            context=context,
            transformers=[CustomTransformer],
        )

        # 2.2.1.记录AIMessage的ID和引用信息
        final_message_id: str | None = None
        additional_info: AdditionalInfo = {}

        async for event in stream:
            logger.info(event)
            method = event['method']
            # 判断事件类型，可以是messages、interrupts等等
            if method == 'messages':
                data = event['params']['data'][0]
                if isinstance(data, AIMessage):
                    yield ServerSentEvent(data=data.content, event="message")
                elif data.get('delta') and data['delta'].get('text'):
                    yield ServerSentEvent(data=data['delta'].get('text'), event="message")
                elif data.get('event') == 'message-start' and data.get('id'):
                    # 第一个消息片段会传递Message的id
                    final_message_id = data.get('id')

            if method == 'custom':
                data = event["params"]["data"]
                if isinstance(data, dict) and data.get("type") == "additional_info":
                    additional_info = data.get("data", {})
                    yield ServerSentEvent(data=additional_info, event="additional_info")

        interrupts = await stream.interrupts()
        for item in interrupts:
            yield ServerSentEvent(data=item.value, event="interrupt")
            
        if final_message_id and additional_info:
            # 将additional_info更新到state中
            await self.agent.aupdate_state(
                config,
                {"additional_info": {final_message_id: additional_info}}
            )
        # 2.6.返回结束标识
        yield ServerSentEvent(data="[DONE]", event="done")

    @staticmethod
    def _has_pending_interrupt(snapshot) -> bool:
        if getattr(snapshot, "interrupts", None):
            return True
        for task in getattr(snapshot, "tasks", ()) or ():
            if getattr(task, "interrupts", None):
                return True
        return False

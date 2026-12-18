import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from langchain_core.messages import AIMessage, HumanMessage

from app.agents.tools import query_candidate_products, query_product_clause
from app.modules.chat.schemas import ChatRequest
from app.modules.chat.service import ChatService
from app.modules.chat_threads.exceptions import ChatThreadInterruptedError
from app.modules.chat_threads.repository import ChatThreadsRepository
from app.modules.chat_threads.service import ChatThreadService


class ChatHistoryInterruptTests(unittest.IsolatedAsyncioTestCase):
    async def test_history_returns_pending_interrupt(self):
        thread_id = uuid4()
        interrupt = {
            "plan": {"plan_name": "测试方案", "items": []},
            "confirm_info": "是否确认保存？",
            "action": ["approve", "reject"],
        }
        snapshot = SimpleNamespace(
            values={
                "messages": [HumanMessage(content="帮我规划"), AIMessage(content="请确认方案")],
                "additional_info": {},
            },
            interrupts=[SimpleNamespace(value=interrupt)],
            tasks=[],
        )
        agent = SimpleNamespace(aget_state=AsyncMock(return_value=snapshot))
        service = ChatThreadService(session=object(), agent=agent)
        service.repository = SimpleNamespace(required_owner=AsyncMock(return_value=object()))

        response = await service.get_chat_history(1, str(thread_id))
        payload = response.model_dump(mode="json")

        self.assertEqual(payload["interrupt"], interrupt)
        self.assertEqual(len(payload["messages"]), 2)
        self.assertEqual(payload["messages"][0]["role"], "user")
        self.assertEqual(payload["messages"][1]["role"], "assistant")


class ChatInterruptGuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_normal_message_is_rejected_while_interrupt_is_pending(self):
        snapshot = SimpleNamespace(
            values={"messages": []},
            interrupts=[SimpleNamespace(value={"plan": {}, "confirm_info": "确认？", "action": ["approve", "reject"]})],
            tasks=[],
        )
        agent = SimpleNamespace(
            aget_state=AsyncMock(return_value=snapshot),
            astream_events=AsyncMock(),
        )
        service = ChatService(session=object(), agent=agent)
        request = ChatRequest(thread_id=uuid4(), message="你好")

        with patch.object(
            ChatThreadsRepository,
            "required_owner",
            new=AsyncMock(return_value=object()),
        ):
            generator = service.chat_stream(1, request)
            with self.assertRaises(ChatThreadInterruptedError):
                await anext(generator)

        agent.astream_events.assert_not_awaited()


class ToolFailureTests(unittest.IsolatedAsyncioTestCase):
    async def test_clause_tool_returns_tool_result_instead_of_raising(self):
        import app.rag as rag

        with patch.object(
            rag.retriever,
            "retrieve",
            new=AsyncMock(side_effect=ConnectionError("Ollama unavailable")),
        ):
            result = await query_product_clause.ainvoke(
                {"query": "等待期多久", "k": 3, "product_id": 6}
            )

        self.assertIsInstance(result, str)
        self.assertIn("暂时不可用", result)
        self.assertIn("不要编造", result)

    async def test_candidate_product_tool_returns_tool_result_instead_of_raising(self):
        from app.modules.product.service import ProductService

        with patch.object(
            ProductService,
            "list_candidates",
            new=AsyncMock(side_effect=RuntimeError("database unavailable")),
        ):
            result = await query_candidate_products.ainvoke(
                {"categories": ["medical"], "limit_per_category": 3}
            )

        self.assertIn('"error"', result)
        self.assertIn("暂时失败", result)


if __name__ == "__main__":
    unittest.main()

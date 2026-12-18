import unittest
from datetime import datetime, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from langchain_core.messages import HumanMessage

from app.agents.orchestrator import fallback_node, human_handoff_node
from app.modules.chat.schemas import ChatRequest
from app.modules.chat.service import ChatService
from app.modules.chat_threads.repository import ChatThreadsRepository
from app.modules.handoff.service import HandoffService


class FakeContextManager:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, *_args):
        return None


class FakeSession:
    def __init__(self):
        self.added = []
        self.commits = 0
        self.rollbacks = 0

    def add(self, obj):
        self.added.append(obj)

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def refresh(self, obj):
        if obj.id is None:
            obj.id = uuid4()
        if obj.created_at is None:
            obj.created_at = datetime.now(timezone.utc)
        if obj.updated_at is None:
            obj.updated_at = datetime.now(timezone.utc)


class HandoffServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_create_request_persists_message_and_status(self):
        session = FakeSession()
        thread_id = uuid4()
        request = await HandoffService(session).create_request(7, thread_id, "我要投诉")

        self.assertIs(request, session.added[0])
        self.assertEqual(request.user_id, 7)
        self.assertEqual(request.thread_id, thread_id)
        self.assertEqual(request.user_message, "我要投诉")
        self.assertEqual(request.status, "pending")
        self.assertIsNotNone(request.id)
        self.assertEqual(session.commits, 1)
        self.assertEqual(session.rollbacks, 0)


class HumanHandoffNodeTests(unittest.IsolatedAsyncioTestCase):
    async def test_records_request_and_returns_ticket_id(self):
        ticket_id = uuid4()
        thread_id = uuid4()
        with patch(
            "app.agents.orchestrator.AsyncSessionFactory",
            return_value=FakeContextManager(),
        ), patch(
            "app.agents.orchestrator.HandoffService.create_request",
            new=AsyncMock(return_value=SimpleNamespace(id=ticket_id)),
        ) as create_request:
            result = await human_handoff_node(
                {"messages": [HumanMessage(content="我要投诉，请转人工")]},
                {"configurable": {"thread_id": str(thread_id), "user_id": 7}},
            )

        create_request.assert_awaited_once_with(
            user_id=7,
            thread_id=thread_id,
            user_message="我要投诉，请转人工",
        )
        message = result["messages"][0].content
        self.assertIn(str(ticket_id)[:8].upper(), message)
        self.assertIn("尚未接入实时人工坐席", message)

    async def test_missing_user_id_does_not_write(self):
        with patch(
            "app.agents.orchestrator.HandoffService.create_request",
            new=AsyncMock(),
        ) as create_request:
            result = await human_handoff_node(
                {"messages": [HumanMessage(content="转人工")]},
                {"configurable": {"thread_id": str(uuid4())}},
            )
        create_request.assert_not_awaited()
        self.assertIn("无法确认登录用户", result["messages"][0].content)

    async def test_database_failure_returns_safe_message(self):
        with patch(
            "app.agents.orchestrator.AsyncSessionFactory",
            return_value=FakeContextManager(),
        ), patch(
            "app.agents.orchestrator.HandoffService.create_request",
            new=AsyncMock(side_effect=RuntimeError("database down")),
        ):
            result = await human_handoff_node(
                {"messages": [HumanMessage(content="转人工")]},
                {"configurable": {"thread_id": str(uuid4()), "user_id": 7}},
            )
        self.assertIn("提交失败", result["messages"][0].content)


class FallbackNodeTests(unittest.TestCase):
    def test_fallback_guides_user_to_supported_topics(self):
        result = fallback_node({"messages": []})
        message = result["messages"][0].content
        self.assertIn("产品咨询", message)
        self.assertIn("方案规划", message)
        self.assertIn("理赔", message)
        self.assertIn("转人工客服", message)


class EmptyStream:
    def __aiter__(self):
        return self

    async def __anext__(self):
        raise StopAsyncIteration

    async def interrupts(self):
        return []


class ChatServiceConfigTests(unittest.IsolatedAsyncioTestCase):
    async def test_chat_stream_passes_user_id_for_handoff_node(self):
        agent = SimpleNamespace(
            aget_state=AsyncMock(
                return_value=SimpleNamespace(values={"messages": [], "additional_info": {}}, interrupts=[], tasks=[])
            ),
            astream_events=AsyncMock(return_value=EmptyStream()),
        )
        service = ChatService(session=object(), agent=agent)
        request = ChatRequest(thread_id=uuid4(), message="我要转人工")

        with patch.object(
            ChatThreadsRepository,
            "required_owner",
            new=AsyncMock(return_value=object()),
        ):
            events = [event async for event in service.chat_stream(7, request)]

        self.assertTrue(events)
        call = agent.astream_events.await_args
        config = call.args[1] if len(call.args) > 1 else call.kwargs["config"]
        configurable = config["configurable"]
        self.assertEqual(configurable["user_id"], 7)
        self.assertEqual(configurable["thread_id"], str(request.thread_id))


if __name__ == "__main__":
    unittest.main()

import unittest
from types import SimpleNamespace
from uuid import uuid4

from app.modules.chat_threads.models import ChatThread
from app.modules.chat_threads.service import ChatThreadService


class FakeSession:
    """模拟认证依赖已经开启了事务的 Session，不应再次 begin。"""

    def __init__(self):
        self.commits = 0
        self.rollbacks = 0
        self.refreshes = 0

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1

    async def refresh(self, _model):
        self.refreshes += 1


class FakeRepository:
    def __init__(self, thread: ChatThread | None = None):
        self.thread = thread
        self.added = None
        self.deleted = None

    async def add(self, thread):
        self.added = thread
        self.thread = thread

    async def required_owner(self, user_id, thread_id):
        if self.thread and self.thread.user_id == user_id and str(self.thread.id) == str(thread_id):
            return self.thread
        return None

    async def delete(self, thread):
        self.deleted = thread
        self.thread = None


class FakeCheckpointer:
    def __init__(self):
        self.deleted_ids = []

    async def adelete_thread(self, thread_id):
        self.deleted_ids.append(thread_id)


class ChatThreadServiceTransactionTests(unittest.IsolatedAsyncioTestCase):
    async def test_add_commits_existing_request_transaction(self):
        session = FakeSession()
        thread = ChatThread(user_id=1, title="保险咨询")
        repository = FakeRepository()
        service = ChatThreadService(session, SimpleNamespace(checkpointer=FakeCheckpointer()))
        service.repository = repository

        result = await service.add(1, "保险咨询")

        self.assertIs(result, repository.added)
        self.assertEqual(session.commits, 1)
        self.assertEqual(session.refreshes, 1)
        self.assertEqual(session.rollbacks, 0)

    async def test_rename_and_delete_commit_without_nested_begin(self):
        session = FakeSession()
        thread = ChatThread(id=uuid4(), user_id=1, title="旧标题")
        repository = FakeRepository(thread)
        checkpointer = FakeCheckpointer()
        service = ChatThreadService(session, SimpleNamespace(checkpointer=checkpointer))
        service.repository = repository

        renamed = await service.rename(1, str(thread.id), "新标题")
        self.assertEqual(renamed.title, "新标题")
        self.assertEqual(session.commits, 1)

        await service.delete(1, str(thread.id))
        self.assertEqual(session.commits, 2)
        self.assertEqual(session.rollbacks, 0)
        self.assertEqual(repository.deleted, thread)
        self.assertEqual(checkpointer.deleted_ids, [str(thread.id)])


if __name__ == "__main__":
    unittest.main()

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.handoff.models import HumanHandoffRequest


class HandoffService:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def create_request(
        self,
        user_id: int,
        thread_id: UUID | None,
        user_message: str,
    ) -> HumanHandoffRequest:
        request = HumanHandoffRequest(
            user_id=user_id,
            thread_id=thread_id,
            user_message=user_message[:4000],
            status="pending",
        )
        try:
            self.session.add(request)
            await self.session.commit()
            await self.session.refresh(request)
            return request
        except Exception:
            await self.session.rollback()
            raise

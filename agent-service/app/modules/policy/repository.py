from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.policy.models import Policy


class PolicyRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_by_user(self, user_id: int, status: str | None = None) -> list[Policy]:
        statement = (
            select(Policy)
            .where(Policy.user_id == user_id)
            .options(selectinload(Policy.product))
            .order_by(Policy.effective_at.desc(), Policy.created_at.desc())
        )
        if status:
            statement = statement.where(Policy.status == status)
        result = await self.session.scalars(statement)
        return list(result.all())

    async def get_by_id_for_user(self, policy_id: UUID, user_id: int) -> Policy | None:
        return await self.session.scalar(
            select(Policy)
            .where(
                Policy.id == policy_id,
                Policy.user_id == user_id,
            )
            .options(selectinload(Policy.product))
        )

    async def get_by_plan_item_id(self, plan_item_id: UUID) -> Policy | None:
        return await self.session.scalar(
            select(Policy).where(Policy.plan_item_id == plan_item_id)
        )

    async def add(self, policy: Policy) -> None:
        self.session.add(policy)

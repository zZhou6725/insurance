from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.order.models import Order


class OrderRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_by_user(self, user_id: int) -> list[Order]:
        result = await self.session.scalars(
            select(Order)
            .where(Order.user_id == user_id)
            .order_by(Order.created_at.desc(), Order.id.desc())
        )
        return list(result.all())

    async def get_by_id_for_user(self, order_id, user_id: int) -> Order | None:
        return await self.session.scalar(
            select(Order).where(Order.id == order_id, Order.user_id == user_id)
        )

    async def get_by_idempotency_key(self, idempotency_key: str) -> Order | None:
        return await self.session.scalar(
            select(Order).where(Order.idempotency_key == idempotency_key)
        )

    async def add(self, order: Order) -> None:
        self.session.add(order)

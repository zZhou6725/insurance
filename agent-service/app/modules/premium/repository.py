from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.premium.models import (
    InsurerApiAdapter,
    PremiumQuote,
    ProductPricingBinding,
    ProductPricingSchema,
)


class PricingSchemaRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_active_for_product(self, product_id: int) -> ProductPricingSchema | None:
        return await self.session.scalar(
            select(ProductPricingSchema)
            .where(
                ProductPricingSchema.product_id == product_id,
                ProductPricingSchema.status == "active",
            )
            .order_by(
                ProductPricingSchema.activated_at.desc().nullslast(),
                ProductPricingSchema.created_at.desc(),
            )
            .limit(1)
        )


class PricingBindingRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def get_active_binding(
        self,
        product_id: int,
        scenario: str,
    ) -> ProductPricingBinding | None:
        return await self.session.scalar(
            select(ProductPricingBinding)
            .join(ProductPricingBinding.pricing_schema)
            .join(ProductPricingBinding.adapter)
            .where(
                ProductPricingBinding.product_id == product_id,
                ProductPricingBinding.status == "active",
                ProductPricingSchema.status == "active",
                ProductPricingSchema.scenario == scenario,
                InsurerApiAdapter.status == "active",
            )
            .options(
                selectinload(ProductPricingBinding.pricing_schema),
                selectinload(ProductPricingBinding.adapter),
            )
            .order_by(
                ProductPricingSchema.activated_at.desc().nullslast(),
                ProductPricingSchema.created_at.desc(),
                ProductPricingBinding.created_at.desc(),
            )
            .limit(1)
        )


class PremiumQuoteRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def add(self, quote: PremiumQuote) -> None:
        self.session.add(quote)

    async def get_by_ids(self, quote_ids: list) -> list[PremiumQuote]:
        if not quote_ids:
            return []
        result = await self.session.scalars(
            select(PremiumQuote).where(PremiumQuote.id.in_(quote_ids))
        )
        return list(result.all())

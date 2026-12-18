from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.premium.schemas import (
    PremiumCalculateRequest,
    PremiumQuoteResponse,
    PricingSchemaResponse,
)
from app.modules.premium.service import PricingService


router = APIRouter(prefix="/api/v1", tags=["保费试算"])


def get_pricing_service(session: AsyncSession = Depends(get_session)) -> PricingService:
    return PricingService(session)


@router.get(
    "/products/{product_id}/pricing-schema",
    response_model=PricingSchemaResponse,
    response_model_by_alias=True,
    summary="查询产品保费试算模板",
)
async def get_pricing_schema(
    product_id: int,
    service: PricingService = Depends(get_pricing_service),
) -> PricingSchemaResponse:
    return await service.get_pricing_schema(product_id)


@router.post(
    "/premium/calculate",
    response_model=PremiumQuoteResponse,
    summary="模拟保费试算",
)
async def calculate_premium(
    payload: PremiumCalculateRequest,
    service: PricingService = Depends(get_pricing_service),
) -> PremiumQuoteResponse:
    return await service.calculate(payload)

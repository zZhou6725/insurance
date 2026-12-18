from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.auth.dependencies import CurrentUserId
from app.modules.order.schemas import OrderCreateRequest, OrderListResponse, OrderResponse
from app.modules.order.service import OrderService


router = APIRouter(prefix="/api/v1/orders", tags=["订单"])


def get_order_service(session: AsyncSession = Depends(get_session)) -> OrderService:
    return OrderService(session)


@router.get("", response_model=OrderListResponse, summary="查询订单列表")
async def list_orders(
    user_id: CurrentUserId,
    service: OrderService = Depends(get_order_service),
) -> OrderListResponse:
    return await service.list_orders(user_id)


@router.post("", response_model=OrderResponse, summary="创建订单")
async def create_order(
    payload: OrderCreateRequest,
    user_id: CurrentUserId,
    service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    return await service.create_order(user_id, payload)


@router.get("/{order_id}", response_model=OrderResponse, summary="查询订单详情")
async def get_order(
    order_id: UUID,
    user_id: CurrentUserId,
    service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    return await service.get_order(order_id, user_id)


@router.post("/{order_id}/cancel", response_model=OrderResponse, summary="取消订单")
async def cancel_order(
    order_id: UUID,
    user_id: CurrentUserId,
    service: OrderService = Depends(get_order_service),
) -> OrderResponse:
    return await service.cancel_order(order_id, user_id)

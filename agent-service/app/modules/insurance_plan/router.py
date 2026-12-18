from uuid import UUID

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.auth.dependencies import CurrentUserId
from app.modules.insurance_plan.schemas import (
    InsurancePlanListResponse,
    InsurancePlanResponse,
    InsurancePlanSaveRequest,
)
from app.modules.insurance_plan.service import InsurancePlanService


router = APIRouter(prefix="/api/v1/insurance-plans", tags=["保险方案"])


def get_plan_service(session: AsyncSession = Depends(get_session)) -> InsurancePlanService:
    return InsurancePlanService(session)


@router.get("", response_model=InsurancePlanListResponse, summary="查询保险方案列表")
async def list_insurance_plans(
    user_id: CurrentUserId,
    service: InsurancePlanService = Depends(get_plan_service),
) -> InsurancePlanListResponse:
    return await service.list_plans(user_id)


@router.get("/current", response_model=InsurancePlanResponse, summary="查询当前保险方案")
async def get_current_insurance_plan(
    user_id: CurrentUserId,
    service: InsurancePlanService = Depends(get_plan_service),
) -> InsurancePlanResponse:
    return await service.get_current_plan(user_id)


@router.put("/current", response_model=InsurancePlanResponse, summary="保存当前保险方案")
async def save_current_insurance_plan(
    payload: InsurancePlanSaveRequest,
    user_id: CurrentUserId,
    service: InsurancePlanService = Depends(get_plan_service),
) -> InsurancePlanResponse:
    return await service.save_current_plan(user_id, payload)


@router.get("/{plan_id}", response_model=InsurancePlanResponse, summary="按 ID 查询保险方案")
async def get_insurance_plan(
    plan_id: UUID,
    user_id: CurrentUserId,
    service: InsurancePlanService = Depends(get_plan_service),
) -> InsurancePlanResponse:
    return await service.get_plan(plan_id, user_id)


@router.patch(
    "/{plan_id}/items/{item_id}/insured",
    response_model=InsurancePlanResponse,
    summary="标记方案项已投保",
)
async def mark_insurance_plan_item_insured(
    plan_id: UUID,
    item_id: UUID,
    user_id: CurrentUserId,
    service: InsurancePlanService = Depends(get_plan_service),
) -> InsurancePlanResponse:
    return await service.mark_item_insured(plan_id, item_id, user_id)

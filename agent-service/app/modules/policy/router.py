from uuid import UUID

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.infra.database import get_session
from app.modules.auth.dependencies import CurrentUserId
from app.modules.policy.schemas import PolicyListResponse, PolicyResponse
from app.modules.policy.service import PolicyService


router = APIRouter(prefix="/api/v1/policies", tags=["保单"])


def get_policy_service(session: AsyncSession = Depends(get_session)) -> PolicyService:
    return PolicyService(session)


@router.get("", response_model=PolicyListResponse, summary="查询保单列表")
async def list_policies(
    user_id: CurrentUserId,
    status: str = Query(default="active", description="保单状态，传 all 查询全部"),
    service: PolicyService = Depends(get_policy_service),
) -> PolicyListResponse:
    return await service.list_policies(user_id, status)


@router.get("/{policy_id}", response_model=PolicyResponse, summary="查询保单详情")
async def get_policy(
    policy_id: UUID,
    user_id: CurrentUserId,
    service: PolicyService = Depends(get_policy_service),
) -> PolicyResponse:
    return await service.get_policy(policy_id, user_id)

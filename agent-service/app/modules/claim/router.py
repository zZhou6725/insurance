from uuid import UUID

from fastapi import APIRouter, Depends, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import APP_ROOT
from app.infra.database import get_session
from app.modules.auth.dependencies import CurrentUserId
from app.modules.claim.exceptions import ApplicationFormNotFoundError
from app.modules.claim.schemas import ClaimGuideResponse, ClaimListResponse, ClaimResponse
from app.modules.claim.service import ClaimService


router = APIRouter(prefix="/api/v1", tags=["理赔"])

APPLICATION_FORM_PATH = APP_ROOT / "data" / "claim-guides" / "application-form.pdf"


def get_claim_service(session: AsyncSession = Depends(get_session)) -> ClaimService:
    return ClaimService(session)


@router.get(
    "/claim-guides/application-form",
    summary="下载理赔申请表",
    responses={200: {"content": {"application/pdf": {}}}},
)
async def download_claim_application_form() -> FileResponse:
    if not APPLICATION_FORM_PATH.is_file():
        raise ApplicationFormNotFoundError
    return FileResponse(
        path=APPLICATION_FORM_PATH,
        media_type="application/pdf",
        filename="claim-application-form.pdf",
    )


@router.get("/claims", response_model=ClaimListResponse, summary="查询理赔记录列表")
async def list_claims(
    user_id: CurrentUserId,
    policy_id: UUID | None = Query(default=None),
    status: str | None = Query(default=None),
    service: ClaimService = Depends(get_claim_service),
) -> ClaimListResponse:
    return await service.list_claims(user_id, policy_id, status)


@router.get("/claims/{claim_id}", response_model=ClaimResponse, summary="查询理赔详情")
async def get_claim(
    claim_id: UUID,
    user_id: CurrentUserId,
    service: ClaimService = Depends(get_claim_service),
) -> ClaimResponse:
    return await service.get_claim(claim_id, user_id)


@router.get(
    "/claim-guides/{policy_id}",
    response_model=ClaimGuideResponse,
    summary="查询理赔指引",
)
async def get_claim_guide(
    policy_id: UUID,
    user_id: CurrentUserId,
    service: ClaimService = Depends(get_claim_service),
) -> ClaimGuideResponse:
    return await service.get_claim_guide(policy_id, user_id)

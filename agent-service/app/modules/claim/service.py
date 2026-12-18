from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.claim.exceptions import ClaimNotFoundError
from app.modules.claim.models import Claim
from app.modules.claim.repository import ClaimRepository
from app.modules.claim.schemas import (
    ClaimGuideMaterial,
    ClaimGuideResponse,
    ClaimGuideStep,
    ClaimListResponse,
    ClaimPolicySummary,
    ClaimResponse,
)
from app.modules.policy.exceptions import PolicyNotFoundError
from app.modules.policy.repository import PolicyRepository


CLAIM_APPLICATION_FORM_URI = "/api/v1/claim-guides/application-form"

CLAIM_STATUS_MESSAGES = {
    "submitted": "理赔申请已提交，等待保险公司受理。",
    "reviewing": "保险公司正在审核材料，可能要求补充资料。",
    "approved": "理赔申请已通过审核，等待赔付处理。",
    "rejected": "理赔申请未通过，请以保险公司的正式通知为准。",
    "paid": "理赔款已支付，请注意查收。",
}


class ClaimService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = ClaimRepository(session)
        self.policies = PolicyRepository(session)

    async def list_claims(
        self,
        user_id: int,
        policy_id: UUID | None = None,
        status: str | None = None,
    ) -> ClaimListResponse:
        claims = await self.repository.list_by_user(user_id, policy_id, status)
        return ClaimListResponse(items=[self._to_response(claim) for claim in claims])

    async def get_claim(self, claim_id: UUID, user_id: int) -> ClaimResponse:
        claim = await self.repository.get_by_id_for_user(claim_id, user_id)
        if claim is None:
            raise ClaimNotFoundError
        return self._to_response(claim)

    async def get_claim_guide(self, policy_id: UUID, user_id: int) -> ClaimGuideResponse:
        policy = await self.policies.get_by_id_for_user(policy_id, user_id)
        if policy is None:
            raise PolicyNotFoundError

        product = policy.product
        product_name = product.name if product is not None else f"保险产品 #{policy.product_id}"
        category = product.category if product is not None else ""
        materials = [
            ClaimGuideMaterial(
                name="理赔申请书",
                required=True,
                remark="可下载教学版申请表参考填写。",
            )
        ]
        category_materials = {
            "medical": [
                ("医疗费用发票和费用清单", "提供原件或承保公司认可的有效凭证。"),
                ("病历、诊断证明", "以承保公司实际要求为准。"),
            ],
            "accident": [
                ("事故证明或相关记录", "如交通事故、意外事故的证明材料。"),
                ("医疗费用票据及费用清单", "涉及意外医疗费用时提供。"),
            ],
            "critical_illness": [
                ("诊断证明及病理检查报告", "用于证明达到条款约定的疾病条件。"),
                ("相关检查报告", "以承保公司实际要求为准。"),
            ],
            "life": [
                ("身故或伤残证明", "按保单责任及承保公司要求提供。"),
                ("受益人或法定继承人身份证明", "涉及身故责任时提供。"),
            ],
        }
        for name, remark in category_materials.get(category, []):
            materials.append(ClaimGuideMaterial(name=name, required=True, remark=remark))
        materials.append(
            ClaimGuideMaterial(
                name="其他补充材料",
                required=False,
                remark="如承保公司另行通知，请按其要求补充。",
            )
        )

        return ClaimGuideResponse(
            policy_id=policy.id,
            product_id=policy.product_id,
            product_name=product_name,
            download_uri=CLAIM_APPLICATION_FORM_URI,
            steps=[
                ClaimGuideStep(
                    title="准备材料",
                    description="根据保单责任和实际就诊、事故情况，整理并核对所需材料。",
                ),
                ClaimGuideStep(
                    title="联系承保公司",
                    description="商城仅提供办理指引，实际理赔申请由承保公司受理。",
                ),
                ClaimGuideStep(
                    title="提交申请并跟进",
                    description="按承保公司要求提交申请和材料，并留意补件通知与最新进度。",
                ),
            ],
            materials=materials,
            notes=[
                "本商城不直接受理、审核或支付理赔。",
                "具体材料、时效和结论以承保公司要求为准。",
                "如有疑问，请通过承保公司官方渠道核实。",
            ],
        )

    @staticmethod
    def _to_response(claim: Claim) -> ClaimResponse:
        return ClaimResponse(
            id=claim.id,
            user_id=claim.user_id,
            policy_id=claim.policy_id,
            claim_number=claim.claim_number,
            claim_type=claim.claim_type,
            amount=claim.amount,
            description=claim.description,
            status=claim.status,
            status_message=claim.status_message
            or CLAIM_STATUS_MESSAGES.get(claim.status, "理赔进度以保险公司的正式通知为准。"),
            policy=(
                ClaimPolicySummary.model_validate(claim.policy)
                if claim.policy is not None
                else None
            ),
            submitted_at=claim.submitted_at,
            updated_at=claim.updated_at,
        )

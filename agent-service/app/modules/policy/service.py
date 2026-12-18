from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.policy.exceptions import PolicyNotFoundError
from app.modules.policy.repository import PolicyRepository
from app.modules.policy.schemas import PolicyListResponse, PolicyResponse


class PolicyService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = PolicyRepository(session)

    async def list_policies(self, user_id: int, status: str = "active") -> PolicyListResponse:
        status_filter = None if status == "all" else status
        policies = await self.repository.list_by_user(user_id, status_filter)
        return PolicyListResponse(
            items=[PolicyResponse.model_validate(policy) for policy in policies]
        )

    async def get_policy(self, policy_id: UUID, user_id: int) -> PolicyResponse:
        policy = await self.repository.get_by_id_for_user(policy_id, user_id)
        if policy is None:
            raise PolicyNotFoundError
        return PolicyResponse.model_validate(policy)

import json
from uuid import UUID

from langchain.tools import ToolRuntime, tool
from langgraph.config import get_stream_writer

from app.agents.schemas import InsuranceAgentContext
from app.core.logging import get_logger
from app.infra.database import AsyncSessionFactory
from app.modules.claim.exceptions import ClaimNotFoundError
from app.modules.claim.service import ClaimService
from app.modules.policy.exceptions import PolicyNotFoundError
from app.modules.policy.service import PolicyService


logger = get_logger(__name__)

POLICY_STATUSES = {"all", "pending", "active", "expired", "cancelled"}
CLAIM_STATUSES = {"submitted", "reviewing", "approved", "rejected", "paid"}


def _json(data) -> str:
    return json.dumps(data, ensure_ascii=False, default=str)


def _compact_policy(policy: dict) -> dict:
    product = policy.get("product") or {}
    return {
        "id": policy.get("id"),
        "policy_number": policy.get("policy_number"),
        "product_id": policy.get("product_id"),
        "product_name": product.get("name"),
        "category": product.get("category"),
        "status": policy.get("status"),
        "effective_at": policy.get("effective_at"),
        "expires_at": policy.get("expires_at"),
        "holder_name": policy.get("holder_name"),
        "insured_name": policy.get("insured_name"),
        "coverage_amount": policy.get("coverage_amount"),
        "premium_amount": policy.get("premium_amount"),
        "payment_frequency": policy.get("payment_frequency"),
    }


@tool
async def query_my_policies(
    runtime: ToolRuntime[InsuranceAgentContext],
    status: str = "all",
) -> str:
    """查询当前登录用户自己的保单列表。

    Args:
        status: 可选值为 all、pending、active、expired、cancelled；默认 all。
    """
    if status not in POLICY_STATUSES:
        return _json({"error": f"不支持的保单状态：{status}"})
    try:
        async with AsyncSessionFactory() as session:
            result = await PolicyService(session).list_policies(runtime.context.user_id, status)
        policies = [item.model_dump(mode="json") for item in result.items]
        if policies:
            try:
                writer = get_stream_writer()
                writer({"type": "additional_info", "data": {"policies": policies}})
            except Exception:
                # 直接调用工具（无 LangGraph 流）时写事件失败不影响数据查询。
                logger.debug("No stream writer available for policy additional_info")
        return _json({
            "total": len(policies),
            "policies": [_compact_policy(policy) for policy in policies],
        })
    except Exception:
        logger.exception("查询用户保单失败")
        return _json({"error": "保单查询暂时失败，请稍后再试。"})


@tool
async def query_my_claims(
    runtime: ToolRuntime[InsuranceAgentContext],
    policy_id: str | None = None,
    status: str | None = None,
) -> str:
    """查询当前登录用户自己的理赔记录和进度。

    Args:
        policy_id: 可选，按保单 ID（UUID）过滤。
        status: 可选，理赔状态：submitted、reviewing、approved、rejected、paid。
    """
    policy_uuid: UUID | None = None
    if policy_id:
        try:
            policy_uuid = UUID(str(policy_id))
        except (ValueError, TypeError):
            return _json({"error": "policy_id 不是有效的 UUID。"})
    if status and status not in CLAIM_STATUSES:
        return _json({"error": f"不支持的理赔状态：{status}"})
    try:
        async with AsyncSessionFactory() as session:
            result = await ClaimService(session).list_claims(
                user_id=runtime.context.user_id,
                policy_id=policy_uuid,
                status=status or None,
            )
        claims = [item.model_dump(mode="json") for item in result.items]
        return _json({"total": len(claims), "claims": claims})
    except Exception:
        logger.exception("查询用户理赔记录失败")
        return _json({"error": "理赔记录查询暂时失败，请稍后再试。"})


@tool
async def get_claim_detail(
    claim_id: str,
    runtime: ToolRuntime[InsuranceAgentContext],
) -> str:
    """查询当前登录用户的一条理赔记录详情。

    Args:
        claim_id: 理赔记录 ID（UUID）。
    """
    try:
        claim_uuid = UUID(str(claim_id))
    except (ValueError, TypeError):
        return _json({"error": "claim_id 不是有效的 UUID。"})
    try:
        async with AsyncSessionFactory() as session:
            claim = await ClaimService(session).get_claim(
                claim_uuid,
                runtime.context.user_id,
            )
        return _json({"claim": claim.model_dump(mode="json")})
    except ClaimNotFoundError:
        return _json({"error": "没有查询到属于当前用户的理赔记录。"})
    except Exception:
        logger.exception("查询用户理赔详情失败")
        return _json({"error": "理赔详情查询暂时失败，请稍后再试。"})


@tool
async def get_claim_guide(
    policy_id: str,
    runtime: ToolRuntime[InsuranceAgentContext],
) -> str:
    """根据当前用户自己的保单获取理赔步骤、材料清单和注意事项。

    Args:
        policy_id: 保单 ID（UUID）。
    """
    try:
        policy_uuid = UUID(str(policy_id))
    except (ValueError, TypeError):
        return _json({"error": "policy_id 不是有效的 UUID。"})
    try:
        async with AsyncSessionFactory() as session:
            guide = await ClaimService(session).get_claim_guide(
                policy_uuid,
                runtime.context.user_id,
            )
        return _json({"claim_guide": guide.model_dump(mode="json")})
    except PolicyNotFoundError:
        return _json({"error": "没有查询到属于当前用户的保单。"})
    except Exception:
        logger.exception("查询理赔指引失败")
        return _json({"error": "理赔指引查询暂时失败，请稍后再试。"})

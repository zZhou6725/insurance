import json
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from app.agents.claim_tools import (
    get_claim_detail,
    get_claim_guide,
    query_my_claims,
    query_my_policies,
)
from app.agents.schemas import InsuranceAgentContext
from app.modules.claim.schemas import (
    ClaimGuideResponse,
    ClaimGuideStep,
    ClaimListResponse,
    ClaimPolicySummary,
    ClaimResponse,
)
from app.modules.policy.schemas import (
    PolicyListResponse,
    PolicyProductSummary,
    PolicyResponse,
)


class FakeContextManager:
    async def __aenter__(self):
        return object()

    async def __aexit__(self, *_args):
        return None


RUNTIME = SimpleNamespace(context=InsuranceAgentContext(user_id=7))


def policy_response() -> PolicyResponse:
    now = datetime.now(timezone.utc)
    return PolicyResponse(
        id=uuid4(),
        user_id=7,
        product_id=6,
        policy_number="POL-DEMO-0001",
        application_no="APP-DEMO-0001",
        status="active",
        effective_at=now,
        expires_at=now,
        holder_name="张三",
        insured_name="张三",
        insured_id_no_masked="110101********1234",
        insured_phone="138****5678",
        coverage_amount=Decimal("2000000.00"),
        premium_amount=Decimal("350.00"),
        payment_frequency="annual",
        coverage_snapshot={"category": "medical"},
        product=PolicyProductSummary(
            id=6,
            name="众安尊享e生百万医疗险2026版",
            category="medical",
        ),
    )


def claim_response() -> ClaimResponse:
    now = datetime.now(timezone.utc)
    policy_id = uuid4()
    return ClaimResponse(
        id=uuid4(),
        user_id=7,
        policy_id=policy_id,
        claim_number="CLM-DEMO-0001",
        claim_type="medical",
        amount=Decimal("800.00"),
        description="门诊医疗费用报销",
        status="reviewing",
        status_message="保险公司正在审核材料，可能要求补充资料。",
        policy=ClaimPolicySummary(id=policy_id, policy_number="POL-DEMO-0001"),
        submitted_at=now,
        updated_at=now,
    )


def guide_response(policy_id) -> ClaimGuideResponse:
    return ClaimGuideResponse(
        policy_id=policy_id,
        product_id=6,
        product_name="众安尊享e生百万医疗险2026版",
        download_uri="/api/v1/claim-guides/application-form",
        steps=[ClaimGuideStep(title="准备材料", description="准备相关材料")],
        materials=[],
        notes=["本商城不直接受理理赔。"],
    )


class ClaimToolTests(unittest.IsolatedAsyncioTestCase):
    async def test_query_my_policies_returns_compact_data_and_policy_card_event(self):
        response = PolicyListResponse(items=[policy_response()])
        emitted = []
        with patch("app.agents.claim_tools.AsyncSessionFactory", return_value=FakeContextManager()), \
            patch(
                "app.agents.claim_tools.PolicyService.list_policies",
                new=AsyncMock(return_value=response),
            ) as list_policies, \
            patch("app.agents.claim_tools.get_stream_writer", return_value=emitted.append):
            raw = await query_my_policies.coroutine(runtime=RUNTIME, status="all")

        result = json.loads(raw)
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["policies"][0]["policy_number"], "POL-DEMO-0001")
        self.assertEqual(result["policies"][0]["product_name"], "众安尊享e生百万医疗险2026版")
        self.assertEqual(result["policies"][0]["status"], "active")
        list_policies.assert_awaited_once_with(7, "all")
        self.assertEqual(len(emitted), 1)
        self.assertEqual(emitted[0]["type"], "additional_info")
        self.assertEqual(emitted[0]["data"]["policies"][0]["policy_number"], "POL-DEMO-0001")
        self.assertIn("product", emitted[0]["data"]["policies"][0])

    async def test_query_my_policies_rejects_invalid_status(self):
        raw = await query_my_policies.coroutine(runtime=RUNTIME, status="unknown")
        self.assertIn("error", json.loads(raw))

    async def test_query_my_claims_filters_current_user(self):
        response = ClaimListResponse(items=[claim_response()])
        policy_id = str(uuid4())
        with patch("app.agents.claim_tools.AsyncSessionFactory", return_value=FakeContextManager()), \
            patch(
                "app.agents.claim_tools.ClaimService.list_claims",
                new=AsyncMock(return_value=response),
            ) as list_claims:
            raw = await query_my_claims.coroutine(
                runtime=RUNTIME,
                policy_id=policy_id,
                status="reviewing",
            )

        result = json.loads(raw)
        self.assertEqual(result["total"], 1)
        self.assertEqual(result["claims"][0]["claim_number"], "CLM-DEMO-0001")
        self.assertEqual(result["claims"][0]["status"], "reviewing")
        self.assertIn("status_message", result["claims"][0])
        list_claims.assert_awaited_once()
        kwargs = list_claims.await_args.kwargs
        self.assertEqual(kwargs["user_id"], 7)
        self.assertEqual(kwargs["status"], "reviewing")
        self.assertEqual(str(kwargs["policy_id"]), policy_id)

    async def test_query_my_claims_rejects_invalid_uuid_without_querying(self):
        raw = await query_my_claims.coroutine(runtime=RUNTIME, policy_id="not-uuid")
        self.assertIn("UUID", json.loads(raw)["error"])

    async def test_get_claim_detail_returns_data_and_not_found_error(self):
        claim = claim_response()
        with patch("app.agents.claim_tools.AsyncSessionFactory", return_value=FakeContextManager()), \
            patch(
                "app.agents.claim_tools.ClaimService.get_claim",
                new=AsyncMock(return_value=claim),
            ) as get_claim:
            raw = await get_claim_detail.coroutine(
                claim_id=str(claim.id),
                runtime=RUNTIME,
            )
        self.assertEqual(json.loads(raw)["claim"]["id"], str(claim.id))
        get_claim.assert_awaited_once_with(claim.id, 7)

        from app.modules.claim.exceptions import ClaimNotFoundError

        with patch("app.agents.claim_tools.AsyncSessionFactory", return_value=FakeContextManager()), \
            patch(
                "app.agents.claim_tools.ClaimService.get_claim",
                new=AsyncMock(side_effect=ClaimNotFoundError),
            ):
            raw = await get_claim_detail.coroutine(claim_id=str(uuid4()), runtime=RUNTIME)
        self.assertIn("error", json.loads(raw))

    async def test_get_claim_guide_returns_steps_and_materials(self):
        policy_id = uuid4()
        guide = guide_response(policy_id)
        with patch("app.agents.claim_tools.AsyncSessionFactory", return_value=FakeContextManager()), \
            patch(
                "app.agents.claim_tools.ClaimService.get_claim_guide",
                new=AsyncMock(return_value=guide),
            ) as get_guide:
            raw = await get_claim_guide.coroutine(
                policy_id=str(policy_id),
                runtime=RUNTIME,
            )
        result = json.loads(raw)
        self.assertEqual(result["claim_guide"]["product_name"], "众安尊享e生百万医疗险2026版")
        self.assertEqual(result["claim_guide"]["download_uri"], "/api/v1/claim-guides/application-form")
        get_guide.assert_awaited_once_with(policy_id, 7)

    async def test_tool_failure_is_returned_as_json_not_raised(self):
        with patch("app.agents.claim_tools.AsyncSessionFactory", return_value=FakeContextManager()), \
            patch(
                "app.agents.claim_tools.ClaimService.list_claims",
                new=AsyncMock(side_effect=RuntimeError("database down")),
            ):
            raw = await query_my_claims.coroutine(runtime=RUNTIME)
        self.assertIn("error", json.loads(raw))
        self.assertIn("暂时失败", raw)


class ClaimAgentWiringTests(unittest.TestCase):
    def test_orchestrator_registers_claim_agent_node_instead_of_stub(self):
        from langgraph.checkpoint.memory import InMemorySaver

        from app.agents import orchestrator
        from app.agents.claim_agent import init_claim_agent

        self.assertFalse(hasattr(orchestrator, "claim_node"))
        self.assertTrue(callable(init_claim_agent))
        graph = orchestrator.init_insurance_orchestrator(InMemorySaver())
        node_names = set(graph.get_graph().nodes)
        self.assertIn("claim", node_names)

    def test_claim_agent_tools_exclude_runtime_from_model_schema(self):
        for tool in (query_my_policies, query_my_claims, get_claim_detail, get_claim_guide):
            self.assertNotIn("runtime", tool.tool_call_schema.model_fields)


if __name__ == "__main__":
    unittest.main()

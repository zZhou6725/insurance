import unittest
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.agents.schemas import InsuranceAgentContext
from app.agents.tools import save_insurance_plan
from app.main import app
from app.modules.auth.dependencies import get_current_user_id
from app.modules.insurance_plan.exceptions import PlanItemNotFoundError
from app.modules.insurance_plan.models import InsurancePlan, InsurancePlanItem
from app.modules.insurance_plan.router import get_plan_service
from app.modules.insurance_plan.schemas import InsurancePlanCreate, InsurancePlanItemCreate
from app.modules.insurance_plan.service import InsurancePlanService
from app.modules.policy.models import Policy
from app.modules.product.models import Product


def make_products():
    return {
        6: Product(
            id=6,
            name="众安尊享e生百万医疗险2026版",
            clause_name="众安尊享e生百万医疗险2026版条款.pdf",
            category="medical",
            insurer="众安保险",
            description="百万医疗险",
            highlights=["百万医疗"],
            status="active",
        ),
        2: Product(
            id=2,
            name="达尔文12号重大疾病保险",
            clause_name="达尔文12号重大疾病保险条款.pdf",
            category="critical_illness",
            insurer="复星联合健康保险",
            description="重疾险",
            highlights=["重疾保障"],
            status="active",
        ),
    }


def make_plan(user_id: int = 7) -> InsurancePlan:
    now = datetime.now(timezone.utc)
    plan_id = uuid4()
    products = make_products()
    return InsurancePlan(
        id=plan_id,
        user_id=user_id,
        plan_name="基础保障方案",
        summary="方案摘要",
        budget_note="预算说明",
        insured_profile={
            "name": "张三",
            "phone": "13800000000",
            "insured_id_no_masked": "110101********1234",
            "coverage_amount": "500000",
        },
        status="uninsured",
        annual_premium_budget=Decimal("545.00"),
        version=1,
        created_at=now,
        updated_at=now,
        items=[
            InsurancePlanItem(
                id=uuid4(),
                plan_id=plan_id,
                product_id=6,
                category="medical",
                priority=1,
                recommendation_reason="覆盖大额医疗支出",
                annual_premium_budget=Decimal("350.00"),
                status="uninsured",
                product=products[6],
            ),
            InsurancePlanItem(
                id=uuid4(),
                plan_id=plan_id,
                product_id=2,
                category="critical_illness",
                priority=2,
                recommendation_reason="补充重疾保障",
                annual_premium_budget=Decimal("195.00"),
                status="uninsured",
                product=products[2],
            ),
        ],
    )


class FakePlanRepository:
    def __init__(self, plan: InsurancePlan | None):
        self.plan = plan

    async def get_by_id_for_user(self, plan_id, user_id):
        if (
            self.plan is not None
            and self.plan.id == plan_id
            and self.plan.user_id == user_id
        ):
            return self.plan
        return None


class FakePolicyRepository:
    def __init__(self):
        self.policies: list[Policy] = []

    async def get_by_plan_item_id(self, plan_item_id):
        return next(
            (policy for policy in self.policies if policy.plan_item_id == plan_item_id),
            None,
        )

    async def add(self, policy):
        self.policies.append(policy)


class FakeSession:
    def __init__(self, user=None):
        self.user = user or SimpleNamespace(display_name="演示用户", username="demo")
        self.commits = 0
        self.rollbacks = 0

    async def get(self, model, identity):
        from app.modules.auth.models import User

        if model is User:
            return self.user
        return None

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


def make_service(plan: InsurancePlan | None):
    session = FakeSession()
    service = InsurancePlanService(session)
    service.repository = FakePlanRepository(plan)
    service.policies = FakePolicyRepository()
    return service, session


class MarkItemInsuredServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_marks_item_and_generates_one_teaching_policy(self):
        plan = make_plan()
        item = plan.items[0]
        service, session = make_service(plan)

        response = await service.mark_item_insured(plan.id, item.id, 7)

        self.assertEqual(item.status, "insured")
        self.assertEqual(plan.status, "applying")
        self.assertEqual(response.status, "applying")
        self.assertEqual(response.items[0].status, "insured")
        self.assertEqual(response.items[1].status, "uninsured")
        self.assertEqual(len(service.policies.policies), 1)
        policy = service.policies.policies[0]
        self.assertIsInstance(policy, Policy)
        self.assertEqual(policy.user_id, 7)
        self.assertEqual(policy.product_id, 6)
        self.assertEqual(policy.plan_item_id, item.id)
        self.assertEqual(policy.status, "active")
        self.assertTrue(policy.policy_number.startswith("POL-DEMO-"))
        self.assertTrue(policy.application_no.startswith("APP-DEMO-"))
        self.assertIsNotNone(policy.effective_at)
        self.assertGreater(policy.expires_at, policy.effective_at)
        self.assertEqual(policy.holder_name, "张三")
        self.assertEqual(policy.insured_name, "张三")
        self.assertEqual(policy.insured_phone, "13800000000")
        self.assertEqual(policy.insured_id_no_masked, "110101********1234")
        self.assertEqual(policy.coverage_amount, Decimal("500000.00"))
        self.assertEqual(policy.premium_amount, Decimal("350.00"))
        self.assertEqual(policy.payment_frequency, "annual")
        self.assertEqual(policy.beneficiary, {"type": "法定受益人"})
        self.assertEqual(policy.policy_snapshot["plan_id"], str(plan.id))
        self.assertEqual(policy.policy_snapshot["plan_item_id"], str(item.id))
        self.assertEqual(policy.policy_snapshot["product_name"], "众安尊享e生百万医疗险2026版")
        self.assertEqual(policy.coverage_snapshot["category"], "medical")
        self.assertEqual(session.commits, 1)
        self.assertEqual(session.rollbacks, 0)

    async def test_mark_same_item_twice_is_idempotent(self):
        plan = make_plan()
        item = plan.items[0]
        service, session = make_service(plan)

        first = await service.mark_item_insured(plan.id, item.id, 7)
        first_updated_at = plan.updated_at
        second = await service.mark_item_insured(plan.id, item.id, 7)

        self.assertEqual(first.items[0].status, "insured")
        self.assertEqual(second.items[0].status, "insured")
        self.assertEqual(len(service.policies.policies), 1)
        self.assertEqual(plan.updated_at, first_updated_at)
        self.assertEqual(session.commits, 2)
        self.assertEqual(session.rollbacks, 0)

    async def test_mark_last_item_makes_plan_insured(self):
        plan = make_plan()
        first_item, second_item = plan.items
        service, _ = make_service(plan)

        await service.mark_item_insured(plan.id, first_item.id, 7)
        await service.mark_item_insured(plan.id, second_item.id, 7)

        self.assertEqual(second_item.status, "insured")
        self.assertEqual(plan.status, "insured")
        self.assertEqual(len(service.policies.policies), 2)
        self.assertNotEqual(
            service.policies.policies[0].policy_number,
            service.policies.policies[1].policy_number,
        )

    async def test_missing_item_or_other_users_plan_returns_plan_item_not_found(self):
        plan = make_plan()
        item = plan.items[0]
        service, _ = make_service(plan)

        with self.assertRaises(PlanItemNotFoundError):
            await service.mark_item_insured(plan.id, uuid4(), 7)
        self.assertEqual(plan.items[0].status, "uninsured")
        self.assertEqual(service.policies.policies, [])

        with self.assertRaises(PlanItemNotFoundError):
            await service.mark_item_insured(plan.id, item.id, 8)
        self.assertEqual(plan.items[0].status, "uninsured")


class MarkItemInsuredRouterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.plan = make_plan()
        self.service, self.session = make_service(self.plan)
        self.previous_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_plan_service] = lambda: self.service
        app.dependency_overrides[get_current_user_id] = lambda: 7
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)

    async def test_patch_mark_insured_contract(self):
        item = self.plan.items[0]

        response = await self.client.patch(
            f"/api/v1/insurance-plans/{self.plan.id}/items/{item.id}/insured"
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["id"], str(self.plan.id))
        self.assertEqual(body["status"], "applying")
        self.assertEqual(body["items"][0]["status"], "insured")
        self.assertEqual(body["items"][1]["status"], "uninsured")
        self.assertEqual(len(self.service.policies.policies), 1)
        self.assertEqual(self.session.commits, 1)

    async def test_patch_missing_item_contract(self):
        response = await self.client.patch(
            f"/api/v1/insurance-plans/{self.plan.id}/items/{uuid4()}/insured"
        )

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {
            "code": "PLAN_ITEM_NOT_FOUND",
            "message": "方案项不存在或不属于指定方案",
        })
        self.assertEqual(self.session.commits, 0)
        self.assertEqual(self.service.policies.policies, [])

    async def test_patch_route_requires_login(self):
        operation = app.openapi()["paths"][
            "/api/v1/insurance-plans/{plan_id}/items/{item_id}/insured"
        ]["patch"]
        self.assertTrue(operation.get("security"))


class AgentSavePlanUnificationTests(unittest.IsolatedAsyncioTestCase):
    async def test_tool_uses_save_current_plan(self):
        saved_plan = SimpleNamespace(id=uuid4())
        plan = InsurancePlanCreate(
            plan_name="个人基础保障方案",
            summary="方案摘要",
            budget_note="预算说明",
            insured_profile={"name": "张三", "age": 30},
            items=[
                InsurancePlanItemCreate(
                    product_id=6,
                    product_name="众安尊享e生百万医疗险2026版",
                    category="medical",
                    priority=1,
                    recommendation_reason="覆盖医疗支出",
                    annual_premium_budget=Decimal("350.00"),
                )
            ],
        )

        class FakeContextManager:
            async def __aenter__(self):
                return object()

            async def __aexit__(self, *_args):
                return None

        with patch("app.agents.tools.interrupt", return_value={"action": "approve"}), \
            patch("app.agents.tools.AsyncSessionFactory", return_value=FakeContextManager()), \
            patch.object(
                InsurancePlanService,
                "save_current_plan",
                new=AsyncMock(return_value=saved_plan),
            ) as save_current, \
            patch.object(
                InsurancePlanService,
                "create_plan",
                new=AsyncMock(),
            ) as create_plan:
            result = await save_insurance_plan.coroutine(
                plan,
                SimpleNamespace(context=SimpleNamespace(user_id=7)),
            )

        self.assertEqual(result["plan_id"], str(saved_plan.id))
        self.assertEqual(result["message"], "保险方案保存成功")
        save_current.assert_awaited_once()
        create_plan.assert_not_awaited()
        kwargs = save_current.await_args.kwargs
        self.assertEqual(kwargs["user_id"], 7)
        saved_request = kwargs["data"]
        self.assertEqual(saved_request.plan_name, "个人基础保障方案")
        self.assertEqual(saved_request.budget_note, "预算说明")
        self.assertEqual(saved_request.items[0].product_id, 6)
        self.assertEqual(saved_request.items[0].category, "medical")


if __name__ == "__main__":
    unittest.main()

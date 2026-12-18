import unittest
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.modules.auth.dependencies import get_current_user_id
from app.modules.insurance_plan.exceptions import InsurancePlanNotFoundError
from app.modules.insurance_plan.models import InsurancePlan, InsurancePlanItem
from app.modules.insurance_plan.router import get_plan_service
from app.modules.insurance_plan.service import InsurancePlanService
from app.modules.product.models import Product


def sample_plan(user_id: int = 7) -> InsurancePlan:
    now = datetime.now(timezone.utc)
    plan_id = uuid4()
    medical = Product(
        id=6,
        name="众安尊享e生百万医疗险2026版",
        clause_name="众安尊享e生百万医疗险2026版条款.pdf",
        category="medical",
        insurer="众安保险",
        description="百万医疗险产品。",
        highlights=["百万医疗"],
        status="active",
    )
    critical = Product(
        id=2,
        name="达尔文12号重大疾病保险",
        clause_name="达尔文12号重大疾病保险条款.pdf",
        category="critical_illness",
        insurer="复星联合健康保险",
        description="重疾险产品。",
        highlights=["重疾保障"],
        status="active",
    )
    return InsurancePlan(
        id=plan_id,
        user_id=user_id,
        plan_name="30岁基础保障方案",
        summary="先补齐医疗和重疾保障。",
        budget_note="预算为年缴参考。",
        insured_profile={"age": 30, "occupation": "软件工程师"},
        status="applying",
        annual_premium_budget=Decimal("681.00"),
        version=2,
        created_at=now,
        updated_at=now,
        items=[
            InsurancePlanItem(
                id=uuid4(),
                plan_id=plan_id,
                product_id=2,
                category=None,
                priority=2,
                recommendation_reason="补充重疾保障。",
                annual_premium_budget=Decimal("195.00"),
                status="uninsured",
                product=critical,
            ),
            InsurancePlanItem(
                id=uuid4(),
                plan_id=plan_id,
                product_id=6,
                category="medical",
                priority=1,
                recommendation_reason="用于覆盖住院医疗支出。",
                annual_premium_budget=Decimal("350.00"),
                status="insured",
                product=medical,
            ),
        ],
    )


class FakePlanRepository:
    def __init__(self, plans: list[InsurancePlan]):
        self.plans = plans
        self.user_ids: list[int] = []

    async def list_by_user(self, user_id: int):
        self.user_ids.append(user_id)
        return [plan for plan in self.plans if plan.user_id == user_id]

    async def get_current_for_user(self, user_id: int):
        candidates = [
            plan
            for plan in self.plans
            if plan.user_id == user_id and plan.status in {"uninsured", "applying"}
        ]
        if not candidates:
            return None
        return max(candidates, key=lambda plan: (plan.updated_at, plan.created_at))

    async def get_by_id_for_user(self, plan_id, user_id: int):
        for plan in self.plans:
            if str(plan.id) == str(plan_id) and plan.user_id == user_id:
                return plan
        return None


class PlanListServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_lists_only_user_plans_with_items_sorted_by_priority(self):
        own = sample_plan(7)
        other = sample_plan(8)
        service = InsurancePlanService(session=object())
        repository = FakePlanRepository([own, other])
        service.repository = repository

        result = await service.list_plans(7)

        self.assertEqual(repository.user_ids, [7])
        self.assertEqual(len(result.items), 1)
        plan = result.items[0]
        self.assertEqual(plan.id, own.id)
        self.assertEqual(plan.budget_note, "预算为年缴参考。")
        self.assertEqual(plan.version, 2)
        self.assertEqual([item.priority for item in plan.items], [1, 2])
        self.assertEqual(plan.items[0].category, "medical")
        self.assertEqual(plan.items[0].product.name, "众安尊享e生百万医疗险2026版")
        self.assertEqual(plan.items[1].category, "critical_illness")

    async def test_current_plan_missing_raises_not_found(self):
        service = InsurancePlanService(session=object())
        service.repository = FakePlanRepository([])

        with self.assertRaises(InsurancePlanNotFoundError):
            await service.get_current_plan(7)

    async def test_get_plan_returns_own_plan_and_hides_other_users_plan(self):
        own = sample_plan(7)
        other = sample_plan(8)
        service = InsurancePlanService(session=object())
        service.repository = FakePlanRepository([own, other])

        result = await service.get_plan(own.id, 7)
        self.assertEqual(result.id, own.id)
        self.assertEqual(result.plan_name, "30岁基础保障方案")

        with self.assertRaises(InsurancePlanNotFoundError):
            await service.get_plan(other.id, 7)


class PlanListRouterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.service = InsurancePlanService(session=object())
        self.repository = FakePlanRepository([sample_plan(7), sample_plan(8)])
        self.service.repository = self.repository
        self.previous_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_plan_service] = lambda: self.service
        app.dependency_overrides[get_current_user_id] = lambda: 7
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)

    async def test_get_insurance_plans_contract(self):
        response = await self.client.get("/api/v1/insurance-plans")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(set(body), {"items"})
        self.assertEqual(len(body["items"]), 1)
        plan = body["items"][0]
        self.assertEqual(plan["plan_name"], "30岁基础保障方案")
        self.assertEqual(plan["budget_note"], "预算为年缴参考。")
        self.assertEqual(plan["version"], 2)
        self.assertEqual(plan["annual_premium_budget"], "681.00")
        self.assertEqual(len(plan["items"]), 2)
        self.assertEqual(plan["items"][0]["category"], "medical")
        self.assertEqual(
            plan["items"][0]["product"],
            {"id": 6, "name": "众安尊享e生百万医疗险2026版", "category": "medical"},
        )
        self.assertEqual(plan["items"][1]["category"], "critical_illness")
        self.assertEqual(self.repository.user_ids, [7])

    async def test_route_requires_login(self):
        operation = app.openapi()["paths"]["/api/v1/insurance-plans"]["get"]
        self.assertTrue(operation.get("security"))

    async def test_get_current_plan_contract(self):
        response = await self.client.get("/api/v1/insurance-plans/current")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["plan_name"], "30岁基础保障方案")
        self.assertEqual(body["budget_note"], "预算为年缴参考。")
        self.assertEqual(body["version"], 2)
        self.assertEqual(len(body["items"]), 2)
        self.assertEqual(body["items"][0]["category"], "medical")

    async def test_get_current_plan_not_found_contract(self):
        self.repository.plans = [sample_plan(8)]

        response = await self.client.get("/api/v1/insurance-plans/current")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["code"], "INSURANCE_PLAN_NOT_FOUND")
        self.assertEqual(self.repository.user_ids, [])

    async def test_get_plan_by_id_contract_and_ownership(self):
        own = sample_plan(7)
        other = sample_plan(8)
        self.repository.plans = [own, other]

        response = await self.client.get(f"/api/v1/insurance-plans/{own.id}")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["id"], str(own.id))
        self.assertEqual(body["budget_note"], "预算为年缴参考。")
        self.assertEqual(body["version"], 2)
        self.assertEqual(len(body["items"]), 2)

        other_response = await self.client.get(f"/api/v1/insurance-plans/{other.id}")
        self.assertEqual(other_response.status_code, 404)
        self.assertEqual(other_response.json()["code"], "INSURANCE_PLAN_NOT_FOUND")

        missing_response = await self.client.get(f"/api/v1/insurance-plans/{uuid4()}")
        self.assertEqual(missing_response.status_code, 404)
        self.assertEqual(missing_response.json()["code"], "INSURANCE_PLAN_NOT_FOUND")

    async def test_current_route_is_not_captured_by_plan_id_route(self):
        response = await self.client.get("/api/v1/insurance-plans/current")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["id"], str(self.repository.plans[0].id))


if __name__ == "__main__":
    unittest.main()

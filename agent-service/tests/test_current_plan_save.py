import unittest
from datetime import datetime, timezone
from decimal import Decimal
from unittest.mock import AsyncMock
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.modules.auth.dependencies import get_current_user_id
from app.modules.insurance_plan.models import InsurancePlan, InsurancePlanItem
from app.modules.insurance_plan.repository import InsurancePlanRepository
from app.modules.insurance_plan.router import get_plan_service
from app.modules.insurance_plan.schemas import InsurancePlanSaveRequest
from app.modules.insurance_plan.service import InsurancePlanService
from app.modules.product.exceptions import ProductNotFoundError
from app.modules.product.models import Product


def product(product_id: int, category: str, name: str) -> Product:
    return Product(
        id=product_id,
        name=name,
        clause_name=f"{name}条款.pdf",
        category=category,
        insurer="测试保险公司",
        description="测试产品",
        highlights=["测试亮点"],
        status="active",
    )


PRODUCTS = {
    2: product(2, "critical_illness", "达尔文12号重大疾病保险"),
    4: product(4, "medical", "复星联合星相守2号长期医疗险"),
    6: product(6, "medical", "众安尊享e生百万医疗险2026版"),
    10: product(10, "accident", "太平洋小蜜蜂6号综合意外险"),
}


class FakeAsyncSession:
    def __init__(self, products: dict[int, Product] | None = None):
        self.products = products if products is not None else PRODUCTS
        self.added = []
        self.commits = 0
        self.rollbacks = 0
        self.flushes = 0

    async def get(self, model, identity):
        if model is Product:
            return self.products.get(identity)
        return None

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        self.flushes += 1
        for obj in self.added:
            if isinstance(obj, InsurancePlan) and obj.id is None:
                obj.id = uuid4()

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


def existing_plan() -> InsurancePlan:
    now = datetime.now(timezone.utc)
    plan_id = uuid4()
    return InsurancePlan(
        id=plan_id,
        user_id=7,
        plan_name="旧方案",
        summary="旧摘要",
        budget_note="旧预算说明",
        insured_profile={"age": 28},
        status="applying",
        annual_premium_budget=Decimal("545.00"),
        version=2,
        created_at=now,
        updated_at=now,
        items=[
            InsurancePlanItem(
                id=uuid4(),
                plan_id=plan_id,
                product_id=6,
                category="medical",
                priority=1,
                recommendation_reason="已投保项",
                annual_premium_budget=Decimal("350.00"),
                status="insured",
                product=PRODUCTS[6],
            ),
            InsurancePlanItem(
                id=uuid4(),
                plan_id=plan_id,
                product_id=2,
                category="critical_illness",
                priority=2,
                recommendation_reason="旧推荐理由",
                annual_premium_budget=Decimal("195.00"),
                status="uninsured",
                product=PRODUCTS[2],
            ),
            InsurancePlanItem(
                id=uuid4(),
                plan_id=plan_id,
                product_id=4,
                category="medical",
                priority=3,
                recommendation_reason="将被移除的未投保项",
                annual_premium_budget=None,
                status="uninsured",
                product=PRODUCTS[4],
            ),
        ],
    )


class InsurancePlanRepositorySaveTests(unittest.IsolatedAsyncioTestCase):
    async def test_creates_new_plan_when_current_absent(self):
        session = FakeAsyncSession()
        repository = InsurancePlanRepository(session)
        repository.get_current_for_user = AsyncMock(return_value=None)
        data = InsurancePlanSaveRequest(
            plan_name="新方案",
            summary="新摘要",
            budget_note="预算说明",
            insured_profile={"age": 30},
            items=[
                {"product_id": 6, "category": "medical", "priority": 1, "annual_premium_budget": "350"},
                {"product_id": 2, "category": "critical_illness", "priority": 2, "annual_premium_budget": "195.00"},
            ],
        )

        plan = await repository.save_current(7, data, PRODUCTS)

        self.assertIsNone(repository.get_current_for_user.return_value)
        self.assertIn(plan, session.added)
        self.assertEqual(plan.user_id, 7)
        self.assertEqual(plan.plan_name, "新方案")
        self.assertEqual(plan.version, 1)
        self.assertEqual(plan.status, "uninsured")
        self.assertEqual(plan.annual_premium_budget, Decimal("545.00"))
        self.assertEqual(len(plan.items), 2)
        self.assertTrue(all(item.status == "uninsured" for item in plan.items))
        self.assertIsNotNone(plan.created_at)
        self.assertIsNotNone(plan.updated_at)
        self.assertEqual(session.flushes, 1)

    async def test_updates_current_plan_preserving_ids_and_insured_items(self):
        session = FakeAsyncSession()
        repository = InsurancePlanRepository(session)
        plan = existing_plan()
        insured_item = next(item for item in plan.items if item.product_id == 6)
        updated_item = next(item for item in plan.items if item.product_id == 2)
        removed_item = next(item for item in plan.items if item.product_id == 4)
        insured_item_id = insured_item.id
        updated_item_id = updated_item.id
        repository.get_current_for_user = AsyncMock(return_value=plan)
        data = InsurancePlanSaveRequest(
            plan_name="更新后的方案",
            summary="更新摘要",
            budget_note="更新预算说明",
            insured_profile={"age": 31},
            items=[
                {
                    "product_id": 2,
                    "category": "critical_illness",
                    "priority": 1,
                    "recommendation_reason": "新的推荐理由",
                    "annual_premium_budget": "200.00",
                },
                {"product_id": 10, "category": "accident", "priority": 2, "annual_premium_budget": 136},
            ],
        )

        updated = await repository.save_current(7, data, PRODUCTS)

        self.assertIs(updated, plan)
        self.assertEqual(updated.version, 3)
        self.assertEqual(updated.plan_name, "更新后的方案")
        self.assertEqual(updated.budget_note, "更新预算说明")
        self.assertEqual(updated.insured_profile, {"age": 31})
        self.assertIn(insured_item, updated.items)
        self.assertEqual(insured_item.status, "insured")
        self.assertEqual(insured_item.id, insured_item_id)
        self.assertIn(updated_item, updated.items)
        self.assertEqual(updated_item.id, updated_item_id)
        self.assertEqual(updated_item.recommendation_reason, "新的推荐理由")
        self.assertEqual(updated_item.priority, 1)
        self.assertEqual(updated_item.annual_premium_budget, Decimal("200.00"))
        self.assertNotIn(removed_item, updated.items)
        self.assertIsNone(removed_item.plan)
        self.assertEqual([item.product_id for item in updated.items], [6, 2, 10])
        new_item = next(item for item in updated.items if item.product_id == 10)
        self.assertEqual(new_item.status, "uninsured")
        self.assertEqual(new_item.category, "accident")
        self.assertEqual(updated.status, "applying")
        self.assertEqual(updated.annual_premium_budget, Decimal("686.00"))
        self.assertEqual(session.commits, 0)
        self.assertEqual(session.flushes, 1)
        self.assertNotIn(updated, session.added)


class CurrentPlanSaveServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_missing_product_rolls_back_without_calling_repository(self):
        session = FakeAsyncSession(products={})
        service = InsurancePlanService(session)
        service.repository = AsyncMock()
        data = InsurancePlanSaveRequest(
            plan_name="方案",
            items=[{"product_id": 999, "category": "medical"}],
        )

        with self.assertRaises(ProductNotFoundError):
            await service.save_current_plan(7, data)

        self.assertEqual(session.commits, 0)
        self.assertEqual(session.rollbacks, 1)
        service.repository.save_current.assert_not_awaited()

    async def test_service_commits_and_returns_updated_response(self):
        session = FakeAsyncSession()
        plan = existing_plan()
        service = InsurancePlanService(session)
        service.repository.get_current_for_user = AsyncMock(return_value=plan)
        service.repository.get_by_id_for_user = AsyncMock(return_value=plan)
        data = InsurancePlanSaveRequest(
            plan_name="服务层方案",
            items=[{"product_id": 6, "category": "medical", "priority": 1, "annual_premium_budget": "350"}],
        )

        response = await service.save_current_plan(7, data)

        self.assertEqual(response.plan_name, "服务层方案")
        self.assertEqual(response.version, 3)
        self.assertEqual(response.status, "insured")
        self.assertEqual(len(response.items), 1)
        self.assertEqual(response.items[0].product_id, 6)
        self.assertEqual(session.commits, 1)
        self.assertEqual(session.rollbacks, 0)
        service.repository.get_by_id_for_user.assert_awaited_once_with(plan.id, 7)


class CurrentPlanSaveRouterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.session = FakeAsyncSession()
        self.service = InsurancePlanService(self.session)
        self.plan = existing_plan()
        self.service.repository.get_current_for_user = AsyncMock(return_value=self.plan)

        async def reload_plan(_plan_id, _user_id):
            # 模拟数据库在 INSERT 时补全 UUID 主键和外键。
            for item in self.plan.items:
                if item.id is None:
                    item.id = uuid4()
                if item.plan_id is None:
                    item.plan_id = self.plan.id
            return self.plan

        self.service.repository.get_by_id_for_user = AsyncMock(side_effect=reload_plan)
        self.previous_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_plan_service] = lambda: self.service
        app.dependency_overrides[get_current_user_id] = lambda: 7
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)

    async def test_put_current_plan_contract(self):
        response = await self.client.put(
            "/api/v1/insurance-plans/current",
            json={
                "plan_name": "个人基础保障方案",
                "summary": "优先补齐医疗、重疾保障。",
                "budget_note": "预算为年缴参考。",
                "insured_profile": {"name": "张三", "age": 30},
                "items": [
                    {
                        "product_id": 2,
                        "category": "critical_illness",
                        "priority": 2,
                        "recommendation_reason": "补充重疾保障。",
                        "annual_premium_budget": "195.00",
                    },
                    {
                        "product_id": 10,
                        "category": "accident",
                        "priority": 3,
                        "annual_premium_budget": 136,
                    },
                ],
            },
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["plan_name"], "个人基础保障方案")
        self.assertEqual(body["summary"], "优先补齐医疗、重疾保障。")
        self.assertEqual(body["budget_note"], "预算为年缴参考。")
        self.assertEqual(body["insured_profile"], {"name": "张三", "age": 30})
        self.assertEqual(body["version"], 3)
        self.assertEqual(body["status"], "applying")
        self.assertEqual(body["annual_premium_budget"], "681.00")
        self.assertEqual([item["product_id"] for item in body["items"]], [6, 2, 10])
        self.assertEqual(body["items"][0]["status"], "insured")
        self.assertEqual(self.session.commits, 1)

    async def test_put_current_plan_rejects_duplicate_products(self):
        response = await self.client.put(
            "/api/v1/insurance-plans/current",
            json={
                "plan_name": "重复方案",
                "items": [
                    {"product_id": 2, "category": "critical_illness"},
                    {"product_id": 2, "category": "critical_illness"},
                ],
            },
        )

        self.assertEqual(response.status_code, 422)
        self.assertEqual(self.session.commits, 0)

    async def test_put_current_plan_requires_login(self):
        operation = app.openapi()["paths"]["/api/v1/insurance-plans/current"]["put"]
        self.assertTrue(operation.get("security"))


if __name__ == "__main__":
    unittest.main()

import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.modules.auth.dependencies import get_current_user_id
from app.modules.policy.exceptions import PolicyNotFoundError
from app.modules.policy.models import Policy
from app.modules.policy.router import get_policy_service
from app.modules.policy.service import PolicyService
from app.modules.product.models import Product


def make_policy(
    user_id: int = 7,
    status: str = "active",
    policy_number: str = "POL-DEMO-0001",
) -> Policy:
    now = datetime.now(timezone.utc)
    product = Product(
        id=6,
        name="众安尊享e生百万医疗险2026版",
        clause_name="众安尊享e生百万医疗险2026版条款.pdf",
        category="medical",
        insurer="众安保险",
        description="百万医疗险",
        highlights=["百万医疗"],
        status="active",
    )
    return Policy(
        id=uuid4(),
        user_id=user_id,
        product_id=6,
        policy_number=policy_number,
        application_no=f"APP-{policy_number}",
        status=status,
        effective_at=now - timedelta(days=30),
        expires_at=now + timedelta(days=335),
        holder_name="张三",
        insured_name="张三",
        insured_id_no_masked="110101********1234",
        insured_phone="138****5678",
        coverage_amount=Decimal("2000000.00"),
        premium_amount=Decimal("350.00"),
        payment_frequency="annual",
        beneficiary={"type": "法定受益人"},
        policy_snapshot={"plan_name": "基础保障方案", "category": "medical"},
        coverage_snapshot={"category": "medical", "annual_limit": 2000000},
        paid_at=now - timedelta(days=30),
        issued_at=now - timedelta(days=30),
        product=product,
    )


class FakePolicyRepository:
    def __init__(self, policies: list[Policy]):
        self.policies = policies
        self.calls = []

    async def list_by_user(self, user_id: int, status: str | None = None):
        self.calls.append(("list", user_id, status))
        return [
            policy
            for policy in self.policies
            if policy.user_id == user_id and (status is None or policy.status == status)
        ]

    async def get_by_id_for_user(self, policy_id, user_id: int):
        self.calls.append(("get", user_id, str(policy_id)))
        for policy in self.policies:
            if policy.id == policy_id and policy.user_id == user_id:
                return policy
        return None


class PolicyServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_list_policies_filters_by_user_and_status(self):
        active = make_policy(7, "active", "POL-ACTIVE")
        expired = make_policy(7, "expired", "POL-EXPIRED")
        other = make_policy(8, "active", "POL-OTHER")
        repository = FakePolicyRepository([active, expired, other])
        service = PolicyService(session=object())
        service.repository = repository

        active_result = await service.list_policies(7, "active")
        all_result = await service.list_policies(7, "all")

        self.assertEqual([item.id for item in active_result.items], [active.id])
        self.assertEqual({item.id for item in all_result.items}, {active.id, expired.id})
        self.assertEqual(repository.calls[0], ("list", 7, "active"))
        self.assertEqual(repository.calls[1], ("list", 7, None))

    async def test_get_policy_success_and_hidden_for_other_user(self):
        own = make_policy(7)
        other = make_policy(8, policy_number="POL-OTHER")
        service = PolicyService(session=object())
        service.repository = FakePolicyRepository([own, other])

        result = await service.get_policy(own.id, 7)
        self.assertEqual(result.id, own.id)
        self.assertEqual(result.product.name, "众安尊享e生百万医疗险2026版")

        with self.assertRaises(PolicyNotFoundError):
            await service.get_policy(other.id, 7)
        with self.assertRaises(PolicyNotFoundError):
            await service.get_policy(uuid4(), 7)


class PolicyRouterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.active = make_policy(7, "active", "POL-ACTIVE")
        self.expired = make_policy(7, "expired", "POL-EXPIRED")
        self.other = make_policy(8, "active", "POL-OTHER")
        self.service = PolicyService(session=object())
        self.repository = FakePolicyRepository([self.active, self.expired, self.other])
        self.service.repository = self.repository
        self.previous_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_policy_service] = lambda: self.service
        app.dependency_overrides[get_current_user_id] = lambda: 7
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)

    async def test_default_list_is_active_and_response_contract(self):
        response = await self.client.get("/api/v1/policies")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(set(body), {"items"})
        self.assertEqual(len(body["items"]), 1)
        policy = body["items"][0]
        self.assertEqual(policy["id"], str(self.active.id))
        self.assertEqual(policy["policy_number"], "POL-ACTIVE")
        self.assertEqual(policy["status"], "active")
        self.assertEqual(policy["coverage_amount"], "2000000.00")
        self.assertEqual(policy["premium_amount"], "350.00")
        self.assertEqual(policy["beneficiary"], {"type": "法定受益人"})
        self.assertEqual(policy["coverage_snapshot"]["category"], "medical")
        self.assertEqual(policy["product"], {
            "id": 6,
            "name": "众安尊享e生百万医疗险2026版",
            "category": "medical",
        })
        self.assertIn("insured_id_no_masked", policy)
        self.assertIn("application_no", policy)
        self.assertEqual(self.repository.calls[-1], ("list", 7, "active"))

    async def test_status_filter_all_and_expired(self):
        all_response = await self.client.get("/api/v1/policies?status=all")
        self.assertEqual(all_response.status_code, 200)
        self.assertEqual(
            {item["policy_number"] for item in all_response.json()["items"]},
            {"POL-ACTIVE", "POL-EXPIRED"},
        )

        expired_response = await self.client.get("/api/v1/policies?status=expired")
        self.assertEqual(expired_response.status_code, 200)
        self.assertEqual(
            [item["policy_number"] for item in expired_response.json()["items"]],
            ["POL-EXPIRED"],
        )

    async def test_get_policy_detail_and_not_found(self):
        own = await self.client.get(f"/api/v1/policies/{self.active.id}")
        self.assertEqual(own.status_code, 200)
        self.assertEqual(own.json()["id"], str(self.active.id))
        self.assertEqual(own.json()["insured_name"], "张三")
        self.assertEqual(own.json()["product"]["name"], "众安尊享e生百万医疗险2026版")

        other = await self.client.get(f"/api/v1/policies/{self.other.id}")
        self.assertEqual(other.status_code, 404)
        self.assertEqual(other.json(), {
            "code": "POLICY_NOT_FOUND",
            "message": "Policy not found",
        })

        missing = await self.client.get(f"/api/v1/policies/{uuid4()}")
        self.assertEqual(missing.status_code, 404)
        self.assertEqual(missing.json()["code"], "POLICY_NOT_FOUND")

    async def test_policy_routes_require_login(self):
        schema = app.openapi()
        for operation in (
            schema["paths"]["/api/v1/policies"]["get"],
            schema["paths"]["/api/v1/policies/{policy_id}"]["get"],
        ):
            self.assertTrue(operation.get("security"))


if __name__ == "__main__":
    unittest.main()

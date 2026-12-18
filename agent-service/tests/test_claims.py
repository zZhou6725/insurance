import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.modules.auth.dependencies import get_current_user_id
from app.modules.claim.exceptions import ClaimNotFoundError
from app.modules.claim.models import Claim
from app.modules.claim.router import get_claim_service
from app.modules.claim.service import ClaimService
from app.modules.policy.exceptions import PolicyNotFoundError
from app.modules.policy.models import Policy
from app.modules.product.models import Product


def make_policy(
    user_id: int = 7,
    category: str = "medical",
    policy_number: str = "POL-DEMO-1001",
) -> Policy:
    now = datetime.now(timezone.utc)
    product = Product(
        id=6,
        name="众安尊享e生百万医疗险2026版",
        clause_name="条款.pdf",
        category=category,
        insurer="众安保险",
        description="医疗险",
        highlights=[],
        status="active",
    )
    return Policy(
        id=uuid4(),
        user_id=user_id,
        product_id=6,
        policy_number=policy_number,
        status="active",
        effective_at=now - timedelta(days=10),
        expires_at=now + timedelta(days=355),
        product=product,
    )


def make_claim(
    policy: Policy,
    user_id: int = 7,
    status: str = "reviewing",
    claim_number: str = "CLM-DEMO-0001",
) -> Claim:
    now = datetime.now(timezone.utc)
    return Claim(
        id=uuid4(),
        user_id=user_id,
        policy_id=policy.id,
        product_id=policy.product_id,
        claim_number=claim_number,
        claim_type="medical",
        amount=Decimal("800.00"),
        description="门诊医疗费用报销",
        status=status,
        status_message=None,
        submitted_at=now - timedelta(days=2),
        updated_at=now - timedelta(days=1),
        policy=policy,
    )


class FakeClaimRepository:
    def __init__(self, claims: list[Claim]):
        self.claims = claims
        self.calls = []

    async def list_by_user(self, user_id, policy_id=None, status=None):
        self.calls.append(("list", user_id, policy_id, status))
        return [
            claim
            for claim in self.claims
            if claim.user_id == user_id
            and (policy_id is None or claim.policy_id == policy_id)
            and (status is None or claim.status == status)
        ]

    async def get_by_id_for_user(self, claim_id, user_id):
        self.calls.append(("get", user_id, str(claim_id)))
        for claim in self.claims:
            if claim.id == claim_id and claim.user_id == user_id:
                return claim
        return None


class FakePolicyRepository:
    def __init__(self, policies: list[Policy]):
        self.policies = policies

    async def get_by_id_for_user(self, policy_id, user_id):
        for policy in self.policies:
            if policy.id == policy_id and policy.user_id == user_id:
                return policy
        return None


def setup_service(claims, policies):
    service = ClaimService(session=object())
    service.repository = FakeClaimRepository(claims)
    service.policies = FakePolicyRepository(policies)
    return service


class ClaimServiceTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.policy = make_policy(7)
        self.other_policy = make_policy(8, policy_number="POL-OTHER")
        self.reviewing = make_claim(self.policy, 7, "reviewing", "CLM-REVIEWING")
        self.paid = make_claim(self.policy, 7, "paid", "CLM-PAID")
        self.other_claim = make_claim(self.other_policy, 8, "reviewing", "CLM-OTHER")
        self.repository = FakeClaimRepository([self.reviewing, self.paid, self.other_claim])
        self.service = ClaimService(session=object())
        self.service.repository = self.repository
        self.service.policies = FakePolicyRepository([self.policy, self.other_policy])

    async def test_list_filters_by_user_policy_and_status(self):
        all_result = await self.service.list_claims(7)
        self.assertEqual({item.claim_number for item in all_result.items}, {"CLM-REVIEWING", "CLM-PAID"})

        status_result = await self.service.list_claims(7, status="reviewing")
        self.assertEqual([item.claim_number for item in status_result.items], ["CLM-REVIEWING"])

        policy_result = await self.service.list_claims(7, policy_id=self.policy.id)
        self.assertEqual(len(policy_result.items), 2)
        self.assertEqual(self.repository.calls[0], ("list", 7, None, None))

    async def test_claim_response_fields_and_status_message_fallback(self):
        result = await self.service.list_claims(7, status="reviewing")
        claim = result.items[0]
        self.assertEqual(claim.status, "reviewing")
        self.assertEqual(claim.status_message, "保险公司正在审核材料，可能要求补充资料。")
        self.assertEqual(claim.amount, Decimal("800.00"))
        self.assertEqual(claim.policy.id, self.policy.id)
        self.assertEqual(claim.policy.policy_number, "POL-DEMO-1001")

    async def test_claim_detail_and_ownership(self):
        detail = await self.service.get_claim(self.reviewing.id, 7)
        self.assertEqual(detail.id, self.reviewing.id)
        with self.assertRaises(ClaimNotFoundError):
            await self.service.get_claim(self.other_claim.id, 7)
        with self.assertRaises(ClaimNotFoundError):
            await self.service.get_claim(uuid4(), 7)

    async def test_claim_guide_for_medical_policy(self):
        guide = await self.service.get_claim_guide(self.policy.id, 7)
        self.assertEqual(guide.policy_id, self.policy.id)
        self.assertEqual(guide.product_name, "众安尊享e生百万医疗险2026版")
        self.assertEqual(guide.download_uri, "/api/v1/claim-guides/application-form")
        self.assertEqual(len(guide.steps), 3)
        material_names = [material.name for material in guide.materials]
        self.assertIn("理赔申请书", material_names)
        self.assertIn("医疗费用发票和费用清单", material_names)
        self.assertTrue(guide.materials[0].required)
        self.assertFalse(guide.materials[-1].required)
        self.assertGreaterEqual(len(guide.notes), 2)

    async def test_claim_guide_hides_other_user_policy(self):
        with self.assertRaises(PolicyNotFoundError):
            await self.service.get_claim_guide(self.other_policy.id, 7)

    async def test_claim_guide_uses_category_specific_materials(self):
        accident_policy = make_policy(7, "accident", "POL-ACCIDENT")
        service = setup_service([], [accident_policy])
        guide = await service.get_claim_guide(accident_policy.id, 7)
        material_names = [material.name for material in guide.materials]
        self.assertIn("事故证明或相关记录", material_names)
        self.assertNotIn("医疗费用发票和费用清单", material_names)


class ClaimRouterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.policy = make_policy(7)
        self.other_policy = make_policy(8, policy_number="POL-OTHER")
        self.own_claim = make_claim(self.policy, 7, "reviewing", "CLM-OWN")
        self.other_claim = make_claim(self.other_policy, 8, "reviewing", "CLM-OTHER")
        self.service = setup_service([self.own_claim, self.other_claim], [self.policy, self.other_policy])
        self.previous_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_claim_service] = lambda: self.service
        app.dependency_overrides[get_current_user_id] = lambda: 7
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)

    async def test_list_and_detail_contract(self):
        response = await self.client.get(
            f"/api/v1/claims?policy_id={self.policy.id}&status=reviewing"
        )
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(set(body), {"items"})
        self.assertEqual(len(body["items"]), 1)
        claim = body["items"][0]
        self.assertEqual(claim["claim_number"], "CLM-OWN")
        self.assertEqual(claim["amount"], "800.00")
        self.assertEqual(claim["status_message"], "保险公司正在审核材料，可能要求补充资料。")
        self.assertEqual(claim["policy"], {
            "id": str(self.policy.id),
            "policy_number": "POL-DEMO-1001",
        })

        detail = await self.client.get(f"/api/v1/claims/{self.own_claim.id}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["id"], str(self.own_claim.id))

        hidden = await self.client.get(f"/api/v1/claims/{self.other_claim.id}")
        self.assertEqual(hidden.status_code, 404)
        self.assertEqual(hidden.json(), {
            "code": "CLAIM_NOT_FOUND",
            "message": "Claim not found",
        })

    async def test_claim_guide_contract_and_other_user_policy(self):
        response = await self.client.get(f"/api/v1/claim-guides/{self.policy.id}")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["product_name"], "众安尊享e生百万医疗险2026版")
        self.assertEqual(body["download_uri"], "/api/v1/claim-guides/application-form")
        self.assertTrue(body["steps"])
        self.assertTrue(body["materials"])
        self.assertTrue(body["notes"])

        hidden = await self.client.get(f"/api/v1/claim-guides/{self.other_policy.id}")
        self.assertEqual(hidden.status_code, 404)
        self.assertEqual(hidden.json()["code"], "POLICY_NOT_FOUND")

    async def test_application_form_is_public_pdf(self):
        response = await self.client.get("/api/v1/claim-guides/application-form")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertTrue(response.content.startswith(b"%PDF-"))
        self.assertGreater(len(response.content), 1000)

    async def test_claim_routes_require_login_except_pdf(self):
        schema = app.openapi()
        self.assertTrue(schema["paths"]["/api/v1/claims"]["get"].get("security"))
        self.assertTrue(schema["paths"]["/api/v1/claims/{claim_id}"]["get"].get("security"))
        self.assertTrue(
            schema["paths"]["/api/v1/claim-guides/{policy_id}"]["get"].get("security")
        )
        self.assertFalse(
            schema["paths"]["/api/v1/claim-guides/application-form"]["get"].get("security")
        )


if __name__ == "__main__":
    unittest.main()

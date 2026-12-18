import unittest
from datetime import datetime, timezone
from decimal import Decimal
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.modules.premium.exceptions import (
    InvalidPricingParamsError,
    MissingPricingParamsError,
    PricingBindingNotFoundError,
)
from app.modules.premium.models import (
    InsurerApiAdapter,
    ProductPricingBinding,
    ProductPricingSchema,
)
from app.modules.premium.router import get_pricing_service
from app.modules.premium.schemas import PremiumCalculateRequest
from app.modules.premium.service import PricingService


def make_binding(product_id: int = 2) -> ProductPricingBinding:
    schema_id = uuid4()
    adapter_id = uuid4()
    schema = ProductPricingSchema(
        id=schema_id,
        product_id=product_id,
        scenario="premium_by_coverage",
        schema_version="2026-06-09.v1",
        schema_json={
            "title": "达尔文12号重大疾病保险试算",
            "fields": [
                {"key": "plan_code", "label": "保障计划", "type": "plan_select", "required": True, "options_ref": "plan_options"},
                {"key": "insured.age", "label": "被保人年龄", "type": "integer", "required": True, "min": 0, "max": 35},
                {"key": "insured.gender", "label": "被保人性别", "type": "select", "required": True, "options": [{"value": "male", "label": "男"}, {"value": "female", "label": "女"}]},
                {"key": "coverage.coverage_amount", "label": "基本保险金额", "type": "money", "required": True, "options": [300000, 500000, 1000000]},
                {"key": "coverage.payment_period", "label": "缴费年限", "type": "select", "required": True, "options": [{"value": "10y", "label": "10年"}, {"value": "20y", "label": "20年"}, {"value": "30y", "label": "30年"}]},
                {"key": "coverage.coverage_period", "label": "保障期限", "type": "select", "required": True, "options": [{"value": "lifetime", "label": "终身"}]},
            ],
            "plan_options": [
                {"value": "basic", "label": "基础责任"},
                {"value": "classic", "label": "经典责任"},
                {"value": "premium", "label": "尊享责任"},
            ],
        },
        status="active",
    )
    adapter = InsurerApiAdapter(
        id=adapter_id,
        insurer_code="mock_fosun",
        adapter_type="mock",
        adapter_name="复星联合 mock 试算适配器",
        config={},
        status="active",
    )
    return ProductPricingBinding(
        id=uuid4(),
        product_id=product_id,
        pricing_schema_id=schema_id,
        adapter_id=adapter_id,
        external_product_code="FOSUN_DW12",
        api_code="mock_premium_trial_v1",
        field_mapping={
            "plan_code": "packageCode",
            "insured.age": "age",
            "insured.gender": "gender",
            "coverage.coverage_amount": "sumInsured",
            "coverage.payment_period": "paymentPeriod",
            "coverage.coverage_period": "coveragePeriod",
        },
        response_mapping={},
        mock_config={
            "base_premium_by_plan": {"basic": 500, "classic": 700, "premium": 950},
            "age_factor": [{"min": 0, "max": 17, "factor": 0.8}, {"min": 18, "max": 35, "factor": 1.0}],
            "gender_factor": {"male": 1.1, "female": 1.0},
            "coverage_unit": 500000,
            "coverage_factor_enabled": True,
        },
        status="active",
        pricing_schema=schema,
        adapter=adapter,
    )


class FakeBindingRepository:
    def __init__(self, binding: ProductPricingBinding | None):
        self.binding = binding

    async def get_active_binding(self, product_id: int, scenario: str):
        if (
            self.binding is not None
            and self.binding.product_id == product_id
            and self.binding.pricing_schema.scenario == scenario
        ):
            return self.binding
        return None


class FakeQuoteRepository:
    def __init__(self):
        self.added = []

    async def add(self, quote):
        self.added.append(quote)


class FakeSession:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


def make_service(binding: ProductPricingBinding | None):
    session = FakeSession()
    service = PricingService(session=session)
    service.bindings = FakeBindingRepository(binding)
    service.quotes = FakeQuoteRepository()
    return service, session


VALID_ANSWERS = {
    "insured.age": 30,
    "insured.gender": "male",
    "coverage.coverage_amount": 300000,
    "coverage.payment_period": "20y",
    "coverage.coverage_period": "lifetime",
}


class PremiumCalculateServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_calculate_mock_product_and_persist_quote(self):
        binding = make_binding()
        service, session = make_service(binding)

        result = await service.calculate(
            PremiumCalculateRequest(product_id=2, answers=VALID_ANSWERS)
        )

        self.assertEqual(result.product_id, 2)
        self.assertEqual(result.plan_code, "basic")
        self.assertEqual(result.pricing_mode, "mock_adapter")
        self.assertEqual(result.annual_premium, "330.00")
        self.assertEqual(result.payment_frequency, "annual")
        self.assertEqual(result.breakdown[0].name, "basic")
        self.assertEqual(result.breakdown[0].premium, "330.00")
        self.assertEqual(result.breakdown[0].source, {"adapter": "mock_fosun", "mode": "mock"})
        self.assertEqual(len(result.warnings), 2)
        self.assertGreater(result.expires_at, datetime.now(timezone.utc))

        self.assertEqual(len(service.quotes.added), 1)
        quote = service.quotes.added[0]
        self.assertEqual(str(quote.id), result.quote_id)
        self.assertEqual(quote.total_premium, Decimal("330.00"))
        self.assertEqual(quote.product_id, 2)
        self.assertEqual(quote.pricing_mode, "mock_adapter")
        self.assertEqual(quote.pricing_schema_id, binding.pricing_schema_id)
        self.assertEqual(quote.adapter_id, binding.adapter_id)
        self.assertEqual(quote.schema_version, "2026-06-09.v1")
        self.assertEqual(quote.answers["plan_code"], "basic")
        self.assertEqual(quote.external_request["packageCode"], "basic")
        self.assertEqual(quote.external_request["age"], 30)
        self.assertEqual(quote.result["quote_id"], result.quote_id)
        self.assertEqual(session.commits, 1)
        self.assertEqual(session.rollbacks, 0)

    async def test_plan_code_defaults_to_basic_and_alternative_plan_works(self):
        service, _ = make_service(make_binding())
        default_result = await service.calculate(
            PremiumCalculateRequest(product_id=2, answers=VALID_ANSWERS)
        )
        premium_result = await service.calculate(
            PremiumCalculateRequest(
                product_id=2,
                answers={**VALID_ANSWERS, "plan_code": "premium"},
            )
        )

        self.assertEqual(default_result.plan_code, "basic")
        self.assertEqual(default_result.annual_premium, "330.00")
        self.assertEqual(premium_result.plan_code, "premium")
        self.assertEqual(premium_result.annual_premium, "627.00")

    async def test_missing_required_parameter(self):
        service, _ = make_service(make_binding())
        answers = dict(VALID_ANSWERS)
        del answers["insured.age"]

        with self.assertRaises(MissingPricingParamsError) as context:
            await service.calculate(PremiumCalculateRequest(product_id=2, answers=answers))

        self.assertIn("insured.age", context.exception.message)
        self.assertEqual(service.quotes.added, [])
        self.assertEqual(service.session.commits, 0)

    async def test_missing_product_id(self):
        service, _ = make_service(make_binding())

        with self.assertRaises(InvalidPricingParamsError) as context:
            await service.calculate(PremiumCalculateRequest(answers=VALID_ANSWERS))

        self.assertEqual(context.exception.message, "product_id is required")

    async def test_invalid_template_answer_is_rejected(self):
        service, _ = make_service(make_binding())

        for invalid in (
            {**VALID_ANSWERS, "insured.age": 40},
            {**VALID_ANSWERS, "insured.gender": "unknown"},
            {**VALID_ANSWERS, "coverage.coverage_amount": 400000},
            {**VALID_ANSWERS, "plan_code": "unknown"},
        ):
            with self.subTest(invalid=invalid):
                with self.assertRaises(InvalidPricingParamsError):
                    await service.calculate(
                        PremiumCalculateRequest(product_id=2, answers=invalid)
                    )

    async def test_missing_binding(self):
        service, _ = make_service(None)

        with self.assertRaises(PricingBindingNotFoundError):
            await service.calculate(
                PremiumCalculateRequest(product_id=2, answers=VALID_ANSWERS)
            )

    def test_mock_factor_formulas_for_other_seed_configs(self):
        service = PricingService(session=object())

        health = service._calculate_mock(
            {
                "base_premium_by_plan": {"standard": 300, "plus": 460},
                "age_factor": [
                    {"min": 0, "max": 30, "factor": 1.0},
                    {"min": 31, "max": 50, "factor": 1.6},
                    {"min": 51, "max": 70, "factor": 3.0},
                ],
                "social_security_factor": {"yes": 1.0, "no": 1.3},
                "deductible_factor": {"0": 1.5, "10000": 1.0},
                "coverage_unit": 1000000,
                "coverage_factor_enabled": True,
            },
            {
                "plan_code": "plus",
                "insured.age": 35,
                "insured.social_security": "no",
                "coverage.deductible": 0,
                "coverage.coverage_amount": 2000000,
            },
            "plus",
        )
        accident = service._calculate_mock(
            {
                "base_premium_by_plan": {"basic": 120, "classic": 180, "premium": 260},
                "age_factor": [
                    {"min": 18, "max": 45, "factor": 1.0},
                    {"min": 46, "max": 65, "factor": 1.4},
                ],
                "occupation_factor": {"1-4": 1.0, "5-6": 1.8},
                "coverage_unit": 500000,
                "coverage_factor_enabled": True,
            },
            {
                "plan_code": "classic",
                "insured.age": 46,
                "insured.occupation_class": "5-6",
                "coverage.coverage_amount": 500000,
            },
            "classic",
        )

        self.assertEqual(health, Decimal("2870.40"))
        self.assertEqual(accident, Decimal("453.60"))


class PremiumCalculateRouterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.service, self.session = make_service(make_binding())
        self.previous_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_pricing_service] = lambda: self.service
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)

    async def test_calculate_endpoint_contract(self):
        response = await self.client.post(
            "/api/v1/premium/calculate",
            json={
                "product_id": 2,
                "scenario": "premium_by_coverage",
                "answers": VALID_ANSWERS,
            },
        )

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["annual_premium"], "330.00")
        self.assertEqual(body["plan_code"], "basic")
        self.assertEqual(body["pricing_mode"], "mock_adapter")
        self.assertEqual(set(body), {
            "quote_id",
            "product_id",
            "plan_code",
            "pricing_mode",
            "annual_premium",
            "payment_frequency",
            "breakdown",
            "warnings",
            "expires_at",
        })
        self.assertNotIn("security", app.openapi()["paths"]["/api/v1/premium/calculate"]["post"])

    async def test_calculate_error_contracts(self):
        missing_product = await self.client.post(
            "/api/v1/premium/calculate",
            json={"answers": VALID_ANSWERS},
        )
        self.assertEqual(missing_product.status_code, 400)
        self.assertEqual(missing_product.json(), {
            "code": "INVALID_PRICING_PARAMS",
            "message": "product_id is required",
        })

        missing_answer = await self.client.post(
            "/api/v1/premium/calculate",
            json={"product_id": 2, "answers": {"insured.age": 30}},
        )
        self.assertEqual(missing_answer.status_code, 400)
        self.assertEqual(missing_answer.json()["code"], "MISSING_PRICING_PARAMS")

        self.service.bindings = FakeBindingRepository(None)
        no_binding = await self.client.post(
            "/api/v1/premium/calculate",
            json={"product_id": 999, "answers": VALID_ANSWERS},
        )
        self.assertEqual(no_binding.status_code, 404)
        self.assertEqual(no_binding.json(), {
            "code": "PRICING_BINDING_NOT_FOUND",
            "message": "Pricing binding not found",
        })


if __name__ == "__main__":
    unittest.main()

import unittest
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.modules.premium.exceptions import PricingSchemaNotFoundError
from app.modules.premium.models import ProductPricingSchema
from app.modules.premium.router import get_pricing_service
from app.modules.premium.service import PricingService


def sample_schema() -> ProductPricingSchema:
    return ProductPricingSchema(
        id=uuid4(),
        product_id=2,
        scenario="premium_by_coverage",
        schema_version="2026-06-09.v1",
        schema_json={
            "title": "达尔文12号重大疾病保险试算",
            "fields": [
                {
                    "key": "insured.age",
                    "label": "被保人年龄",
                    "type": "number",
                    "required": True,
                }
            ],
        },
        status="active",
    )


class FakePricingSchemaRepository:
    def __init__(self, pricing_schema: ProductPricingSchema | None):
        self.pricing_schema = pricing_schema

    async def get_active_for_product(self, product_id: int):
        if self.pricing_schema and self.pricing_schema.product_id == product_id:
            return self.pricing_schema
        return None


class PricingSchemaServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_returns_active_schema(self):
        schema = sample_schema()
        service = PricingService(session=object())
        service.schemas = FakePricingSchemaRepository(schema)

        result = await service.get_pricing_schema(2)

        self.assertEqual(result.product_id, 2)
        self.assertEqual(result.scenario, "premium_by_coverage")
        self.assertEqual(result.schema_version, "2026-06-09.v1")
        self.assertEqual(result.schema_definition["title"], "达尔文12号重大疾病保险试算")

    async def test_missing_schema_raises_not_found(self):
        service = PricingService(session=object())
        service.schemas = FakePricingSchemaRepository(None)

        with self.assertRaises(PricingSchemaNotFoundError):
            await service.get_pricing_schema(2)


class PricingSchemaRouterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.service = PricingService(session=object())
        self.previous_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_pricing_service] = lambda: self.service
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)

    async def test_get_pricing_schema_without_login(self):
        self.service.schemas = FakePricingSchemaRepository(sample_schema())

        response = await self.client.get("/api/v1/products/2/pricing-schema")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(set(body), {"product_id", "scenario", "schema_version", "schema"})
        self.assertEqual(body["product_id"], 2)
        self.assertEqual(body["scenario"], "premium_by_coverage")
        self.assertEqual(body["schema"]["title"], "达尔文12号重大疾病保险试算")
        self.assertNotIn("schema_definition", body)

    async def test_pricing_schema_not_found_contract(self):
        self.service.schemas = FakePricingSchemaRepository(None)

        response = await self.client.get("/api/v1/products/999/pricing-schema")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {
            "code": "PRICING_SCHEMA_NOT_FOUND",
            "message": "Pricing schema not found",
        })

    async def test_route_is_public_and_registered(self):
        schema = app.openapi()
        path = schema["paths"]["/api/v1/products/{product_id}/pricing-schema"]["get"]
        self.assertNotIn("security", path)
        self.assertIn("/api/v1/products/{product_id}", schema["paths"])


if __name__ == "__main__":
    unittest.main()

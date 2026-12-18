import unittest
from decimal import Decimal

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.modules.product.exceptions import ProductNotFoundError
from app.modules.product.models import Product
from app.modules.product.router import get_product_service
from app.modules.product.service import ProductService


def sample_product(product_id: int = 6) -> Product:
    return Product(
        id=product_id,
        name="众安尊享e生百万医疗险2026版",
        clause_name="众安尊享e生百万医疗险2026版条款.pdf",
        category="medical",
        insurer="众安保险",
        image_url=None,
        description="百万医疗险产品。",
        min_premium=Decimal("255.00"),
        max_premium=Decimal("1420.00"),
        target_group="30天-70周岁（1-6类职业）",
        highlights=None,
        status="active",
    )


class FakeProductRepository:
    def __init__(self, product: Product | None):
        self.product = product

    async def get_by_id(self, product_id: int):
        if self.product and self.product.id == product_id:
            return self.product
        return None


class ProductDetailServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_returns_product(self):
        product = sample_product()
        service = ProductService(session=object())
        service.repository = FakeProductRepository(product)

        result = await service.get_product(6)

        self.assertIs(result, product)

    async def test_missing_product_raises_not_found(self):
        service = ProductService(session=object())
        service.repository = FakeProductRepository(None)

        with self.assertRaises(ProductNotFoundError):
            await service.get_product(999)


class ProductDetailRouterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.service = ProductService(session=object())
        self.previous_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_product_service] = lambda: self.service
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)

    async def test_get_product_detail_without_login(self):
        self.service.repository = FakeProductRepository(sample_product())

        response = await self.client.get("/api/v1/products/6")

        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["id"], 6)
        self.assertEqual(body["name"], "众安尊享e生百万医疗险2026版")
        self.assertEqual(body["min_premium"], "255.00")
        self.assertEqual(body["highlights"], [])
        self.assertIsNone(body["image_url"])

    async def test_product_not_found_error_contract(self):
        self.service.repository = FakeProductRepository(None)

        response = await self.client.get("/api/v1/products/999")

        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {
            "code": "PRODUCT_NOT_FOUND",
            "message": "Product not found",
        })

    async def test_existing_static_form_routes_are_still_registered(self):
        paths = app.openapi()["paths"]
        for path in (
            "/api/v1/products",
            "/api/v1/products/page",
            "/api/v1/products/candidates",
            "/api/v1/products/{product_id}",
        ):
            self.assertIn(path, paths)


if __name__ == "__main__":
    unittest.main()

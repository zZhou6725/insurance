import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from uuid import uuid4

from httpx import ASGITransport, AsyncClient

from app.main import app
from app.modules.auth.dependencies import get_current_user_id
from app.modules.order.exceptions import (
    IdempotencyConflictError,
    InvalidOrderRequestError,
    OrderNotFoundError,
    QuoteNotFoundError,
)
from app.modules.order.router import get_order_service
from app.modules.order.schemas import OrderCreateItem, OrderCreateRequest
from app.modules.order.service import OrderService
from app.modules.premium.models import PremiumQuote
from app.modules.product.models import Product


PRODUCTS = {
    2: Product(
        id=2,
        name="达尔文12号重大疾病保险",
        clause_name="条款.pdf",
        category="critical_illness",
        insurer="复星联合健康保险",
        description="重疾险",
        highlights=[],
        status="active",
    ),
    6: Product(
        id=6,
        name="众安尊享e生百万医疗险2026版",
        clause_name="条款.pdf",
        category="medical",
        insurer="众安保险",
        description="医疗险",
        highlights=[],
        status="active",
    ),
}


def make_quote(product_id: int = 2, total: str = "330.00", user_id: int | None = None):
    now = datetime.now(timezone.utc)
    return PremiumQuote(
        id=uuid4(),
        user_id=user_id,
        product_id=product_id,
        request_params={},
        result={},
        total_premium=Decimal(total),
        pricing_mode="mock_adapter",
        expires_at=now + timedelta(days=1),
        created_at=now,
    )


class FakeOrderRepository:
    def __init__(self):
        self.orders = []

    async def list_by_user(self, user_id):
        return sorted(
            [order for order in self.orders if order.user_id == user_id],
            key=lambda order: (order.created_at, str(order.id)),
            reverse=True,
        )

    async def get_by_id_for_user(self, order_id, user_id):
        return next(
            (
                order
                for order in self.orders
                if order.id == order_id and order.user_id == user_id
            ),
            None,
        )

    async def get_by_idempotency_key(self, key):
        return next(
            (order for order in self.orders if order.idempotency_key == key),
            None,
        )

    async def add(self, order):
        self.orders.append(order)


class FakeQuoteRepository:
    def __init__(self, quotes):
        self.quotes = quotes

    async def get_by_ids(self, quote_ids):
        return [quote for quote in self.quotes if quote.id in quote_ids]


class FakeSession:
    def __init__(self):
        self.commits = 0
        self.rollbacks = 0

    async def get(self, model, identity):
        if model is Product:
            return PRODUCTS.get(identity)
        return None

    async def commit(self):
        self.commits += 1

    async def rollback(self):
        self.rollbacks += 1


def make_service(quotes):
    session = FakeSession()
    service = OrderService(session)
    service.repository = FakeOrderRepository()
    service.quotes = FakeQuoteRepository(quotes)
    return service, session


class OrderServiceTests(unittest.IsolatedAsyncioTestCase):
    async def test_create_order_from_quote_ids(self):
        q1 = make_quote(2, "330.00")
        q2 = make_quote(6, "300.00")
        service, session = make_service([q1, q2])

        order = await service.create_order(
            7,
            OrderCreateRequest(
                quote_ids=[q1.id, q2.id],
                recommendation_snapshot={"plan_name": "基础保障方案"},
            ),
        )

        self.assertEqual(order.user_id, 7)
        self.assertEqual(order.status, "pending_payment")
        self.assertEqual(order.total_premium, Decimal("630.00"))
        self.assertEqual(order.quote_ids, [q1.id, q2.id])
        self.assertRegex(order.order_number, r"^ORD-\d{14}-[0-9A-F]{8}$")
        self.assertEqual(
            [(item.product_id, item.product_name) for item in order.items],
            [(2, "达尔文12号重大疾病保险"), (6, "众安尊享e生百万医疗险2026版")],
        )
        self.assertEqual(order.recommendation_snapshot, {"plan_name": "基础保障方案"})
        self.assertEqual(len(service.repository.orders), 1)
        self.assertEqual(session.commits, 1)

    async def test_create_order_from_items_only_and_camel_case_aliases(self):
        q = make_quote(2, "330.00")
        service, _ = make_service([q])

        order = await service.create_order(
            7,
            OrderCreateRequest.model_validate({
                "items": [{"quote_id": str(q.id), "product_id": 2}],
                "threadId": str(uuid4()),
            }),
        )

        self.assertEqual(order.quote_ids, [q.id])
        self.assertEqual(order.items[0].quote_id, q.id)
        self.assertEqual(order.total_premium, Decimal("330.00"))

        model = OrderCreateRequest.model_validate({"quoteIds": [str(q.id)]})
        self.assertEqual(model.quote_ids, [q.id])
        model2 = OrderCreateRequest.model_validate({"quote_ids": [str(q.id)]})
        self.assertEqual(model2.quote_ids, [q.id])

    async def test_create_order_errors(self):
        q = make_quote(2, "330.00")
        foreign = make_quote(2, "330.00", user_id=8)
        service, session = make_service([q, foreign])

        with self.assertRaises(QuoteNotFoundError):
            await service.create_order(7, OrderCreateRequest(quote_ids=[uuid4()]))
        with self.assertRaises(QuoteNotFoundError):
            await service.create_order(7, OrderCreateRequest(quote_ids=[foreign.id]))
        with self.assertRaises(InvalidOrderRequestError):
            await service.create_order(
                7,
                OrderCreateRequest(items=[OrderCreateItem(quote_id=q.id, product_id=6)]),
            )
        with self.assertRaises(InvalidOrderRequestError):
            await service.create_order(7, OrderCreateRequest())
        with self.assertRaises(InvalidOrderRequestError):
            await service.create_order(
                7,
                OrderCreateRequest(
                    items=[
                        OrderCreateItem(quote_id=q.id, product_id=2),
                        OrderCreateItem(quote_id=q.id, product_id=2),
                    ]
                ),
            )
        self.assertEqual(service.repository.orders, [])
        self.assertEqual(session.commits, 0)
        self.assertEqual(session.rollbacks, 3)

    async def test_idempotent_create_and_conflict(self):
        q = make_quote(2, "330.00")
        service, session = make_service([q])
        payload = OrderCreateRequest(
            quote_ids=[q.id],
            idempotency_key="student-demo-001",
            recommendation_snapshot={"plan_name": "演示方案"},
        )

        first = await service.create_order(7, payload)
        second = await service.create_order(7, payload)

        self.assertEqual(first.id, second.id)
        self.assertEqual(len(service.repository.orders), 1)
        self.assertEqual(session.commits, 1)
        self.assertEqual(service.repository.orders[0].idempotency_key, "student-demo-001")
        self.assertIsNotNone(service.repository.orders[0].idempotency_fingerprint)

        with self.assertRaises(IdempotencyConflictError):
            await service.create_order(
                7,
                OrderCreateRequest(
                    quote_ids=[q.id],
                    idempotency_key="student-demo-001",
                    recommendation_snapshot={"plan_name": "不同方案"},
                ),
            )
        with self.assertRaises(IdempotencyConflictError):
            await service.create_order(8, payload)

    async def test_create_without_idempotency_key_creates_new_orders(self):
        q = make_quote(2, "330.00")
        service, _ = make_service([q])
        first = await service.create_order(7, OrderCreateRequest(quote_ids=[q.id]))
        second = await service.create_order(7, OrderCreateRequest(quote_ids=[q.id]))
        self.assertNotEqual(first.id, second.id)
        self.assertEqual(len(service.repository.orders), 2)

    async def test_list_detail_cancel_and_ownership(self):
        q = make_quote(2, "330.00")
        service, session = make_service([q])
        first = await service.create_order(7, OrderCreateRequest(quote_ids=[q.id]))
        second = await service.create_order(8, OrderCreateRequest(quote_ids=[q.id]))

        listed = await service.list_orders(7)
        self.assertEqual([item.id for item in listed.items], [first.id])

        detail = await service.get_order(first.id, 7)
        self.assertEqual(detail.id, first.id)
        with self.assertRaises(OrderNotFoundError):
            await service.get_order(second.id, 7)

        cancelled = await service.cancel_order(first.id, 7)
        self.assertEqual(cancelled.status, "cancelled")
        again = await service.cancel_order(first.id, 7)
        self.assertEqual(again.status, "cancelled")
        self.assertEqual(session.commits, 4)
        self.assertEqual(session.rollbacks, 0)


class OrderRouterTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.quote = make_quote(2, "330.00")
        self.service, self.session = make_service([self.quote])
        self.other_order = await self.service.create_order(
            8, OrderCreateRequest(quote_ids=[self.quote.id])
        )
        self.previous_overrides = dict(app.dependency_overrides)
        app.dependency_overrides[get_order_service] = lambda: self.service
        app.dependency_overrides[get_current_user_id] = lambda: 7
        self.client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")

    async def asyncTearDown(self):
        await self.client.aclose()
        app.dependency_overrides.clear()
        app.dependency_overrides.update(self.previous_overrides)

    async def test_create_list_detail_cancel_contract(self):
        payload = {
            "quoteIds": [str(self.quote.id)],
            "items": [{"quote_id": str(self.quote.id), "product_id": 2}],
            "idempotency_key": "router-demo-001",
            "threadId": str(uuid4()),
            "recommendation_snapshot": {"plan_name": "演示方案"},
        }
        created_response = await self.client.post("/api/v1/orders", json=payload)
        self.assertEqual(created_response.status_code, 200)
        created = created_response.json()
        self.assertEqual(created["status"], "pending_payment")
        self.assertEqual(created["total_premium"], "330.00")
        self.assertEqual(created["user_id"], 7)
        self.assertEqual(created["items"][0]["product_name"], "达尔文12号重大疾病保险")
        self.assertEqual(created["idempotency_key"], "router-demo-001")
        self.assertEqual(created_response.json()["quote_ids"], [str(self.quote.id)])

        repeated = await self.client.post("/api/v1/orders", json=payload)
        self.assertEqual(repeated.status_code, 200)
        self.assertEqual(repeated.json()["id"], created["id"])
        self.assertEqual(len([o for o in self.service.repository.orders if o.user_id == 7]), 1)

        conflict = await self.client.post(
            "/api/v1/orders",
            json={**payload, "recommendation_snapshot": {"plan_name": "其他方案"}},
        )
        self.assertEqual(conflict.status_code, 409)
        self.assertEqual(conflict.json()["code"], "IDEMPOTENCY_CONFLICT")

        listed = await self.client.get("/api/v1/orders")
        self.assertEqual(listed.status_code, 200)
        self.assertEqual([item["id"] for item in listed.json()["items"]], [created["id"]])

        detail = await self.client.get(f"/api/v1/orders/{created['id']}")
        self.assertEqual(detail.status_code, 200)
        self.assertEqual(detail.json()["order_number"], created["order_number"])

        hidden = await self.client.get(f"/api/v1/orders/{self.other_order.id}")
        self.assertEqual(hidden.status_code, 404)
        self.assertEqual(hidden.json(), {"code": "ORDER_NOT_FOUND", "message": "Order not found"})

        cancelled = await self.client.post(f"/api/v1/orders/{created['id']}/cancel")
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(cancelled.json()["status"], "cancelled")

    async def test_missing_quote_contract(self):
        response = await self.client.post(
            "/api/v1/orders",
            json={"quote_ids": [str(uuid4())], "idempotency_key": "missing-quote"},
        )
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json(), {"code": "QUOTE_NOT_FOUND", "message": "Quote not found"})

    async def test_order_routes_require_login(self):
        schema = app.openapi()
        for path, method in (
            ("/api/v1/orders", "get"),
            ("/api/v1/orders", "post"),
            ("/api/v1/orders/{order_id}", "get"),
            ("/api/v1/orders/{order_id}/cancel", "post"),
        ):
            self.assertTrue(schema["paths"][path][method].get("security"))


if __name__ == "__main__":
    unittest.main()

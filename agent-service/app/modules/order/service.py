import hashlib
import json
from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.order.exceptions import (
    IdempotencyConflictError,
    InvalidOrderRequestError,
    OrderNotFoundError,
    QuoteNotFoundError,
)
from app.modules.order.models import Order
from app.modules.order.repository import OrderRepository
from app.modules.order.schemas import (
    OrderCreateRequest,
    OrderItemResponse,
    OrderListResponse,
    OrderResponse,
)
from app.modules.premium.models import PremiumQuote
from app.modules.premium.repository import PremiumQuoteRepository
from app.modules.product.models import Product


class OrderService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = OrderRepository(session)
        self.quotes = PremiumQuoteRepository(session)

    async def list_orders(self, user_id: int) -> OrderListResponse:
        orders = await self.repository.list_by_user(user_id)
        return OrderListResponse(items=[OrderResponse.model_validate(order) for order in orders])

    async def get_order(self, order_id: UUID, user_id: int) -> OrderResponse:
        order = await self.repository.get_by_id_for_user(order_id, user_id)
        if order is None:
            raise OrderNotFoundError
        return OrderResponse.model_validate(order)

    async def cancel_order(self, order_id: UUID, user_id: int) -> OrderResponse:
        try:
            order = await self.repository.get_by_id_for_user(order_id, user_id)
            if order is None:
                raise OrderNotFoundError
            if order.status != "cancelled":
                order.status = "cancelled"
                order.updated_at = datetime.now(timezone.utc)
            await self.session.commit()
            return OrderResponse.model_validate(order)
        except Exception:
            await self.session.rollback()
            raise

    async def create_order(self, user_id: int, data: OrderCreateRequest) -> OrderResponse:
        quote_ids = list(dict.fromkeys(data.quote_ids))
        if data.items is not None:
            if not data.items:
                raise InvalidOrderRequestError("items must not be empty when provided")
            item_quote_ids = list(dict.fromkeys(item.quote_id for item in data.items))
            if len(item_quote_ids) != len(data.items):
                raise InvalidOrderRequestError("duplicate items are not allowed")
            if quote_ids:
                if set(item_quote_ids) != set(quote_ids):
                    raise InvalidOrderRequestError("items must correspond to quote_ids")
            else:
                quote_ids = item_quote_ids
        if not quote_ids:
            raise InvalidOrderRequestError("quote_ids or items is required")

        idempotency_key = (data.idempotency_key or "").strip() or None
        confirmation_id = (data.confirmation_id or "").strip() or None
        fingerprint = self._fingerprint(
            quote_ids,
            data.items,
            data.thread_id,
            confirmation_id,
            data.recommendation_snapshot,
        )

        if idempotency_key:
            existing = await self.repository.get_by_idempotency_key(idempotency_key)
            if existing is not None:
                return self._existing_idempotent_order(existing, user_id, fingerprint)

        try:
            quotes = await self.quotes.get_by_ids(quote_ids)
            quotes_by_id = {quote.id: quote for quote in quotes}
            if len(quotes_by_id) != len(quote_ids):
                raise QuoteNotFoundError
            for quote in quotes:
                if quote.user_id is not None and quote.user_id != user_id:
                    raise QuoteNotFoundError

            if data.items is None:
                item_specs = [(quote_id, quotes_by_id[quote_id].product_id) for quote_id in quote_ids]
            else:
                item_specs = []
                for item in data.items:
                    quote = quotes_by_id.get(item.quote_id)
                    if quote is None:
                        raise QuoteNotFoundError
                    if item.product_id != quote.product_id:
                        raise InvalidOrderRequestError("item product_id does not match quote")
                    item_specs.append((item.quote_id, item.product_id))

            product_names: dict[int, str | None] = {}
            for product_id in {product_id for _, product_id in item_specs}:
                product = await self.session.get(Product, product_id)
                product_names[product_id] = product.name if product is not None else None
            items = [
                OrderItemResponse(
                    quote_id=quote_id,
                    product_id=product_id,
                    product_name=product_names.get(product_id),
                )
                for quote_id, product_id in item_specs
            ]
            total_premium = sum(
                (quotes_by_id[quote_id].total_premium for quote_id in quote_ids),
                Decimal("0"),
            )
            now = datetime.now(timezone.utc)
            order = Order(
                id=uuid4(),
                user_id=user_id,
                thread_id=data.thread_id,
                order_number=f"ORD-{now.strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:8].upper()}",
                confirmation_id=confirmation_id,
                idempotency_key=idempotency_key,
                items=[item.model_dump(mode="json") for item in items],
                quote_ids=quote_ids,
                total_premium=total_premium.quantize(Decimal("0.01")),
                recommendation_snapshot=data.recommendation_snapshot,
                status="pending_payment",
                idempotency_fingerprint=fingerprint if idempotency_key else None,
                created_at=now,
                updated_at=now,
            )
            await self.repository.add(order)
            await self.session.commit()
            return OrderResponse.model_validate(order)
        except IntegrityError:
            await self.session.rollback()
            if idempotency_key:
                existing = await self.repository.get_by_idempotency_key(idempotency_key)
                if existing is not None:
                    return self._existing_idempotent_order(existing, user_id, fingerprint)
            raise
        except Exception:
            await self.session.rollback()
            raise

    @staticmethod
    def _existing_idempotent_order(order: Order, user_id: int, fingerprint: str) -> OrderResponse:
        if order.user_id != user_id or order.idempotency_fingerprint != fingerprint:
            raise IdempotencyConflictError
        return OrderResponse.model_validate(order)

    @staticmethod
    def _fingerprint(
        quote_ids: list[UUID],
        items,
        thread_id: UUID | None,
        confirmation_id: str | None,
        recommendation_snapshot,
    ) -> str:
        payload = {
            "quote_ids": sorted(str(quote_id) for quote_id in quote_ids),
            "items": (
                sorted(
                    [
                        {"quote_id": str(item.quote_id), "product_id": item.product_id}
                        for item in items
                    ],
                    key=lambda item: (item["quote_id"], item["product_id"]),
                )
                if items is not None
                else None
            ),
            "thread_id": str(thread_id) if thread_id is not None else None,
            "confirmation_id": confirmation_id,
            "recommendation_snapshot": recommendation_snapshot,
        }
        canonical = json.dumps(
            payload,
            ensure_ascii=False,
            sort_keys=True,
            separators=(",", ":"),
        )
        return hashlib.sha256(canonical.encode("utf-8")).hexdigest()

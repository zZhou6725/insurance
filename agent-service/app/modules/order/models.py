from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import ARRAY, BigInteger, ForeignKey, Numeric, String, text
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.common.models import Base, CreateAtMixin, UpdateAtMixin
from app.modules.auth.models import User  # 注册 users 表，保证独立调用 OrderService 时外键可解析


class Order(Base, CreateAtMixin, UpdateAtMixin):
    """投保演示订单。"""

    __tablename__ = "orders"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    thread_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True))
    order_number: Mapped[str] = mapped_column(String(40), unique=True)
    confirmation_id: Mapped[str | None] = mapped_column(String(60), unique=True)
    idempotency_key: Mapped[str | None] = mapped_column(String(160), unique=True)
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB)
    quote_ids: Mapped[list[UUID]] = mapped_column(
        ARRAY(PG_UUID(as_uuid=True)),
        default=list,
        server_default=text("'{}'::uuid[]"),
    )
    total_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    recommendation_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(
        String(30),
        default="pending_payment",
        server_default="pending_payment",
    )
    idempotency_fingerprint: Mapped[str | None] = mapped_column(String(64))

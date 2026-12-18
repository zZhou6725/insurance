from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID, uuid4

from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.common.models import Base, CreateAtMixin, UpdateAtMixin
from app.modules.product.models import Product


class Policy(Base, CreateAtMixin, UpdateAtMixin):
    """教学演示生成的保险保单。"""

    __tablename__ = "policies"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("users.id"))
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"))
    plan_item_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("insurance_plan_items.id", ondelete="SET NULL"),
        unique=True,
    )
    policy_number: Mapped[str] = mapped_column(String(60), unique=True)
    application_no: Mapped[str | None] = mapped_column(String(60), unique=True)
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    holder_name: Mapped[str | None] = mapped_column(String(80))
    insured_name: Mapped[str | None] = mapped_column(String(80))
    insured_id_no_masked: Mapped[str | None] = mapped_column(String(40))
    insured_phone: Mapped[str | None] = mapped_column(String(40))
    coverage_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    premium_amount: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    payment_frequency: Mapped[str | None] = mapped_column(String(30))
    beneficiary: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    policy_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    coverage_snapshot: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    paid_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    issued_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    product: Mapped[Product] = relationship()

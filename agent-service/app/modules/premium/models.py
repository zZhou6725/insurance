from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from decimal import Decimal
from sqlalchemy import BigInteger, DateTime, ForeignKey, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.common.models import Base, CreateAtMixin


class ProductPricingSchema(Base, CreateAtMixin):
    """产品当前生效的保费试算模板。"""

    __tablename__ = "product_pricing_schemas"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[int] = mapped_column(BigInteger)
    scenario: Mapped[str] = mapped_column(String(80), default="premium_by_coverage")
    schema_version: Mapped[str] = mapped_column(String(80))
    schema_json: Mapped[dict[str, Any]] = mapped_column(JSONB)
    schema_hash: Mapped[str | None] = mapped_column(String(64))
    status: Mapped[str] = mapped_column(String(20), default="draft", server_default="draft")
    activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class InsurerApiAdapter(Base, CreateAtMixin):
    """保险公司试算适配器配置。"""

    __tablename__ = "insurer_api_adapters"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    insurer_code: Mapped[str] = mapped_column(String(80), unique=True)
    adapter_type: Mapped[str] = mapped_column(String(40))
    adapter_name: Mapped[str] = mapped_column(String(120))
    base_url: Mapped[str | None] = mapped_column(String(500))
    auth_type: Mapped[str] = mapped_column(String(40), default="none", server_default="none")
    config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")


class ProductPricingBinding(Base, CreateAtMixin):
    """产品、试算模板、适配器及字段映射之间的绑定。"""

    __tablename__ = "product_pricing_bindings"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"))
    pricing_schema_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("product_pricing_schemas.id")
    )
    adapter_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("insurer_api_adapters.id")
    )
    external_product_code: Mapped[str] = mapped_column(String(120))
    api_code: Mapped[str] = mapped_column(String(120))
    field_mapping: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    response_mapping: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    mock_config: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")
    pricing_schema: Mapped[ProductPricingSchema] = relationship()
    adapter: Mapped[InsurerApiAdapter] = relationship()


class PremiumQuote(Base, CreateAtMixin):
    """已生成的保费试算报价。"""

    __tablename__ = "premium_quotes"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True, default=uuid4)
    user_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("users.id"))
    product_id: Mapped[int] = mapped_column(BigInteger, ForeignKey("products.id"))
    request_params: Mapped[dict[str, Any]] = mapped_column(JSONB)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB)
    total_premium: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    pricing_mode: Mapped[str] = mapped_column(String(30))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    pricing_schema_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("product_pricing_schemas.id")
    )
    schema_version: Mapped[str | None] = mapped_column(String(80))
    adapter_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("insurer_api_adapters.id")
    )
    answers: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    external_request: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    external_response: Mapped[dict[str, Any] | None] = mapped_column(JSONB)

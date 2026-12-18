from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class PricingSchemaResponse(BaseModel):
    """指定产品当前生效的保费试算模板。"""

    model_config = ConfigDict(populate_by_name=True)

    product_id: int
    scenario: str
    schema_version: str
    schema_definition: dict[str, Any] = Field(alias="schema")


class PremiumCalculateRequest(BaseModel):
    """保费试算请求。product_id 的缺失由业务层返回文档约定的错误码。"""

    product_id: int | None = None
    scenario: str = "premium_by_coverage"
    answers: dict[str, Any] = Field(default_factory=dict)


class PremiumBreakdownItem(BaseModel):
    item: str
    name: str
    premium: str
    source: dict[str, Any] = Field(default_factory=dict)


class PremiumQuoteResponse(BaseModel):
    quote_id: str
    product_id: int
    plan_code: str
    pricing_mode: str
    annual_premium: str
    payment_frequency: str
    breakdown: list[PremiumBreakdownItem]
    warnings: list[str]
    expires_at: datetime

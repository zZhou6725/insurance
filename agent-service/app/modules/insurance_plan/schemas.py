from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID


from pydantic import BaseModel, ConfigDict, Field, model_validator

class InsurancePlanItemCreate(BaseModel):
    """保险方案项"""

    product_id: int
    product_name: str = Field(description="产品的名称") # 用于方案展示
    category: str = Field(description="产品的险种类型") # 用于方案展示
    priority: int = Field(default=1, ge=1)
    recommendation_reason: str | None = None
    annual_premium_budget: Decimal | None = Field(default=None, ge=0, description="该产品的最低保费")


class InsurancePlanCreate(BaseModel):
    """保险方案"""

    plan_name: str = Field(min_length=1, max_length=120)
    summary: str | None = None
    budget_note: str | None = None
    insured_profile: dict[str, Any] = Field(default_factory=dict)
    items: list[InsurancePlanItemCreate] = Field(min_length=1)


class InsurancePlanProductSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    category: str


class InsurancePlanItemResponse(BaseModel):
    id: UUID
    plan_id: UUID
    product_id: int
    category: str
    priority: int
    recommendation_reason: str | None = None
    annual_premium_budget: Decimal | None = None
    status: str
    product: InsurancePlanProductSummary | None = None


class InsurancePlanResponse(BaseModel):
    id: UUID
    user_id: int
    plan_name: str
    summary: str | None = None
    budget_note: str | None = None
    insured_profile: dict[str, Any] | None = None
    status: str
    annual_premium_budget: Decimal | None = None
    version: int
    created_at: datetime
    updated_at: datetime
    items: list[InsurancePlanItemResponse]


class InsurancePlanListResponse(BaseModel):
    items: list[InsurancePlanResponse]


class InsurancePlanSaveItem(BaseModel):
    product_id: int
    category: str = Field(min_length=1, max_length=50)
    priority: int = Field(default=1, ge=1)
    recommendation_reason: str | None = None
    annual_premium_budget: Decimal | None = Field(default=None, ge=0)


class InsurancePlanSaveRequest(BaseModel):
    """PUT /insurance-plans/current 的保存请求。"""

    plan_name: str = Field(min_length=1, max_length=120)
    summary: str | None = None
    budget_note: str | None = None
    insured_profile: dict[str, Any] = Field(default_factory=dict)
    items: list[InsurancePlanSaveItem] = Field(min_length=1)

    @model_validator(mode="after")
    def ensure_unique_products(self) -> "InsurancePlanSaveRequest":
        product_ids = [item.product_id for item in self.items]
        if len(product_ids) != len(set(product_ids)):
            raise ValueError("items[].product_id must be unique")
        return self


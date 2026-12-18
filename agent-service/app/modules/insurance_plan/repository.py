from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy.sql import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.modules.product.models import Product
from app.modules.insurance_plan.models import (
    InsurancePlan,
    InsurancePlanItem,
)
from app.modules.insurance_plan.schemas import InsurancePlanCreate, InsurancePlanSaveRequest


class InsurancePlanRepository:
    def __init__(self, session: AsyncSession):
        self.session = session

    async def list_by_user(self, user_id: int) -> list[InsurancePlan]:
        """查询用户全部方案，最近更新的在前"""

        plans = await self.session.scalars(
            select(InsurancePlan)
            .where(InsurancePlan.user_id == user_id)
            .options(
                selectinload(InsurancePlan.items).selectinload(InsurancePlanItem.product)
            )
            .order_by(
                InsurancePlan.updated_at.desc(),
                InsurancePlan.created_at.desc(),
            )
        )
        return list(plans.all())

    async def get_current_for_user(self, user_id: int) -> InsurancePlan | None:
        """查询用户最近更新、且尚未全部投保的方案。"""

        return await self.session.scalar(
            select(InsurancePlan)
            .where(
                InsurancePlan.user_id == user_id,
                InsurancePlan.status.in_(("uninsured", "applying")),
            )
            .options(
                selectinload(InsurancePlan.items).selectinload(InsurancePlanItem.product)
            )
            .order_by(
                InsurancePlan.updated_at.desc(),
                InsurancePlan.created_at.desc(),
            )
            .limit(1)
        )

    async def get_by_id_for_user(self, plan_id, user_id: int) -> InsurancePlan | None:
        return await self.session.scalar(
            select(InsurancePlan)
            .where(
                InsurancePlan.id == plan_id,
                InsurancePlan.user_id == user_id,
            )
            .options(
                selectinload(InsurancePlan.items).selectinload(InsurancePlanItem.product)
            )
        )

    async def save_current(
        self,
        user_id: int,
        data: InsurancePlanSaveRequest,
        products: dict[int, Product],
    ) -> InsurancePlan:
        plan = await self.get_current_for_user(user_id)
        now = datetime.now(timezone.utc)
        if plan is None:
            plan = InsurancePlan(
                user_id=user_id,
                version=1,
                status="uninsured",
                created_at=now,
                updated_at=now,
                items=[],
            )
            self.session.add(plan)
        else:
            plan.version = (plan.version or 1) + 1
        plan.plan_name = data.plan_name
        plan.summary = data.summary
        plan.budget_note = data.budget_note
        plan.insured_profile = data.insured_profile
        plan.updated_at = now

        existing_by_product = {item.product_id: item for item in plan.items}
        incoming_products = {item.product_id for item in data.items}
        for item_data in data.items:
            existing = existing_by_product.get(item_data.product_id)
            if existing is None:
                existing = InsurancePlanItem(
                    product_id=item_data.product_id,
                    status="uninsured",
                    product=products[item_data.product_id],
                )
                plan.items.append(existing)
            existing.category = item_data.category
            existing.priority = item_data.priority
            existing.recommendation_reason = item_data.recommendation_reason
            existing.annual_premium_budget = item_data.annual_premium_budget
            existing.updated_at = now

        for existing in list(plan.items):
            if existing.product_id not in incoming_products and existing.status != "insured":
                plan.items.remove(existing)
                existing.plan = None

        statuses = [item.status for item in plan.items]
        if statuses and all(status == "insured" for status in statuses):
            plan.status = "insured"
        elif any(status == "insured" for status in statuses):
            plan.status = "applying"
        else:
            plan.status = "uninsured"

        budget_values = [
            item.annual_premium_budget
            for item in plan.items
            if item.annual_premium_budget is not None
        ]
        plan.annual_premium_budget = (
            sum(budget_values, Decimal("0")) if budget_values else None
        )
        await self.session.flush()
        return plan

    async def create(
        self,
        user_id: int,
        data: InsurancePlanCreate,
    ) -> InsurancePlan:
        # 1.计算方案年缴总预算
        item_budgets = [
            item.annual_premium_budget
            for item in data.items
            if item.annual_premium_budget is not None
        ]
        annual_premium_budget = (
            sum(item_budgets, Decimal("0"))
            if item_budgets
            else None
        )

        # 2.保存保险方案
        plan = InsurancePlan(
            user_id=user_id,
            plan_name=data.plan_name,
            summary=data.summary,
            budget_note=data.budget_note,
            insured_profile=data.insured_profile,
            annual_premium_budget=annual_premium_budget,
        )
        self.session.add(plan)
        await self.session.flush()

        # 3.保存方案项
        plan_items = [
            InsurancePlanItem(
                plan_id=plan.id,
                product_id=item.product_id,
                category=item.category,
                priority=item.priority,
                recommendation_reason=item.recommendation_reason,
                annual_premium_budget=item.annual_premium_budget,
            )
            for item in data.items
        ]
        self.session.add_all(plan_items)
        return plan

from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation
from uuid import UUID, uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.auth.models import User
from app.modules.insurance_plan.exceptions import (
    InsurancePlanNotFoundError,
    PlanItemNotFoundError,
)
from app.modules.product.exceptions import ProductNotFoundError
from app.modules.product.models import Product
from app.modules.policy.models import Policy
from app.modules.policy.repository import PolicyRepository
from app.modules.insurance_plan.repository import InsurancePlanRepository
from app.modules.insurance_plan.models import InsurancePlan
from app.modules.insurance_plan.schemas import (
    InsurancePlanCreate,
    InsurancePlanListResponse,
    InsurancePlanItemResponse,
    InsurancePlanProductSummary,
    InsurancePlanResponse,
    InsurancePlanSaveRequest,
)


class InsurancePlanService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.repository = InsurancePlanRepository(session)
        self.policies = PolicyRepository(session)

    async def create_plan(
        self,
        user_id: int,
        data: InsurancePlanCreate,
    ) -> UUID:
        try:
            plan = await self.repository.create(
                user_id=user_id,
                data=data,
            )
            await self.session.commit()
            return plan.id
        except Exception:
            await self.session.rollback()
            raise

    async def list_plans(self, user_id: int) -> InsurancePlanListResponse:
        plans = await self.repository.list_by_user(user_id)
        return InsurancePlanListResponse(
            items=[self._to_response(plan) for plan in plans]
        )

    async def get_current_plan(self, user_id: int) -> InsurancePlanResponse:
        plan = await self.repository.get_current_for_user(user_id)
        if plan is None:
            raise InsurancePlanNotFoundError
        return self._to_response(plan)

    async def get_plan(self, plan_id: UUID, user_id: int) -> InsurancePlanResponse:
        plan = await self.repository.get_by_id_for_user(plan_id, user_id)
        if plan is None:
            raise InsurancePlanNotFoundError
        return self._to_response(plan)

    async def save_current_plan(
        self,
        user_id: int,
        data: InsurancePlanSaveRequest,
    ) -> InsurancePlanResponse:
        try:
            products: dict[int, Product] = {}
            for product_id in dict.fromkeys(item.product_id for item in data.items):
                product = await self.session.get(Product, product_id)
                if product is None:
                    raise ProductNotFoundError
                products[product_id] = product

            plan = await self.repository.save_current(user_id, data, products)
            await self.session.commit()
            saved = await self.repository.get_by_id_for_user(plan.id, user_id)
            if saved is None:
                raise InsurancePlanNotFoundError
            return self._to_response(saved)
        except Exception:
            await self.session.rollback()
            raise

    async def mark_item_insured(
        self,
        plan_id: UUID,
        item_id: UUID,
        user_id: int,
    ) -> InsurancePlanResponse:
        try:
            plan = await self.repository.get_by_id_for_user(plan_id, user_id)
            if plan is None:
                raise PlanItemNotFoundError
            item = next((entry for entry in (plan.items or []) if entry.id == item_id), None)
            if item is None:
                raise PlanItemNotFoundError

            now = datetime.now(timezone.utc)
            changed = False
            if item.status != "insured":
                item.status = "insured"
                item.updated_at = now
                changed = True

            policy = await self.policies.get_by_plan_item_id(item.id)
            if policy is None:
                user = await self.session.get(User, user_id)
                policy = self._build_teaching_policy(plan, item, user, now)
                await self.policies.add(policy)
                changed = True

            self._recalculate_plan_status(plan)
            if changed:
                plan.updated_at = now
            await self.session.commit()

            saved = await self.repository.get_by_id_for_user(plan.id, user_id)
            if saved is None:
                raise InsurancePlanNotFoundError
            return self._to_response(saved)
        except Exception:
            await self.session.rollback()
            raise

    @staticmethod
    def _recalculate_plan_status(plan: InsurancePlan) -> None:
        statuses = [entry.status for entry in (plan.items or [])]
        if statuses and all(status == "insured" for status in statuses):
            plan.status = "insured"
        elif any(status == "insured" for status in statuses):
            plan.status = "applying"
        else:
            plan.status = "uninsured"

    def _build_teaching_policy(
        self,
        plan: InsurancePlan,
        item,
        user: User | None,
        now: datetime,
    ) -> Policy:
        profile = plan.insured_profile or {}
        product = item.product
        profile_name = (
            profile.get("name")
            or profile.get("insured_name")
            or profile.get("holder_name")
        )
        fallback_name = (user.display_name or user.username) if user is not None else None
        holder_name = str(
            profile.get("holder_name") or profile_name or fallback_name or ""
        ).strip()[:80] or None
        insured_name = str(
            profile.get("insured_name") or profile_name or fallback_name or ""
        ).strip()[:80] or None
        insured_id_no_masked = str(
            profile.get("insured_id_no_masked") or profile.get("id_no_masked") or ""
        ).strip()[:40] or None
        insured_phone = str(
            profile.get("insured_phone") or profile.get("phone") or ""
        ).strip()[:40] or None
        beneficiary = (
            profile.get("beneficiary")
            if isinstance(profile.get("beneficiary"), dict)
            else {"type": "法定受益人"}
        )
        coverage_amount = self._decimal_or_none(profile.get("coverage_amount"))
        category = item.category or (product.category if product is not None else "")
        product_name = product.name if product is not None else ""
        token = uuid4().hex[:8].upper()
        stamp = now.strftime("%Y%m%d%H%M%S")
        annual_budget = (
            f"{item.annual_premium_budget:.2f}"
            if isinstance(item.annual_premium_budget, Decimal)
            else str(item.annual_premium_budget)
            if item.annual_premium_budget is not None
            else None
        )

        return Policy(
            user_id=plan.user_id,
            product_id=item.product_id,
            plan_item_id=item.id,
            policy_number=f"POL-DEMO-{stamp}-{token}",
            application_no=f"APP-DEMO-{stamp}-{token}",
            status="active",
            effective_at=now,
            expires_at=now + timedelta(days=365),
            holder_name=holder_name,
            insured_name=insured_name,
            insured_id_no_masked=insured_id_no_masked,
            insured_phone=insured_phone,
            coverage_amount=coverage_amount,
            premium_amount=item.annual_premium_budget,
            payment_frequency="annual",
            beneficiary=beneficiary,
            policy_snapshot={
                "plan_id": str(plan.id),
                "plan_name": plan.plan_name,
                "plan_version": plan.version,
                "plan_item_id": str(item.id),
                "product_id": item.product_id,
                "product_name": product_name,
                "category": category,
                "recommendation_reason": item.recommendation_reason,
                "annual_premium_budget": annual_budget,
            },
            coverage_snapshot={
                "category": category,
                "product_name": product_name,
                "coverage_amount": str(coverage_amount) if coverage_amount is not None else None,
            },
            paid_at=now,
            issued_at=now,
        )

    @staticmethod
    def _decimal_or_none(value) -> Decimal | None:
        if value is None or value == "" or isinstance(value, bool):
            return None
        try:
            return Decimal(str(value)).quantize(Decimal("0.01"))
        except (InvalidOperation, TypeError, ValueError):
            return None

    @staticmethod
    def _to_response(plan: InsurancePlan) -> InsurancePlanResponse:
        plan_items = sorted(plan.items or [], key=lambda item: (item.priority, str(item.id)))
        items = []
        for item in plan_items:
            product = item.product
            product_summary = (
                InsurancePlanProductSummary.model_validate(product) if product is not None else None
            )
            category = item.category or (product.category if product is not None else "")
            items.append(
                InsurancePlanItemResponse(
                    id=item.id,
                    plan_id=item.plan_id,
                    product_id=item.product_id,
                    category=category,
                    priority=item.priority,
                    recommendation_reason=item.recommendation_reason,
                    annual_premium_budget=item.annual_premium_budget,
                    status=item.status,
                    product=product_summary,
                )
            )
        return InsurancePlanResponse(
            id=plan.id,
            user_id=plan.user_id,
            plan_name=plan.plan_name,
            summary=plan.summary,
            budget_note=plan.budget_note,
            insured_profile=plan.insured_profile,
            status=plan.status,
            annual_premium_budget=plan.annual_premium_budget,
            version=plan.version,
            created_at=plan.created_at,
            updated_at=plan.updated_at,
            items=items,
        )

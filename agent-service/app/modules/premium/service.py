from datetime import datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from typing import Any
from uuid import uuid4

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.premium.exceptions import (
    InvalidPricingParamsError,
    MissingPricingParamsError,
    PricingAdapterUnavailableError,
    PricingBindingNotFoundError,
    PricingSchemaNotFoundError,
)
from app.modules.premium.models import PremiumQuote
from app.modules.premium.schemas import (
    PremiumBreakdownItem,
    PremiumCalculateRequest,
    PremiumQuoteResponse,
    PricingSchemaResponse,
)
from app.modules.premium.repository import (
    PremiumQuoteRepository,
    PricingBindingRepository,
    PricingSchemaRepository,
)


class PricingService:
    def __init__(self, session: AsyncSession):
        self.session = session
        self.schemas = PricingSchemaRepository(session)
        self.bindings = PricingBindingRepository(session)
        self.quotes = PremiumQuoteRepository(session)

    async def get_pricing_schema(self, product_id: int) -> PricingSchemaResponse:
        pricing_schema = await self.schemas.get_active_for_product(product_id)
        if pricing_schema is None:
            raise PricingSchemaNotFoundError
        return PricingSchemaResponse(
            product_id=pricing_schema.product_id,
            scenario=pricing_schema.scenario,
            schema_version=pricing_schema.schema_version,
            schema_definition=pricing_schema.schema_json,
        )

    async def calculate(self, request: PremiumCalculateRequest) -> PremiumQuoteResponse:
        if request.product_id is None:
            raise InvalidPricingParamsError("product_id is required")
        if request.product_id <= 0:
            raise InvalidPricingParamsError("product_id must be a positive integer")

        binding = await self.bindings.get_active_binding(request.product_id, request.scenario)
        if (
            binding is None
            or binding.pricing_schema is None
            or binding.adapter is None
        ):
            raise PricingBindingNotFoundError
        if binding.adapter.adapter_type != "mock":
            raise PricingAdapterUnavailableError

        schema_definition = binding.pricing_schema.schema_json or {}
        answers = self._validate_answers(schema_definition, dict(request.answers or {}))
        plan_code = str(answers.get("plan_code", "basic"))
        mock_config = binding.mock_config or {}
        annual_premium = self._calculate_mock(mock_config, answers, plan_code)

        now = datetime.now(timezone.utc)
        try:
            ttl_minutes = max(1, int(mock_config.get("quote_ttl_minutes", 30)))
        except (TypeError, ValueError):
            ttl_minutes = 30
        expires_at = now + timedelta(minutes=ttl_minutes)
        quote_id = uuid4()
        breakdown = [
            PremiumBreakdownItem(
                item="main",
                name=plan_code,
                premium=self._money(annual_premium),
                source={
                    "adapter": binding.adapter.insurer_code,
                    "mode": "mock",
                },
            )
        ]
        warnings = [
            "本结果由教学 mock adapter 生成，不构成真实保险报价",
            "真实产品保费以保险公司试算接口和核保结果为准",
        ]
        response = PremiumQuoteResponse(
            quote_id=str(quote_id),
            product_id=request.product_id,
            plan_code=plan_code,
            pricing_mode="mock_adapter",
            annual_premium=self._money(annual_premium),
            payment_frequency="annual",
            breakdown=breakdown,
            warnings=warnings,
            expires_at=expires_at,
        )
        result = response.model_dump(mode="json")
        external_request = self._map_external_request(binding.field_mapping or {}, answers)
        quote = PremiumQuote(
            id=quote_id,
            user_id=None,
            product_id=request.product_id,
            request_params={
                "product_id": request.product_id,
                "scenario": request.scenario,
                "answers": answers,
            },
            result=result,
            total_premium=annual_premium,
            pricing_mode="mock_adapter",
            expires_at=expires_at,
            pricing_schema_id=binding.pricing_schema_id,
            schema_version=binding.pricing_schema.schema_version,
            adapter_id=binding.adapter_id,
            answers=answers,
            external_request=external_request,
            external_response=result,
        )
        try:
            await self.quotes.add(quote)
            await self.session.commit()
        except Exception:
            await self.session.rollback()
            raise
        return response

    def _validate_answers(
        self,
        schema_definition: dict[str, Any],
        answers: dict[str, Any],
    ) -> dict[str, Any]:
        fields = schema_definition.get("fields") or []
        plan_options = schema_definition.get("plan_options") or []

        for field in fields:
            key = field.get("key")
            if not key:
                continue
            is_plan_field = field.get("type") == "plan_select" or key == "plan_code"
            value = answers.get(key)

            if is_plan_field:
                if field.get("options_ref") == "plan_options" or not field.get("options"):
                    option_values = self._option_values(plan_options)
                else:
                    option_values = self._option_values(field.get("options") or [])
                if value is None or value == "":
                    if "basic" in option_values or not option_values:
                        value = "basic"
                    else:
                        value = option_values[0]
                    answers[key] = value
                if option_values and not any(
                    self._values_equal(value, option) for option in option_values
                ):
                    raise InvalidPricingParamsError(f"Invalid value for {key}")
                continue

            if value is None or value == "":
                if field.get("required"):
                    raise MissingPricingParamsError(f"Missing required parameter: {key}")
                continue

            field_type = field.get("type")
            if field_type in {"integer", "number", "money"}:
                number = self._to_decimal(value, key)
                if field_type == "integer" and number != number.to_integral_value():
                    raise InvalidPricingParamsError(f"{key} must be an integer")
                if field.get("min") is not None and number < Decimal(str(field["min"])):
                    raise InvalidPricingParamsError(f"{key} must be at least {field['min']}")
                if field.get("max") is not None and number > Decimal(str(field["max"])):
                    raise InvalidPricingParamsError(f"{key} must be at most {field['max']}")
                if field.get("options"):
                    option_values = self._option_values(field["options"])
                    if not any(self._values_equal(number, option) for option in option_values):
                        raise InvalidPricingParamsError(f"Invalid value for {key}")
            elif field_type in {"select", "plan_select"}:
                option_values = self._option_values(field.get("options") or [])
                if option_values and not any(
                    self._values_equal(value, option) for option in option_values
                ):
                    raise InvalidPricingParamsError(f"Invalid value for {key}")
        return answers

    def _calculate_mock(
        self,
        mock_config: dict[str, Any],
        answers: dict[str, Any],
        plan_code: str,
    ) -> Decimal:
        base_map = mock_config.get("base_premium_by_plan") or {}
        base_value = None
        for code, value in base_map.items():
            if self._values_equal(plan_code, code):
                base_value = value
                break
        if base_value is None:
            raise InvalidPricingParamsError(f"Unsupported plan_code: {plan_code}")

        factors: list[Decimal] = [self._to_decimal(base_value, "base_premium_by_plan")]

        age_factors = mock_config.get("age_factor")
        if age_factors:
            age = answers.get("insured.age")
            if age is None:
                raise InvalidPricingParamsError("insured.age is required by mock adapter")
            age_number = self._to_decimal(age, "insured.age")
            age_factor = self._find_age_factor(age_factors, age_number)
            if age_factor is None:
                raise InvalidPricingParamsError("No age_factor matches insured.age")
            factors.append(age_factor)

        factor_fields = [
            ("insured.gender", "gender_factor"),
            ("insured.social_security", "social_security_factor"),
            ("coverage.deductible", "deductible_factor"),
            ("insured.occupation_class", "occupation_factor"),
        ]
        for answer_key, config_key in factor_fields:
            factor_map = mock_config.get(config_key)
            if not isinstance(factor_map, dict) or not factor_map:
                continue
            value = answers.get(answer_key)
            if value is None:
                continue
            matched = None
            for option, factor in factor_map.items():
                if self._values_equal(value, option):
                    matched = self._to_decimal(factor, config_key)
                    break
            if matched is None:
                raise InvalidPricingParamsError(f"No {config_key} matches {answer_key}")
            factors.append(matched)

        coverage_divisor: Decimal | None = None
        if mock_config.get("coverage_factor_enabled"):
            coverage_amount = answers.get("coverage.coverage_amount")
            if coverage_amount is None:
                raise InvalidPricingParamsError("coverage.coverage_amount is required by mock adapter")
            coverage_unit = mock_config.get("coverage_unit")
            if coverage_unit is None:
                raise InvalidPricingParamsError("coverage_unit is not configured")
            factors.append(self._to_decimal(coverage_amount, "coverage.coverage_amount"))
            coverage_divisor = self._to_decimal(coverage_unit, "coverage_unit")

        total = Decimal("1")
        for factor in factors:
            total *= factor
        if coverage_divisor:
            total /= coverage_divisor
        return total.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    @staticmethod
    def _option_values(options: list[Any]) -> list[Any]:
        return [
            option.get("value") if isinstance(option, dict) and "value" in option else option
            for option in options
        ]

    @staticmethod
    def _values_equal(left: Any, right: Any) -> bool:
        if left == right:
            return True
        try:
            return Decimal(str(left)) == Decimal(str(right))
        except (InvalidOperation, TypeError, ValueError):
            return False

    @staticmethod
    def _to_decimal(value: Any, field: str) -> Decimal:
        if isinstance(value, bool):
            raise InvalidPricingParamsError(f"{field} must be a number")
        try:
            number = Decimal(str(value))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise InvalidPricingParamsError(f"{field} must be a number") from exc
        if not number.is_finite():
            raise InvalidPricingParamsError(f"{field} must be a finite number")
        return number

    def _find_age_factor(self, entries: list[Any], age: Decimal) -> Decimal | None:
        for entry in entries:
            if not isinstance(entry, dict):
                continue
            lower = entry.get("min")
            upper = entry.get("max")
            if lower is not None and age < Decimal(str(lower)):
                continue
            if upper is not None and age > Decimal(str(upper)):
                continue
            return self._to_decimal(entry.get("factor"), "age_factor")
        return None

    @staticmethod
    def _money(value: Decimal) -> str:
        return f"{value.quantize(Decimal('0.01'), rounding=ROUND_HALF_UP):.2f}"

    @staticmethod
    def _map_external_request(field_mapping: dict[str, Any], answers: dict[str, Any]) -> dict[str, Any]:
        mapped: dict[str, Any] = {}
        for key, value in answers.items():
            target = field_mapping.get(key)
            if target:
                mapped[str(target)] = value
        return mapped

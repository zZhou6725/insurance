from app.core.exceptions import ApplicationError


class InsurancePlanNotFoundError(ApplicationError):
    """保险方案不存在或不属于当前用户"""

    status_code = 404
    code = "INSURANCE_PLAN_NOT_FOUND"
    message = "保险方案不存在或不属于当前用户"
from app.core.exceptions import ApplicationError


class PricingSchemaNotFoundError(ApplicationError):
    status_code = 404
    code = "PRICING_SCHEMA_NOT_FOUND"
    message = "Pricing schema not found"


class InvalidPricingParamsError(ApplicationError):
    status_code = 400
    code = "INVALID_PRICING_PARAMS"
    message = "Invalid pricing parameters"


class MissingPricingParamsError(ApplicationError):
    status_code = 400
    code = "MISSING_PRICING_PARAMS"
    message = "Missing required pricing parameters"


class PricingBindingNotFoundError(ApplicationError):
    status_code = 404
    code = "PRICING_BINDING_NOT_FOUND"
    message = "Pricing binding not found"


class PricingAdapterUnavailableError(ApplicationError):
    status_code = 501
    code = "PRICING_ADAPTER_UNAVAILABLE"
    message = "Pricing adapter is not available"

from app.core.exceptions import ApplicationError


class OrderNotFoundError(ApplicationError):
    status_code = 404
    code = "ORDER_NOT_FOUND"
    message = "Order not found"


class QuoteNotFoundError(ApplicationError):
    status_code = 404
    code = "QUOTE_NOT_FOUND"
    message = "Quote not found"


class InvalidOrderRequestError(ApplicationError):
    status_code = 400
    code = "INVALID_ORDER_REQUEST"
    message = "Invalid order request"


class IdempotencyConflictError(ApplicationError):
    status_code = 409
    code = "IDEMPOTENCY_CONFLICT"
    message = "Idempotency key was already used with a different request"

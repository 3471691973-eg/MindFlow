"""Domain-level exceptions translated by the DRF exception handler."""

from . import error_codes


class AppError(Exception):
    """A business error with a stable code and HTTP status."""

    def __init__(
        self,
        *,
        code: str = error_codes.INTERNAL_ERROR,
        message: str = "服务异常",
        status: int = 500,
        details: object | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.status = status
        self.details = details
        super().__init__(message)

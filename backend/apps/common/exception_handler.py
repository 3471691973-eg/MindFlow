"""Uniform error envelope for every DRF exception."""

import logging

from django.http import Http404
from rest_framework.exceptions import (
    AuthenticationFailed,
    NotAuthenticated,
    PermissionDenied,
    Throttled,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from . import error_codes
from .exceptions import AppError
from .request_context import get_request_id

logger = logging.getLogger(__name__)


def _stringify(value):
    if isinstance(value, dict):
        return {str(key): _stringify(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_stringify(item) for item in value]
    return str(value)


def _normalize_details(detail):
    if detail is None:
        return None
    if isinstance(detail, dict):
        return {str(key): _stringify(item) for key, item in detail.items()}
    return _stringify(detail)


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    details=None,
    request_id: str,
    headers: dict | None = None,
    normalize_details: bool = True,
) -> Response:
    payload = {
        "error": {
            "code": code,
            "message": message,
            "details": _normalize_details(details) if normalize_details else details,
            "request_id": request_id,
        }
    }
    return Response(payload, status=status_code, headers=headers)


def api_exception_handler(exc, context):
    request = context.get("request")
    request_id = getattr(request, "request_id", None) or get_request_id()

    if isinstance(exc, AppError):
        return _error_response(
            status_code=exc.status,
            code=exc.code,
            message=exc.message,
            details=exc.details,
            request_id=request_id,
            normalize_details=False,
        )

    response = drf_exception_handler(exc, context)
    if response is None:
        logger.exception("Unhandled API exception")
        return _error_response(
            status_code=500,
            code=error_codes.INTERNAL_ERROR,
            message="服务异常",
            request_id=request_id,
        )

    status_code = response.status_code
    headers = {}
    if "Retry-After" in response.headers:
        headers["Retry-After"] = response.headers["Retry-After"]

    details = None
    if isinstance(exc, ValidationError):
        code = error_codes.VALIDATION_ERROR
        message = "请求参数不合法"
        details = exc.detail
    elif isinstance(exc, AuthenticationFailed):
        code = error_codes.AUTH_TOKEN_INVALID
        message = "认证失败"
    elif isinstance(exc, NotAuthenticated):
        code = error_codes.AUTH_REQUIRED
        message = "请先登录"
    elif isinstance(exc, PermissionDenied) or status_code == 403:
        code = error_codes.AUTH_PERMISSION_DENIED
        message = "无权访问"
    elif isinstance(exc, Throttled) or status_code == 429:
        code = error_codes.RATE_LIMITED
        message = "请求过于频繁"
        if isinstance(exc, Throttled) and exc.wait is not None:
            details = {"retry_after": exc.wait}
    elif isinstance(exc, Http404) or status_code == 404:
        code = error_codes.RESOURCE_NOT_FOUND
        message = "资源不存在"
    elif status_code == 405:
        code = error_codes.METHOD_NOT_ALLOWED
        message = "请求方法不支持"
    elif status_code == 401:
        code = error_codes.AUTH_REQUIRED
        message = "请先登录"
    else:
        code = error_codes.VALIDATION_ERROR
        message = "请求不合法"

    return _error_response(
        status_code=status_code,
        code=code,
        message=message,
        details=details,
        request_id=request_id,
        headers=headers or None,
    )

"""AI Finance Agent FastAPI (ASGI) uygulama giriş noktası."""

import logging
import re
from collections.abc import Awaitable, Callable
from uuid import uuid4

from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.middleware.gzip import GZipMiddleware

from app.api.v1 import router as api_v1_router
from app.core.config import get_settings
from app.repositories.store import RepositoryNotConfiguredError, RepositoryUnavailableError
from app.schemas.common import ErrorBody, ErrorDetail, ErrorResponse
from app.security.auth import AuthNotConfiguredError

logger = logging.getLogger("ai_finance_backend")

REQUEST_ID_HEADER = "X-Request-ID"
_REQUEST_ID_PATTERN = re.compile(r"^[A-Za-z0-9._-]{1,128}$")

_HTTP_ERROR_CODES: dict[int, str] = {
    status.HTTP_400_BAD_REQUEST: "BAD_REQUEST",
    status.HTTP_401_UNAUTHORIZED: "UNAUTHORIZED",
    status.HTTP_403_FORBIDDEN: "FORBIDDEN",
    status.HTTP_404_NOT_FOUND: "NOT_FOUND",
    status.HTTP_405_METHOD_NOT_ALLOWED: "METHOD_NOT_ALLOWED",
    status.HTTP_409_CONFLICT: "CONFLICT",
    413: "PAYLOAD_TOO_LARGE",
    status.HTTP_422_UNPROCESSABLE_CONTENT: "VALIDATION_ERROR",
    status.HTTP_429_TOO_MANY_REQUESTS: "RATE_LIMIT_EXCEEDED",
    status.HTTP_503_SERVICE_UNAVAILABLE: "SERVICE_UNAVAILABLE",
}


def _extract_or_generate_request_id(raw_value: str | None) -> str:
    """Geçerli ise istemci `X-Request-ID` değerini korur, yoksa yeni UUIDv4 üretir."""
    if raw_value is not None:
        candidate = raw_value.strip()
        if _REQUEST_ID_PATTERN.fullmatch(candidate):
            return candidate
    return str(uuid4())


def _resolve_request_id(request: Request) -> str:
    """İstek bağlamındaki `request_id` değerini döndürür."""
    state_id = getattr(request.state, "request_id", None)
    if isinstance(state_id, str) and state_id:
        return state_id
    return _extract_or_generate_request_id(request.headers.get(REQUEST_ID_HEADER))


def _error_response(
    *,
    status_code: int,
    code: str,
    message: str,
    request_id: str,
    details: list[ErrorDetail] | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    """Standart `ErrorResponse` zarfında JSON hata yanıtı üretir."""
    payload = ErrorResponse(
        error=ErrorBody(
            code=code,
            message=message,
            request_id=request_id,
            details=details or [],
        )
    )
    response_headers = dict(headers) if headers else {}
    response_headers[REQUEST_ID_HEADER] = request_id
    return JSONResponse(
        status_code=status_code,
        content=payload.model_dump(exclude_none=True),
        headers=response_headers,
    )


def create_app() -> FastAPI:
    """FastAPI uygulama örneğini oluşturur ve yapılandırır."""
    settings = get_settings()

    application = FastAPI(
        title="AI Finance Agent API",
        version=settings.app_version,
        description="Eğitim amaçlı çoklu ajan kişisel finans backend servisi.",
    )

    application.add_middleware(GZipMiddleware, minimum_size=500)

    @application.middleware("http")
    async def request_id_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = _extract_or_generate_request_id(request.headers.get(REQUEST_ID_HEADER))
        request.state.request_id = request_id
        response = await call_next(request)
        response.headers[REQUEST_ID_HEADER] = request_id
        return response

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", REQUEST_ID_HEADER],
        expose_headers=[REQUEST_ID_HEADER, "Retry-After", "Content-Disposition"],
    )

    @application.exception_handler(StarletteHTTPException)
    async def http_exception_handler(
        request: Request,
        exc: StarletteHTTPException,
    ) -> JSONResponse:
        request_id = _resolve_request_id(request)
        code = (
            exc.error_code
            if isinstance(
                exc,
                (AuthNotConfiguredError, RepositoryNotConfiguredError, RepositoryUnavailableError),
            )
            else _HTTP_ERROR_CODES.get(exc.status_code, "HTTP_ERROR")
        )
        message = exc.detail if isinstance(exc.detail, str) else "İstek işlenemedi."
        extra_headers = dict(exc.headers) if exc.headers else None
        return _error_response(
            status_code=exc.status_code,
            code=code,
            message=message,
            request_id=request_id,
            headers=extra_headers,
        )

    @application.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        request_id = _resolve_request_id(request)
        details: list[ErrorDetail] = []
        for err in exc.errors():
            loc = err.get("loc", ())
            field = ".".join(str(part) for part in loc) if loc else None
            details.append(
                ErrorDetail(
                    field=field,
                    message=str(err.get("msg", "Geçersiz değer.")),
                    code=str(err.get("type", "validation_error")),
                )
            )
        return _error_response(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            code="VALIDATION_ERROR",
            message="İstek verisi doğrulanamadı.",
            request_id=request_id,
            details=details,
        )

    @application.exception_handler(Exception)
    async def unhandled_exception_handler(
        request: Request,
        exc: Exception,
    ) -> JSONResponse:
        request_id = _resolve_request_id(request)
        logger.error(
            "unhandled_exception request_id=%s exc_type=%s",
            request_id,
            type(exc).__name__,
        )
        return _error_response(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            code="INTERNAL_SERVER_ERROR",
            message="Beklenmeyen bir sunucu hatası oluştu. Lütfen daha sonra tekrar deneyin.",
            request_id=request_id,
        )

    application.include_router(api_v1_router, prefix="/api/v1")
    return application


app = create_app()

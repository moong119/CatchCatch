"""모든 오류를 같은 형식으로 돌려준다.

{"error": {"type": "invalid_input", "message": "사용자에게 보여 줄 문장"}}
"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException


class ApiError(Exception):
    def __init__(self, status_code: int, error_type: str, message: str) -> None:
        self.status_code = status_code
        self.error_type = error_type
        self.message = message


def error_body(error_type: str, message: str) -> dict:
    return {"error": {"type": error_type, "message": message}}


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def handle_api_error(_: Request, exc: ApiError):
        return JSONResponse(status_code=exc.status_code, content=error_body(exc.error_type, exc.message))

    # 요청 형식 오류는 계획서 계약대로 422가 아니라 400으로 통일
    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(_: Request, exc: RequestValidationError):
        message = "입력값이 올바르지 않습니다."
        errors = exc.errors()
        if errors:
            ctx = errors[0].get("ctx") or {}
            if "error" in ctx:
                message = str(ctx["error"])
        return JSONResponse(status_code=400, content=error_body("invalid_input", message))

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_error(_: Request, exc: StarletteHTTPException):
        error_type = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "http_error")
        return JSONResponse(status_code=exc.status_code, content=error_body(error_type, str(exc.detail)))

from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.services.catalog_service import RoomNotFound
from app.services.ranking_service import RankingError


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, headers: dict[str, str] | None = None) -> None:
        self.status, self.code, self.message, self.headers = status, code, message, headers


def not_implemented(issue: str) -> ApiError:
    return ApiError(501, "not_implemented", f"planned, see issue {issue}")


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse({"code": exc.code, "message": exc.message}, status_code=exc.status, headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def _invalid(_: Request, exc: RequestValidationError) -> JSONResponse:
        # The contract documents 400 with {code, message}, not FastAPI's default 422 body.
        first = exc.errors()[0] if exc.errors() else {}
        where = ".".join(str(p) for p in first.get("loc", ())[1:])
        return JSONResponse(
            {"code": "invalid_parameter", "message": f"{where}: {first.get('msg', 'invalid')}"}, status_code=400
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http(_: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = {404: "not_found", 405: "method_not_allowed"}.get(exc.status_code, "error")
        return JSONResponse({"code": code, "message": str(exc.detail)}, status_code=exc.status_code)

    @app.exception_handler(RoomNotFound)
    async def _room(_: Request, exc: RoomNotFound) -> JSONResponse:
        return JSONResponse({"code": "room_not_found", "message": f"unknown room {exc}"}, status_code=404)

    @app.exception_handler(RankingError)
    async def _ranking(_: Request, exc: RankingError) -> JSONResponse:
        return JSONResponse({"code": "invalid_parameter", "message": str(exc)}, status_code=400)

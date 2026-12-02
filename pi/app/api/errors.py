from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.services.catalog_service import RoomNotFound


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        self.status, self.code, self.message = status, code, message


def not_implemented(issue: str) -> ApiError:
    return ApiError(501, "not_implemented", f"planned, see issue {issue}")


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    async def _api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse({"code": exc.code, "message": exc.message}, status_code=exc.status)

    @app.exception_handler(RoomNotFound)
    async def _room(_: Request, exc: RoomNotFound) -> JSONResponse:
        return JSONResponse({"code": "room_not_found", "message": f"unknown room {exc}"}, status_code=404)

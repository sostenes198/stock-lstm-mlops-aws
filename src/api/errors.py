from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from shared.errors import (
    AppError,
    DomainError,
    EndpointUnavailableError,
    InsufficientHistoryError,
    PredictionError,
    TickerNotFoundError,
    ValidationError,
)


def register_handlers(app: FastAPI) -> None:
    @app.exception_handler(TickerNotFoundError)
    async def handle_ticker_not_found(request: Request, exc: TickerNotFoundError) -> JSONResponse:
        return JSONResponse(status_code=404, content={"detail": str(exc)})

    @app.exception_handler(InsufficientHistoryError)
    async def handle_insufficient_history(request: Request, exc: InsufficientHistoryError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(ValidationError)
    async def handle_validation_error(request: Request, exc: ValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(EndpointUnavailableError)
    async def handle_endpoint_unavailable(request: Request, exc: EndpointUnavailableError) -> JSONResponse:
        return JSONResponse(status_code=503, content={"detail": str(exc)})

    @app.exception_handler(PredictionError)
    async def handle_prediction_error(request: Request, exc: PredictionError) -> JSONResponse:
        return JSONResponse(status_code=500, content={"detail": str(exc)})

    @app.exception_handler(DomainError)
    async def handle_domain_error(request: Request, exc: DomainError) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": str(exc)})

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(status_code=500, content={"detail": str(exc)})

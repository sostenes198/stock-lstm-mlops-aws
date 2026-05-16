from __future__ import annotations

import datetime

from fastapi import APIRouter

from AppBuilder import AppBuilder
from api.schemas import HealthResponse, PredictRequest, PredictResponse
from domain.stock_prediction import DateRange, Ticker


def create_router(builder: AppBuilder) -> APIRouter:
    router = APIRouter()

    @router.get("/health", response_model=HealthResponse)
    async def health() -> HealthResponse:
        return HealthResponse(status="ok")

    @router.get("/health/model", response_model=HealthResponse)
    async def health_model() -> HealthResponse:
        status = builder.service.get_model_health()
        return HealthResponse(status=status)

    @router.post("/predict", response_model=PredictResponse)
    async def predict(request: PredictRequest) -> PredictResponse:
        ticker = Ticker(request.ticker)
        date_range = DateRange(start=request.start_date, end=request.end_date)
        prediction = builder.service.predict_from_date_range(ticker, date_range)
        return PredictResponse(
            ticker=str(prediction.ticker),
            predicted_close=prediction.predicted_close,
            prediction_date=prediction.prediction_date,
            model_version=prediction.model_version,
        )

    return router

from __future__ import annotations

import datetime

from pydantic import BaseModel, ValidationInfo, field_validator


class PredictRequest(BaseModel):
    ticker: str
    start_date: datetime.date
    end_date: datetime.date

    @field_validator("ticker")
    @classmethod
    def ticker_not_empty(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("ticker must not be empty")
        return v.strip().upper()

    @field_validator("end_date")
    @classmethod
    def end_after_start(cls, v: datetime.date, info: ValidationInfo) -> datetime.date:
        if info.data.get("start_date") and v <= info.data["start_date"]:
            raise ValueError("end_date must be after start_date")
        return v


class PredictResponse(BaseModel):
    ticker: str
    predicted_close: float
    prediction_date: datetime.date
    model_version: str


class HealthResponse(BaseModel):
    status: str

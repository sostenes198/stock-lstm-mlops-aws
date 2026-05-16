from __future__ import annotations

import datetime

import pytest
from pydantic import ValidationError as PydanticValidationError

from api.schemas import HealthResponse, PredictRequest, PredictResponse


class TestPredictRequest:
    def test_valid_request(self) -> None:
        req = PredictRequest(ticker="PETR4.SA", start_date=datetime.date(2023, 1, 1), end_date=datetime.date(2024, 1, 1))
        assert req.ticker == "PETR4.SA"

    def test_ticker_uppercased_and_stripped(self) -> None:
        req = PredictRequest(ticker=" aapl ", start_date=datetime.date(2023, 1, 1), end_date=datetime.date(2024, 1, 1))
        assert req.ticker == "AAPL"

    def test_empty_ticker_raises(self) -> None:
        with pytest.raises(PydanticValidationError):
            PredictRequest(ticker="   ", start_date=datetime.date(2023, 1, 1), end_date=datetime.date(2024, 1, 1))

    def test_end_date_before_start_raises(self) -> None:
        with pytest.raises(PydanticValidationError):
            PredictRequest(ticker="AAPL", start_date=datetime.date(2024, 6, 1), end_date=datetime.date(2024, 1, 1))

    def test_end_date_equal_start_raises(self) -> None:
        with pytest.raises(PydanticValidationError):
            PredictRequest(ticker="AAPL", start_date=datetime.date(2024, 1, 1), end_date=datetime.date(2024, 1, 1))


class TestPredictResponse:
    def test_valid_response(self) -> None:
        resp = PredictResponse(
            ticker="AAPL",
            predicted_close=150.5,
            prediction_date=datetime.date(2024, 1, 15),
            model_version="1",
        )
        assert resp.predicted_close == pytest.approx(150.5)
        assert resp.model_version == "1"


class TestHealthResponse:
    def test_ok_status(self) -> None:
        resp = HealthResponse(status="ok")
        assert resp.status == "ok"

    def test_arbitrary_status(self) -> None:
        resp = HealthResponse(status="InService")
        assert resp.status == "InService"

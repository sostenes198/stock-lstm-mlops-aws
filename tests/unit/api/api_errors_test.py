from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.errors import register_handlers
from shared.errors import (
    AppError,
    DomainError,
    EndpointUnavailableError,
    InsufficientHistoryError,
    PredictionError,
    TickerNotFoundError,
    ValidationError,
)


def _make_app(*raises: Exception) -> FastAPI:
    app = FastAPI()
    register_handlers(app)

    @app.get("/boom")
    async def boom() -> None:
        raise raises[0]

    return app


class TestErrorHandlers:
    def test_ticker_not_found_returns_404(self) -> None:
        client = TestClient(_make_app(TickerNotFoundError("FAKE")), raise_server_exceptions=False)
        resp = client.get("/boom")
        assert resp.status_code == 404
        assert "FAKE" in resp.json()["detail"]

    def test_insufficient_history_returns_422(self) -> None:
        client = TestClient(_make_app(InsufficientHistoryError("not enough")), raise_server_exceptions=False)
        assert client.get("/boom").status_code == 422

    def test_validation_error_returns_422(self) -> None:
        client = TestClient(_make_app(ValidationError("bad input")), raise_server_exceptions=False)
        assert client.get("/boom").status_code == 422

    def test_endpoint_unavailable_returns_503(self) -> None:
        client = TestClient(_make_app(EndpointUnavailableError("down")), raise_server_exceptions=False)
        assert client.get("/boom").status_code == 503

    def test_prediction_error_returns_500(self) -> None:
        client = TestClient(_make_app(PredictionError("fail")), raise_server_exceptions=False)
        assert client.get("/boom").status_code == 500

    def test_domain_error_returns_400(self) -> None:
        client = TestClient(_make_app(DomainError("bad")), raise_server_exceptions=False)
        assert client.get("/boom").status_code == 400

    def test_app_error_returns_500(self) -> None:
        client = TestClient(_make_app(AppError("internal")), raise_server_exceptions=False)
        assert client.get("/boom").status_code == 500

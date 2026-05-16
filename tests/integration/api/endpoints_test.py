from __future__ import annotations

import pytest
from httpx import AsyncClient


class TestHealthEndpointIntegration:
    async def test_get_health_returns_200(self, api_client: AsyncClient) -> None:
        resp = await api_client.get("/api/v1/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


class TestHealthModelEndpointIntegration:
    async def test_get_health_model_returns_inservice(self, api_client: AsyncClient) -> None:
        resp = await api_client.get("/api/v1/health/model")
        assert resp.status_code == 200
        assert resp.json()["status"] == "InService"


class TestPredictEndpointIntegration:
    async def test_post_predict_returns_prediction(self, api_client: AsyncClient) -> None:
        resp = await api_client.post(
            "/api/v1/predict",
            json={"ticker": "PETR4", "start_date": "2023-01-01", "end_date": "2024-01-01"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ticker"] == "PETR4"
        assert isinstance(body["predicted_close"], float)
        assert "prediction_date" in body
        assert "model_version" in body

    async def test_post_predict_invalid_body_returns_422(self, api_client: AsyncClient) -> None:
        resp = await api_client.post("/api/v1/predict", json={"ticker": "AAPL"})
        assert resp.status_code == 422

    async def test_post_predict_empty_ticker_returns_422(self, api_client: AsyncClient) -> None:
        resp = await api_client.post(
            "/api/v1/predict",
            json={"ticker": "  ", "start_date": "2023-01-01", "end_date": "2024-01-01"},
        )
        assert resp.status_code == 422

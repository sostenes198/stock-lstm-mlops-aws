from __future__ import annotations


from fastapi import FastAPI
from fastapi.testclient import TestClient

from api.errors import register_handlers
from api.routes import create_router
from AppBuilder import AppBuilder
from assets.mocks.ModelClientMock import ModelClientMock
from assets.mocks.YFinanceClientMock import YFinanceClientMock
from domain.stock_prediction import DateRange, StockPriceSeries, Ticker
from shared.errors import ModelUnavailableError, TickerNotFoundError


def _make_client(
    predicted_value: float = 152.0,
    model_status: str = "Loaded",
    series: StockPriceSeries | None = None,
) -> TestClient:
    builder = AppBuilder().override_instances(
        yfinance_client=YFinanceClientMock(series=series),
        model_client=ModelClientMock(predicted_value=predicted_value, status=model_status),
    )
    app = FastAPI()
    register_handlers(app)
    app.include_router(create_router(builder), prefix="/api/v1")
    return TestClient(app, raise_server_exceptions=False)


class TestHealthEndpoint:
    def test_returns_200_ok(self) -> None:
        resp = _make_client().get("/api/v1/health")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


class TestHealthModelEndpoint:
    def test_returns_model_status(self) -> None:
        resp = _make_client(model_status="Loaded").get("/api/v1/health/model")
        assert resp.status_code == 200
        assert resp.json()["status"] == "Loaded"

    def test_503_when_model_unavailable(self) -> None:
        class _Broken(ModelClientMock):
            def endpoint_status(self) -> str:
                raise ModelUnavailableError("model not found")

        builder = AppBuilder().override_instances(
            yfinance_client=YFinanceClientMock(),
            model_client=_Broken(),
        )
        app = FastAPI()
        register_handlers(app)
        app.include_router(create_router(builder), prefix="/api/v1")
        client = TestClient(app, raise_server_exceptions=False)
        assert client.get("/api/v1/health/model").status_code == 503


class TestPredictEndpoint:
    def test_returns_prediction(self) -> None:
        resp = _make_client(predicted_value=38.5).post(
            "/api/v1/predict",
            json={"ticker": "PETR4", "start_date": "2023-01-01", "end_date": "2024-01-01"},
        )
        assert resp.status_code == 200
        body = resp.json()
        assert body["ticker"] == "PETR4"
        assert "predicted_close" in body
        assert "prediction_date" in body
        assert "model_version" in body

    def test_404_when_ticker_not_found(self) -> None:
        class _NotFound(YFinanceClientMock):
            def get_history(self, ticker: Ticker, date_range: DateRange) -> StockPriceSeries:
                raise TickerNotFoundError(str(ticker))

        builder = AppBuilder().override_instances(
            yfinance_client=_NotFound(),
            model_client=ModelClientMock(),
        )
        app = FastAPI()
        register_handlers(app)
        app.include_router(create_router(builder), prefix="/api/v1")
        client = TestClient(app, raise_server_exceptions=False)

        resp = client.post(
            "/api/v1/predict",
            json={"ticker": "FAKE", "start_date": "2023-01-01", "end_date": "2024-01-01"},
        )
        assert resp.status_code == 404

    def test_invalid_ticker_symbol_returns_422(self) -> None:
        resp = _make_client().post(
            "/api/v1/predict",
            json={"ticker": "   ", "start_date": "2023-01-01", "end_date": "2024-01-01"},
        )
        assert resp.status_code == 422

    def test_date_range_validation(self) -> None:
        resp = _make_client().post(
            "/api/v1/predict",
            json={"ticker": "AAPL", "start_date": "2024-06-01", "end_date": "2024-01-01"},
        )
        assert resp.status_code == 422

from __future__ import annotations

import datetime

import pytest

from assets.fakers.StockPriceSeriesFaker import StockPriceSeriesFaker
from assets.mocks.SageMakerEndpointClientMock import SageMakerEndpointClientMock
from assets.mocks.YFinanceClientMock import YFinanceClientMock
from domain.stock_prediction import DateRange, PricePrediction, Ticker
from services.StockPredictionService import StockPredictionService


def _make_service(
    predicted: float = 152.0,
    status: str = "InService",
) -> StockPredictionService:
    return StockPredictionService(
        yfinance_client=YFinanceClientMock(),
        sagemaker_client=SageMakerEndpointClientMock(predicted_value=predicted, status=status),
        lookback=3,
    )


class TestPredictFromHistory:
    def test_returns_price_prediction(self) -> None:
        # arrange
        service = _make_service(predicted=155.5)
        ticker = Ticker("AAPL")
        history = [150.0, 151.0, 152.0]
        # act
        result = service.predict_from_history(ticker, history)
        # assert
        assert isinstance(result, PricePrediction)
        assert result.ticker == ticker
        assert result.predicted_close == pytest.approx(155.5)

    def test_prediction_date_is_tomorrow(self) -> None:
        service = _make_service()
        result = service.predict_from_history(Ticker("AAPL"), [150.0, 151.0, 152.0])
        assert result.prediction_date == datetime.date.today() + datetime.timedelta(days=1)

    def test_passes_lookback_to_sagemaker(self) -> None:
        sm_mock = SageMakerEndpointClientMock()
        service = StockPredictionService(
            yfinance_client=YFinanceClientMock(),
            sagemaker_client=sm_mock,
            lookback=3,
        )
        service.predict_from_history(Ticker("AAPL"), [100.0, 101.0, 102.0])
        assert sm_mock.predict_calls[0][1] == 3

    def test_model_version_is_current(self) -> None:
        result = _make_service().predict_from_history(Ticker("AAPL"), [1.0, 2.0, 3.0])
        assert result.model_version == "current"


class TestPredictFromDateRange:
    def test_fetches_history_then_predicts(self) -> None:
        # arrange
        yf_mock = YFinanceClientMock(series=StockPriceSeriesFaker.make(n_prices=10))
        sm_mock = SageMakerEndpointClientMock(predicted_value=160.0)
        service = StockPredictionService(
            yfinance_client=yf_mock, sagemaker_client=sm_mock, lookback=3
        )
        ticker = Ticker("AAPL")
        date_range = DateRange(
            start=datetime.date(2024, 1, 1), end=datetime.date(2024, 1, 31)
        )
        # act
        result = service.predict_from_date_range(ticker, date_range)
        # assert
        assert result.predicted_close == pytest.approx(160.0)
        assert len(yf_mock.calls) == 1
        assert len(sm_mock.predict_calls) == 1

    def test_prediction_date_is_day_after_range_end(self) -> None:
        date_range = DateRange(
            start=datetime.date(2024, 1, 1), end=datetime.date(2024, 1, 31)
        )
        service = StockPredictionService(
            yfinance_client=YFinanceClientMock(),
            sagemaker_client=SageMakerEndpointClientMock(),
            lookback=3,
        )
        result = service.predict_from_date_range(Ticker("AAPL"), date_range)
        assert result.prediction_date == datetime.date(2024, 2, 1)


class TestGetModelHealth:
    def test_returns_endpoint_status(self) -> None:
        service = _make_service(status="InService")
        assert service.get_model_health() == "InService"

    def test_returns_updating_status(self) -> None:
        service = _make_service(status="Updating")
        assert service.get_model_health() == "Updating"

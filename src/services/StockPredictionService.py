from __future__ import annotations

import datetime

from domain.stock_prediction import (
    ClosePrice,
    DateRange,
    PricePrediction,
    StockPriceSeries,
    Ticker,
)
from integrations.SageMakerEndpointClient import SageMakerEndpointClient
from integrations.YFinanceClient import YFinanceClient


class StockPredictionService:
    def __init__(
        self,
        yfinance_client: YFinanceClient,
        sagemaker_client: SageMakerEndpointClient,
        lookback: int = 60,
    ) -> None:
        self._yfinance = yfinance_client
        self._sagemaker = sagemaker_client
        self._lookback = lookback

    def predict_from_history(self, ticker: Ticker, history: list[float]) -> PricePrediction:
        prices = [ClosePrice(v) for v in history]
        series = StockPriceSeries(ticker=ticker, prices=prices)
        predicted = self._sagemaker.predict(series, lookback=self._lookback)
        return PricePrediction(
            ticker=ticker,
            prediction_date=datetime.date.today() + datetime.timedelta(days=1),
            predicted_close=predicted,
            model_version="current",
        )

    def predict_from_date_range(self, ticker: Ticker, date_range: DateRange) -> PricePrediction:
        series = self._yfinance.get_history(ticker, date_range)
        predicted = self._sagemaker.predict(series, lookback=self._lookback)
        return PricePrediction(
            ticker=ticker,
            prediction_date=date_range.end + datetime.timedelta(days=1),
            predicted_close=predicted,
            model_version="current",
        )

    def get_model_health(self) -> str:
        return self._sagemaker.endpoint_status()

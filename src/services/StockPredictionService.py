from __future__ import annotations

import datetime

from domain.stock_prediction import (
    ClosePrice,
    DateRange,
    PricePrediction,
    StockPriceSeries,
    Ticker,
)
from integrations.YFinanceClient import YFinanceClient
from settings import Settings
from shared.protocols import ModelClientProtocol


class StockPredictionService:
    def __init__(
        self,
        yfinance_client: YFinanceClient,
        model_client: ModelClientProtocol,
        settings: Settings,
        lookback: int = 60,
    ) -> None:
        self._yfinance = yfinance_client
        self._model_client = model_client
        self._settings = settings
        self._lookback = lookback

    def predict_from_history(self, ticker: Ticker, history: list[float]) -> PricePrediction:
        prices = [ClosePrice(v) for v in history]
        series = StockPriceSeries(ticker=ticker, prices=prices)
        predicted = self._model_client.predict(series, lookback=self._lookback)
        return PricePrediction(
            ticker=ticker,
            prediction_date=datetime.date.today() + datetime.timedelta(days=1),
            predicted_close=predicted,
            model_version=self._settings.model_version,
        )

    def predict_from_date_range(self, ticker: Ticker, date_range: DateRange) -> PricePrediction:
        series = self._yfinance.get_history(ticker, date_range)
        predicted = self._model_client.predict(series, lookback=self._lookback)
        return PricePrediction(
            ticker=ticker,
            prediction_date=date_range.end + datetime.timedelta(days=1),
            predicted_close=predicted,
            model_version=self._settings.model_version,
        )

    def get_model_health(self) -> str:
        return self._model_client.endpoint_status()

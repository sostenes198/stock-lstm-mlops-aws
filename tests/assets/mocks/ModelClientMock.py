from __future__ import annotations

from domain.stock_prediction import StockPriceSeries


class ModelClientMock:
    def __init__(self, predicted_value: float = 152.0, status: str = "Loaded") -> None:
        self._predicted_value = predicted_value
        self._status = status
        self.predict_calls: list[tuple[StockPriceSeries, int]] = []

    def predict(self, series: StockPriceSeries, lookback: int = 60) -> float:
        self.predict_calls.append((series, lookback))
        return self._predicted_value

    def endpoint_status(self) -> str:
        return self._status

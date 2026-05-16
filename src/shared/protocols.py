from __future__ import annotations

from typing import Protocol

from domain.stock_prediction import StockPriceSeries


class ModelClientProtocol(Protocol):
    def predict(self, series: StockPriceSeries, lookback: int = ...) -> float: ...  # pragma: no cover
    def endpoint_status(self) -> str: ...  # pragma: no cover

from __future__ import annotations

from domain.stock_prediction import DateRange, StockPriceSeries, Ticker
from assets.fakers.StockPriceSeriesFaker import StockPriceSeriesFaker
from integrations.YFinanceClient import YFinanceClient


class YFinanceClientMock(YFinanceClient):
    def __init__(self, series: StockPriceSeries | None = None) -> None:
        self._series = series or StockPriceSeriesFaker.make()
        self.calls: list[tuple[Ticker, DateRange]] = []

    def get_history(self, ticker: Ticker, date_range: DateRange) -> StockPriceSeries:
        self.calls.append((ticker, date_range))
        return self._series

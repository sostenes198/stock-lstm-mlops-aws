from __future__ import annotations

import yfinance as yf

from domain.stock_prediction import ClosePrice, DateRange, StockPriceSeries, Ticker
from shared.errors import TickerNotFoundError


class YFinanceClient:
    def get_history(self, ticker: Ticker, date_range: DateRange) -> StockPriceSeries:
        df = yf.download(
            ticker.symbol,
            start=date_range.start.isoformat(),
            end=date_range.end.isoformat(),
            progress=False,
            auto_adjust=True,
        )
        if df.empty:
            raise TickerNotFoundError(f"No price data found for ticker {ticker.symbol!r}")

        prices = [ClosePrice(float(v)) for v in df["Close"].squeeze().dropna()]
        if not prices:
            raise TickerNotFoundError(f"All Close prices are NaN for ticker {ticker.symbol!r}")

        return StockPriceSeries(ticker=ticker, prices=prices, date_range=date_range)

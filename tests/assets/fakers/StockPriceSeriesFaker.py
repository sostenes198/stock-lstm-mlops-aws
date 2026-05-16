from __future__ import annotations

import datetime
import random

from domain.stock_prediction import ClosePrice, DateRange, StockPriceSeries, Ticker


class StockPriceSeriesFaker:
    @staticmethod
    def make(
        ticker_symbol: str = "AAPL",
        n_prices: int = 60,
        start_price: float = 150.0,
        seed: int | None = 42,
    ) -> StockPriceSeries:
        rng = random.Random(seed)
        prices: list[ClosePrice] = []
        price = start_price
        for _ in range(n_prices):
            price = max(0.01, price * (1 + rng.gauss(0, 0.02)))
            prices.append(ClosePrice(round(price, 4)))

        end = datetime.date(2024, 6, 30)
        start = end - datetime.timedelta(days=n_prices + 30)

        return StockPriceSeries(
            ticker=Ticker(ticker_symbol),
            prices=prices,
            date_range=DateRange(start=start, end=end),
        )

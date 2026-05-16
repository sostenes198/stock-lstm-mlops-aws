from __future__ import annotations

import datetime
import re
from dataclasses import dataclass
from typing import ClassVar

from shared.errors import InsufficientHistoryError, ValidationError

_TICKER_PATTERN: re.Pattern[str] = re.compile(r"^[A-Z][A-Z0-9]{0,5}(\.[A-Z]{1,3})?$")


@dataclass(frozen=True)
class Ticker:
    symbol: str

    def __post_init__(self) -> None:
        if not _TICKER_PATTERN.match(self.symbol):
            raise ValidationError(f"Invalid ticker symbol: {self.symbol!r}")

    def __str__(self) -> str:
        return self.symbol


@dataclass(frozen=True)
class ClosePrice:
    value: float

    def __post_init__(self) -> None:
        if self.value < 0:
            raise ValidationError(f"ClosePrice cannot be negative: {self.value}")


@dataclass(frozen=True)
class DateRange:
    start: datetime.date
    end: datetime.date

    def __post_init__(self) -> None:
        if self.start >= self.end:
            raise ValidationError(
                f"DateRange start ({self.start}) must be before end ({self.end})"
            )


@dataclass
class StockPriceSeries:
    ticker: Ticker
    prices: list[ClosePrice]
    date_range: DateRange | None = None

    MIN_LENGTH: ClassVar[int] = 2

    def __post_init__(self) -> None:
        if len(self.prices) < self.MIN_LENGTH:
            raise InsufficientHistoryError(
                f"StockPriceSeries requires at least {self.MIN_LENGTH} prices, "
                f"got {len(self.prices)}"
            )

    def closes(self) -> list[float]:
        return [p.value for p in self.prices]

    def last_window(self, lookback: int) -> list[float]:
        closes = self.closes()
        if len(closes) < lookback:
            raise InsufficientHistoryError(
                f"Need {lookback} prices for inference window, have {len(closes)}"
            )
        return closes[-lookback:]

    def sliding_windows(self, lookback: int) -> list[list[float]]:
        closes = self.closes()
        if len(closes) < lookback:
            raise InsufficientHistoryError(
                f"Need at least {lookback} prices for sliding windows, have {len(closes)}"
            )
        return [closes[i : i + lookback] for i in range(len(closes) - lookback + 1)]


@dataclass(frozen=True)
class PricePrediction:
    ticker: Ticker
    prediction_date: datetime.date
    predicted_close: float
    model_version: str

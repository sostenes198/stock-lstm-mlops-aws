from __future__ import annotations

import datetime

import pytest

from domain.stock_prediction import (
    ClosePrice,
    DateRange,
    PricePrediction,
    StockPriceSeries,
    Ticker,
)
from shared.errors import InsufficientHistoryError, ValidationError


class TestTicker:
    def test_valid_symbol_is_accepted(self) -> None:
        assert Ticker("AAPL").symbol == "AAPL"

    def test_valid_symbol_with_suffix(self) -> None:
        assert Ticker("BRK.B").symbol == "BRK.B"

    def test_str_returns_symbol(self) -> None:
        assert str(Ticker("TSLA")) == "TSLA"

    def test_lowercase_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            Ticker("aapl")

    def test_empty_string_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            Ticker("")

    def test_too_long_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            Ticker("TOOLONGSYMBOL")

    def test_equal_tickers_are_equal(self) -> None:
        assert Ticker("AAPL") == Ticker("AAPL")

    def test_different_tickers_not_equal(self) -> None:
        assert Ticker("AAPL") != Ticker("GOOG")


class TestClosePrice:
    def test_positive_value_is_accepted(self) -> None:
        assert ClosePrice(150.5).value == 150.5

    def test_zero_is_accepted(self) -> None:
        assert ClosePrice(0.0).value == 0.0

    def test_negative_value_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            ClosePrice(-1.0)

    def test_equal_prices_are_equal(self) -> None:
        assert ClosePrice(100.0) == ClosePrice(100.0)


class TestDateRange:
    def test_valid_range_is_accepted(self) -> None:
        # arrange
        start = datetime.date(2024, 1, 1)
        end = datetime.date(2024, 12, 31)
        # act
        dr = DateRange(start=start, end=end)
        # assert
        assert dr.start == start
        assert dr.end == end

    def test_start_equal_to_end_raises_validation_error(self) -> None:
        d = datetime.date(2024, 1, 1)
        with pytest.raises(ValidationError):
            DateRange(start=d, end=d)

    def test_start_after_end_raises_validation_error(self) -> None:
        with pytest.raises(ValidationError):
            DateRange(start=datetime.date(2024, 12, 31), end=datetime.date(2024, 1, 1))


class TestStockPriceSeries:
    def _make_prices(self, n: int = 5) -> list[ClosePrice]:
        return [ClosePrice(100.0 + i) for i in range(n)]

    def test_creates_with_minimum_prices(self) -> None:
        # arrange / act
        series = StockPriceSeries(ticker=Ticker("AAPL"), prices=self._make_prices(2))
        # assert
        assert len(series.prices) == 2

    def test_below_min_length_raises_insufficient_history(self) -> None:
        with pytest.raises(InsufficientHistoryError):
            StockPriceSeries(ticker=Ticker("AAPL"), prices=[ClosePrice(100.0)])

    def test_closes_returns_float_list(self) -> None:
        series = StockPriceSeries(ticker=Ticker("AAPL"), prices=self._make_prices(3))
        assert series.closes() == [100.0, 101.0, 102.0]

    def test_last_window_returns_last_n_prices(self) -> None:
        series = StockPriceSeries(ticker=Ticker("AAPL"), prices=self._make_prices(5))
        assert series.last_window(3) == [102.0, 103.0, 104.0]

    def test_last_window_raises_when_too_short(self) -> None:
        series = StockPriceSeries(ticker=Ticker("AAPL"), prices=self._make_prices(3))
        with pytest.raises(InsufficientHistoryError):
            series.last_window(10)

    def test_sliding_windows_count(self) -> None:
        series = StockPriceSeries(ticker=Ticker("AAPL"), prices=self._make_prices(5))
        windows = series.sliding_windows(3)
        assert len(windows) == 3  # 5 - 3 + 1

    def test_sliding_windows_content(self) -> None:
        series = StockPriceSeries(ticker=Ticker("AAPL"), prices=self._make_prices(4))
        windows = series.sliding_windows(2)
        assert windows == [[100.0, 101.0], [101.0, 102.0], [102.0, 103.0]]

    def test_sliding_windows_raises_when_too_short(self) -> None:
        series = StockPriceSeries(ticker=Ticker("AAPL"), prices=self._make_prices(2))
        with pytest.raises(InsufficientHistoryError):
            series.sliding_windows(5)

    def test_date_range_is_optional(self) -> None:
        series = StockPriceSeries(ticker=Ticker("AAPL"), prices=self._make_prices(2))
        assert series.date_range is None

    def test_min_length_class_var(self) -> None:
        assert StockPriceSeries.MIN_LENGTH == 2


class TestPricePrediction:
    def test_creates_correctly(self) -> None:
        # arrange / act
        pred = PricePrediction(
            ticker=Ticker("AAPL"),
            prediction_date=datetime.date(2024, 7, 1),
            predicted_close=155.0,
            model_version="v1",
        )
        # assert
        assert pred.ticker == Ticker("AAPL")
        assert pred.predicted_close == 155.0
        assert pred.model_version == "v1"

    def test_is_immutable(self) -> None:
        pred = PricePrediction(
            ticker=Ticker("AAPL"),
            prediction_date=datetime.date(2024, 7, 1),
            predicted_close=155.0,
            model_version="v1",
        )
        with pytest.raises(Exception):
            pred.predicted_close = 200.0  # type: ignore[misc]

from __future__ import annotations

import datetime
from unittest.mock import MagicMock

import pytest
from pytest_mock import MockerFixture

from domain.stock_prediction import DateRange, StockPriceSeries, Ticker
from integrations.YFinanceClient import YFinanceClient
from shared.errors import TickerNotFoundError


def _date_range() -> DateRange:
    return DateRange(start=datetime.date(2024, 1, 1), end=datetime.date(2024, 6, 30))


class TestGetHistory:
    def test_returns_stock_price_series(self, mocker: MockerFixture) -> None:
        # arrange
        mock_df = MagicMock()
        mock_df.empty = False
        mock_df.__getitem__.return_value.squeeze.return_value.dropna.return_value = [150.0, 151.5, 152.3]
        mocker.patch("integrations.YFinanceClient.yf.download", return_value=mock_df)
        client = YFinanceClient()
        ticker = Ticker("AAPL")
        dr = _date_range()
        # act
        result = client.get_history(ticker, dr)
        # assert
        assert isinstance(result, StockPriceSeries)
        assert result.ticker == ticker
        assert result.date_range == dr
        assert result.closes() == [150.0, 151.5, 152.3]

    def test_passes_correct_params_to_yfinance(self, mocker: MockerFixture) -> None:
        # arrange
        mock_df = MagicMock()
        mock_df.empty = False
        mock_df.__getitem__.return_value.squeeze.return_value.dropna.return_value = [100.0, 101.0]
        mock_download = mocker.patch(
            "integrations.YFinanceClient.yf.download", return_value=mock_df
        )
        dr = _date_range()
        # act
        YFinanceClient().get_history(Ticker("TSLA"), dr)
        # assert
        mock_download.assert_called_once_with(
            "TSLA",
            start="2024-01-01",
            end="2024-06-30",
            progress=False,
            auto_adjust=True,
        )

    def test_raises_ticker_not_found_when_df_empty(self, mocker: MockerFixture) -> None:
        # arrange
        mock_df = MagicMock()
        mock_df.empty = True
        mocker.patch("integrations.YFinanceClient.yf.download", return_value=mock_df)
        # act / assert — "FAKE" é um símbolo válido mas sem dados (simulado pelo mock)
        with pytest.raises(TickerNotFoundError):
            YFinanceClient().get_history(Ticker("FAKE"), _date_range())

    def test_raises_ticker_not_found_when_all_nan(self, mocker: MockerFixture) -> None:
        # arrange
        mock_df = MagicMock()
        mock_df.empty = False
        mock_df.__getitem__.return_value.squeeze.return_value.dropna.return_value = []
        mocker.patch("integrations.YFinanceClient.yf.download", return_value=mock_df)
        # act / assert
        with pytest.raises(TickerNotFoundError):
            YFinanceClient().get_history(Ticker("AAPL"), _date_range())

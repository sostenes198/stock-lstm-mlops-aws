from __future__ import annotations

import os
import tempfile
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from ml.preprocess import make_windows, run_preprocess, temporal_split


class TestMakeWindows:
    def test_returns_correct_window_count(self) -> None:
        series = list(range(10))
        X, y = make_windows(series, lookback=3, horizon=1)
        # n - lookback - horizon + 1 = 10 - 3 - 1 + 1 = 7
        assert len(X) == 7
        assert len(y) == 7

    def test_window_content_is_correct(self) -> None:
        series = [1.0, 2.0, 3.0, 4.0, 5.0]
        X, y = make_windows(series, lookback=3, horizon=1)
        assert X[0] == [1.0, 2.0, 3.0]
        assert y[0] == 4.0
        assert X[1] == [2.0, 3.0, 4.0]
        assert y[1] == 5.0

    def test_horizon_greater_than_one(self) -> None:
        series = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]
        X, y = make_windows(series, lookback=2, horizon=2)
        assert len(X) == 3
        assert y[0] == 4.0

    def test_returns_empty_when_series_too_short(self) -> None:
        series = [1.0, 2.0]
        X, y = make_windows(series, lookback=3, horizon=1)
        assert X == []
        assert y == []


class TestTemporalSplit:
    def _make_data(self, n: int = 100) -> tuple[list[list[float]], list[float]]:
        X = [[float(i)] for i in range(n)]
        y = [float(i) for i in range(n)]
        return X, y

    def test_splits_sum_to_total(self) -> None:
        X, y = self._make_data(100)
        X_tr, y_tr, X_v, y_v, X_te, y_te = temporal_split(X, y)
        assert len(X_tr) + len(X_v) + len(X_te) == 100

    def test_default_ratios_are_respected(self) -> None:
        X, y = self._make_data(100)
        X_tr, _, X_v, _, X_te, _ = temporal_split(X, y, val_ratio=0.1, test_ratio=0.1)
        assert len(X_te) == 10
        assert len(X_v) == 10
        assert len(X_tr) == 80

    def test_temporal_order_is_preserved(self) -> None:
        X, y = self._make_data(10)
        X_tr, y_tr, X_v, y_v, X_te, y_te = temporal_split(X, y)
        assert y_tr[-1] < y_v[0]
        assert y_v[-1] < y_te[0]

    def test_minimum_one_sample_in_each_split(self) -> None:
        X = [[float(i)] for i in range(5)]
        y = [float(i) for i in range(5)]
        X_tr, _, X_v, _, X_te, _ = temporal_split(X, y, val_ratio=0.01, test_ratio=0.01)
        assert len(X_v) >= 1
        assert len(X_te) >= 1


class TestRunPreprocess:
    def test_saves_npy_and_scaler(self) -> None:
        mock_df = MagicMock()
        mock_df.empty = False
        closes = list(range(100, 200))
        mock_df.__getitem__.return_value.dropna.return_value.tolist.return_value = [float(c) for c in closes]

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("yfinance.download", return_value=mock_df):
                run_preprocess(
                    ticker="AAPL",
                    start="2023-01-01",
                    end="2023-12-31",
                    lookback=10,
                    horizon=1,
                    output_dir=tmpdir,
                )

            for split in ("train", "val", "test"):
                assert os.path.exists(os.path.join(tmpdir, split, "X.npy"))
                assert os.path.exists(os.path.join(tmpdir, split, "y.npy"))
            assert os.path.exists(os.path.join(tmpdir, "scaler.joblib"))

    def test_raises_on_empty_dataframe(self) -> None:
        mock_df = MagicMock()
        mock_df.empty = True

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("yfinance.download", return_value=mock_df):
                with pytest.raises(ValueError, match="No data returned"):
                    run_preprocess(
                        ticker="FAKE",
                        start="2023-01-01",
                        end="2023-12-31",
                        lookback=10,
                        horizon=1,
                        output_dir=tmpdir,
                    )

    def test_npy_shapes_are_consistent(self) -> None:
        mock_df = MagicMock()
        mock_df.empty = False
        mock_df.__getitem__.return_value.dropna.return_value.tolist.return_value = [
            float(i) for i in range(200)
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            with patch("yfinance.download", return_value=mock_df):
                run_preprocess(
                    ticker="AAPL",
                    start="2023-01-01",
                    end="2023-12-31",
                    lookback=20,
                    horizon=1,
                    output_dir=tmpdir,
                )

            X_train = np.load(os.path.join(tmpdir, "train", "X.npy"))
            y_train = np.load(os.path.join(tmpdir, "train", "y.npy"))
            assert X_train.shape[1] == 20
            assert X_train.shape[0] == y_train.shape[0]

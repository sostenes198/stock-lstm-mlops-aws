from __future__ import annotations

import json
import os
import tempfile
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from ml.evaluate import mae, mape, rmse


class TestMae:
    def test_perfect_prediction(self) -> None:
        assert mae([1.0, 2.0, 3.0], [1.0, 2.0, 3.0]) == pytest.approx(0.0)

    def test_simple_error(self) -> None:
        assert mae([1.0, 3.0], [2.0, 2.0]) == pytest.approx(1.0)

    def test_asymmetric_errors(self) -> None:
        assert mae([0.0, 10.0], [2.0, 6.0]) == pytest.approx(3.0)


class TestRmse:
    def test_perfect_prediction(self) -> None:
        assert rmse([1.0, 2.0], [1.0, 2.0]) == pytest.approx(0.0)

    def test_simple_error(self) -> None:
        result = rmse([0.0, 0.0], [1.0, 1.0])
        assert result == pytest.approx(1.0)

    def test_larger_errors_penalized_more(self) -> None:
        result_rmse = rmse([0.0, 0.0, 0.0], [3.0, 0.0, 0.0])
        result_mae = mae([0.0, 0.0, 0.0], [3.0, 0.0, 0.0])
        assert result_rmse > result_mae


class TestMape:
    def test_perfect_prediction(self) -> None:
        assert mape([1.0, 2.0], [1.0, 2.0]) == pytest.approx(0.0)

    def test_fifty_percent_error(self) -> None:
        assert mape([2.0], [1.0]) == pytest.approx(50.0)

    def test_skips_zero_true_values(self) -> None:
        result = mape([0.0, 2.0], [1.0, 1.0])
        assert result == pytest.approx(25.0)


class TestRunEvaluate:
    def _write_test_data(self, data_dir: str, n: int = 10, lookback: int = 5) -> None:
        test_dir = os.path.join(data_dir, "test")
        os.makedirs(test_dir)
        np.save(os.path.join(test_dir, "X.npy"), np.zeros((n, lookback)))
        np.save(os.path.join(test_dir, "y.npy"), np.ones(n) * 0.5)

    def test_writes_evaluation_json(self) -> None:
        mock_model = MagicMock()
        mock_model.predict.return_value = np.array([[0.5]] * 10)
        mock_tf = MagicMock()
        mock_tf.keras.models.load_model.return_value = mock_model

        with tempfile.TemporaryDirectory() as tmpdir:
            model_dir = os.path.join(tmpdir, "model")
            data_dir = os.path.join(tmpdir, "data")
            out_dir = os.path.join(tmpdir, "evaluation")
            os.makedirs(model_dir)
            open(os.path.join(model_dir, "model.keras"), "w").close()
            self._write_test_data(data_dir)

            with patch.dict("sys.modules", {"tensorflow": mock_tf}):
                from ml.evaluate import run_evaluate  # noqa: PLC0415
                run_evaluate(model_dir=model_dir, data_dir=data_dir, output_dir=out_dir)

            eval_path = os.path.join(out_dir, "evaluation.json")
            assert os.path.exists(eval_path)
            with open(eval_path) as f:
                content = json.load(f)
            assert "metrics" in content
            assert "mae" in content["metrics"]
            assert "rmse" in content["metrics"]
            assert "mape" in content["metrics"]

    def test_returns_metrics_dict(self) -> None:
        mock_model = MagicMock()
        mock_model.predict.return_value = np.array([[0.5]] * 10)
        mock_tf = MagicMock()
        mock_tf.keras.models.load_model.return_value = mock_model

        with tempfile.TemporaryDirectory() as tmpdir:
            model_dir = os.path.join(tmpdir, "model")
            data_dir = os.path.join(tmpdir, "data")
            out_dir = os.path.join(tmpdir, "evaluation")
            os.makedirs(model_dir)
            open(os.path.join(model_dir, "model.keras"), "w").close()
            self._write_test_data(data_dir)

            with patch.dict("sys.modules", {"tensorflow": mock_tf}):
                from ml.evaluate import run_evaluate  # noqa: PLC0415
                metrics = run_evaluate(model_dir=model_dir, data_dir=data_dir, output_dir=out_dir)

            assert isinstance(metrics["mae"], float)
            assert isinstance(metrics["rmse"], float)
            assert isinstance(metrics["mape"], float)

    def test_perfect_model_gives_zero_metrics(self) -> None:
        mock_model = MagicMock()
        mock_model.predict.return_value = np.array([[0.5]] * 10)
        mock_tf = MagicMock()
        mock_tf.keras.models.load_model.return_value = mock_model

        with tempfile.TemporaryDirectory() as tmpdir:
            model_dir = os.path.join(tmpdir, "model")
            data_dir = os.path.join(tmpdir, "data")
            out_dir = os.path.join(tmpdir, "evaluation")
            os.makedirs(model_dir)
            open(os.path.join(model_dir, "model.keras"), "w").close()
            self._write_test_data(data_dir, n=10)

            with patch.dict("sys.modules", {"tensorflow": mock_tf}):
                from ml.evaluate import run_evaluate  # noqa: PLC0415
                metrics = run_evaluate(model_dir=model_dir, data_dir=data_dir, output_dir=out_dir)

            assert metrics["mae"] == pytest.approx(0.0, abs=1e-6)
            assert metrics["rmse"] == pytest.approx(0.0, abs=1e-6)

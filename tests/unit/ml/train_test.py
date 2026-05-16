from __future__ import annotations

import os
import tempfile
from unittest.mock import MagicMock, patch

import numpy as np


class TestRunTrain:
    def _write_data(self, data_dir: str, lookback: int = 10) -> None:
        for split in ("train", "val"):
            split_dir = os.path.join(data_dir, split)
            os.makedirs(split_dir)
            np.save(os.path.join(split_dir, "X.npy"), np.zeros((20, lookback)))
            np.save(os.path.join(split_dir, "y.npy"), np.zeros(20))

    def test_saves_model_to_model_dir(self) -> None:
        mock_model = MagicMock()
        mock_build = MagicMock(return_value=mock_model)

        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = os.path.join(tmpdir, "data")
            model_dir = os.path.join(tmpdir, "model")
            self._write_data(data_dir, lookback=10)

            with patch("ml.train.build_lstm_model", mock_build):
                from ml.train import run_train  # noqa: PLC0415
                run_train(data_dir=data_dir, model_dir=model_dir, hp_dict={"lookback": "10"})

            mock_model.save.assert_called_once_with(os.path.join(model_dir, "model.keras"))

    def test_fit_receives_reshaped_arrays(self) -> None:
        mock_model = MagicMock()
        mock_build = MagicMock(return_value=mock_model)

        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = os.path.join(tmpdir, "data")
            model_dir = os.path.join(tmpdir, "model")
            self._write_data(data_dir, lookback=10)

            with patch("ml.train.build_lstm_model", mock_build):
                from ml.train import run_train  # noqa: PLC0415
                run_train(data_dir=data_dir, model_dir=model_dir, hp_dict={"lookback": "10"})

            fit_call = mock_model.fit.call_args
            X_arg = fit_call[0][0]
            assert X_arg.shape == (20, 10, 1)

    def test_copies_scaler_when_present(self) -> None:
        mock_model = MagicMock()
        mock_build = MagicMock(return_value=mock_model)

        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = os.path.join(tmpdir, "data")
            model_dir = os.path.join(tmpdir, "model")
            self._write_data(data_dir, lookback=10)
            scaler_path = os.path.join(data_dir, "scaler.joblib")
            open(scaler_path, "w").close()

            with patch("ml.train.build_lstm_model", mock_build):
                from ml.train import run_train  # noqa: PLC0415
                run_train(data_dir=data_dir, model_dir=model_dir, hp_dict={"lookback": "10"})

            assert os.path.exists(os.path.join(model_dir, "scaler.joblib"))

    def test_no_error_when_scaler_missing(self) -> None:
        mock_model = MagicMock()
        mock_build = MagicMock(return_value=mock_model)

        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = os.path.join(tmpdir, "data")
            model_dir = os.path.join(tmpdir, "model")
            self._write_data(data_dir, lookback=10)

            with patch("ml.train.build_lstm_model", mock_build):
                from ml.train import run_train  # noqa: PLC0415
                run_train(data_dir=data_dir, model_dir=model_dir, hp_dict={"lookback": "10"})

    def test_passes_hyperparameters_to_build(self) -> None:
        mock_model = MagicMock()
        mock_build = MagicMock(return_value=mock_model)

        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = os.path.join(tmpdir, "data")
            model_dir = os.path.join(tmpdir, "model")
            self._write_data(data_dir, lookback=10)

            with patch("ml.train.build_lstm_model", mock_build):
                from ml.train import run_train  # noqa: PLC0415
                run_train(data_dir=data_dir, model_dir=model_dir, hp_dict={"units": "128", "lookback": "10"})

            hp_used = mock_build.call_args[0][0]
            assert hp_used.units == 128

    def test_skips_inference_copy_when_missing(self) -> None:
        mock_model = MagicMock()
        mock_build = MagicMock(return_value=mock_model)

        with tempfile.TemporaryDirectory() as tmpdir:
            data_dir = os.path.join(tmpdir, "data")
            model_dir = os.path.join(tmpdir, "model")
            self._write_data(data_dir, lookback=10)

            with patch("ml.train.build_lstm_model", mock_build), patch("ml.train.os.path.dirname", return_value="/nonexistent"):
                from ml.train import run_train  # noqa: PLC0415
                run_train(data_dir=data_dir, model_dir=model_dir, hp_dict={"lookback": "10"})

            assert not os.path.exists(os.path.join(model_dir, "inference.py"))

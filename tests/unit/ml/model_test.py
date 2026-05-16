from __future__ import annotations

from unittest.mock import MagicMock, call, patch

import pytest

from ml.hyperparameters import HyperParameters
from ml.model import build_lstm_model


class TestBuildLstmModel:
    def _make_mock_model(self) -> MagicMock:
        mock_model = MagicMock()
        return mock_model

    def test_returns_compiled_model(self) -> None:
        hp = HyperParameters(units=32, layers=2, dropout=0.1, learning_rate=0.001, lookback=10, horizon=1)

        mock_tf = MagicMock()
        mock_input = MagicMock()
        mock_lstm = MagicMock()
        mock_dropout = MagicMock()
        mock_dense = MagicMock()
        mock_model = MagicMock()
        mock_adam = MagicMock()

        mock_tf.keras.Input.return_value = mock_input
        mock_tf.keras.layers.LSTM.return_value = mock_lstm
        mock_tf.keras.layers.LSTM.return_value.return_value = mock_lstm
        mock_tf.keras.layers.Dropout.return_value = mock_dropout
        mock_tf.keras.layers.Dropout.return_value.return_value = mock_dropout
        mock_tf.keras.layers.Dense.return_value = mock_dense
        mock_tf.keras.layers.Dense.return_value.return_value = mock_dense
        mock_tf.keras.Model.return_value = mock_model
        mock_tf.keras.optimizers.Adam.return_value = mock_adam

        with patch.dict("sys.modules", {"tensorflow": mock_tf}):
            result = build_lstm_model(hp)

        assert result is mock_model
        mock_model.compile.assert_called_once()

    def test_uses_correct_input_shape(self) -> None:
        hp = HyperParameters(lookback=30, horizon=1)

        mock_tf = MagicMock()
        mock_tf.keras.layers.LSTM.return_value.return_value = MagicMock()
        mock_tf.keras.layers.Dropout.return_value.return_value = MagicMock()
        mock_tf.keras.layers.Dense.return_value.return_value = MagicMock()
        mock_tf.keras.Model.return_value = MagicMock()

        with patch.dict("sys.modules", {"tensorflow": mock_tf}):
            build_lstm_model(hp)

        mock_tf.keras.Input.assert_called_once_with(shape=(30, 1))

    def test_stacks_correct_number_of_layers(self) -> None:
        hp = HyperParameters(layers=3, units=64, dropout=0.2, lookback=10, horizon=1)

        mock_tf = MagicMock()
        mock_tf.keras.layers.LSTM.return_value.return_value = MagicMock()
        mock_tf.keras.layers.Dropout.return_value.return_value = MagicMock()
        mock_tf.keras.layers.Dense.return_value.return_value = MagicMock()
        mock_tf.keras.Model.return_value = MagicMock()

        with patch.dict("sys.modules", {"tensorflow": mock_tf}):
            build_lstm_model(hp)

        assert mock_tf.keras.layers.LSTM.call_count == 3
        assert mock_tf.keras.layers.Dropout.call_count == 3

    def test_return_sequences_false_for_last_layer(self) -> None:
        hp = HyperParameters(layers=2, units=32, lookback=10, horizon=1)

        mock_tf = MagicMock()
        mock_tf.keras.layers.LSTM.return_value.return_value = MagicMock()
        mock_tf.keras.layers.Dropout.return_value.return_value = MagicMock()
        mock_tf.keras.layers.Dense.return_value.return_value = MagicMock()
        mock_tf.keras.Model.return_value = MagicMock()

        with patch.dict("sys.modules", {"tensorflow": mock_tf}):
            build_lstm_model(hp)

        lstm_calls = mock_tf.keras.layers.LSTM.call_args_list
        assert lstm_calls[0] == call(32, return_sequences=True)
        assert lstm_calls[1] == call(32, return_sequences=False)

    def test_dense_output_matches_horizon(self) -> None:
        hp = HyperParameters(layers=1, units=32, lookback=10, horizon=5)

        mock_tf = MagicMock()
        mock_tf.keras.layers.LSTM.return_value.return_value = MagicMock()
        mock_tf.keras.layers.Dropout.return_value.return_value = MagicMock()
        mock_tf.keras.layers.Dense.return_value.return_value = MagicMock()
        mock_tf.keras.Model.return_value = MagicMock()

        with patch.dict("sys.modules", {"tensorflow": mock_tf}):
            build_lstm_model(hp)

        mock_tf.keras.layers.Dense.assert_called_once_with(5)

    def test_compile_uses_mse_and_mae(self) -> None:
        hp = HyperParameters(layers=1, units=16, lookback=5, horizon=1)

        mock_tf = MagicMock()
        mock_tf.keras.layers.LSTM.return_value.return_value = MagicMock()
        mock_tf.keras.layers.Dropout.return_value.return_value = MagicMock()
        mock_tf.keras.layers.Dense.return_value.return_value = MagicMock()
        mock_model = MagicMock()
        mock_tf.keras.Model.return_value = mock_model

        with patch.dict("sys.modules", {"tensorflow": mock_tf}):
            build_lstm_model(hp)

        _, compile_kwargs = mock_model.compile.call_args
        assert compile_kwargs["loss"] == "mse"
        assert "mae" in compile_kwargs["metrics"]

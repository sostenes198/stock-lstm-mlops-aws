from __future__ import annotations

import json
import os
import tempfile
from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from ml.inference import input_fn, model_fn, output_fn, predict_fn


class TestInputFn:
    def test_parses_json_instances(self) -> None:
        body = json.dumps({"instances": [[1.0, 2.0, 3.0]]})
        result = input_fn(body, "application/json")
        assert result == [[1.0, 2.0, 3.0]]

    def test_raises_on_unsupported_content_type(self) -> None:
        with pytest.raises(ValueError, match="Unsupported content type"):
            input_fn("{}", "text/plain")

    def test_parses_multiple_instances(self) -> None:
        body = json.dumps({"instances": [[1.0, 2.0], [3.0, 4.0]]})
        result = input_fn(body, "application/json")
        assert len(result) == 2


class TestOutputFn:
    def test_returns_json_string(self) -> None:
        predictions = [[150.0], [151.5]]
        result = output_fn(predictions)
        data = json.loads(result)
        assert data == {"predictions": [[150.0], [151.5]]}

    def test_single_prediction(self) -> None:
        result = output_fn([[42.0]])
        data = json.loads(result)
        assert data["predictions"][0][0] == pytest.approx(42.0)


class TestPredictFn:
    def test_returns_inverse_transformed_prediction(self) -> None:
        mock_model = MagicMock()
        mock_model.predict.return_value = np.array([[0.5]])

        mock_scaler = MagicMock()
        mock_scaler.transform.return_value = [[0.1]] * 5
        mock_scaler.inverse_transform.return_value = [[155.0]]

        result = predict_fn([[100.0, 101.0, 102.0, 103.0, 104.0]], (mock_model, mock_scaler))

        assert result == [[pytest.approx(155.0)]]

    def test_calls_model_with_reshaped_input(self) -> None:
        mock_model = MagicMock()
        mock_model.predict.return_value = np.array([[0.5]])
        mock_scaler = MagicMock()
        mock_scaler.transform.return_value = [[0.1]] * 3
        mock_scaler.inverse_transform.return_value = [[100.0]]

        predict_fn([[1.0, 2.0, 3.0]], (mock_model, mock_scaler))

        predict_call = mock_model.predict.call_args[0][0]
        assert predict_call.shape == (1, 3, 1)

    def test_handles_multiple_instances(self) -> None:
        mock_model = MagicMock()
        mock_model.predict.return_value = np.array([[0.5]])
        mock_scaler = MagicMock()
        mock_scaler.transform.return_value = [[0.1]] * 3
        mock_scaler.inverse_transform.return_value = [[100.0]]

        result = predict_fn([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]], (mock_model, mock_scaler))
        assert len(result) == 2


class TestModelFn:
    def test_loads_model_and_scaler(self) -> None:
        mock_tf = MagicMock()
        mock_model = MagicMock()
        mock_tf.keras.models.load_model.return_value = mock_model

        mock_joblib = MagicMock()
        mock_scaler = MagicMock()
        mock_joblib.load.return_value = mock_scaler

        with tempfile.TemporaryDirectory() as tmpdir:
            open(os.path.join(tmpdir, "model.keras"), "w").close()
            open(os.path.join(tmpdir, "scaler.joblib"), "w").close()

            with patch.dict("sys.modules", {"tensorflow": mock_tf, "joblib": mock_joblib}):
                model, scaler = model_fn(tmpdir)

        assert model is mock_model
        assert scaler is mock_scaler

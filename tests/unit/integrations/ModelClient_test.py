from __future__ import annotations

import os
import pathlib
from unittest.mock import MagicMock

import pytest
from pytest_mock import MockerFixture

from assets.fakers.StockPriceSeriesFaker import StockPriceSeriesFaker
from integrations.ModelClient import ModelClient
from settings import Settings
from shared.errors import ModelUnavailableError, PredictionError


def _settings(backend: str = "local", version: str = "v1", bucket: str = "") -> Settings:
    return Settings(model_backend=backend, model_version=version, model_bucket=bucket)


def _loaded_client(mocker: MockerFixture, predicted: float = 100.0) -> tuple[ModelClient, MagicMock]:
    """Create a ModelClient with mocked model loading. Returns (client, predict_fn_mock)."""
    mock_model = MagicMock()
    mock_scaler = MagicMock()
    mocker.patch("ml.inference.model_fn", return_value=(mock_model, mock_scaler))
    mocker.patch.object(ModelClient, "_resolve_model_dir", return_value="models/v1")
    client = ModelClient(_settings())
    mock_predict_fn: MagicMock = MagicMock(return_value=[[predicted]])
    client._predict_fn = mock_predict_fn
    return client, mock_predict_fn


class TestModelClientInit:
    def test_successful_init_when_model_loads(self, mocker: MockerFixture) -> None:
        client, _ = _loaded_client(mocker)
        assert client.endpoint_status() == "Loaded"

    def test_raises_model_unavailable_when_load_fails(self, mocker: MockerFixture) -> None:
        mocker.patch("ml.inference.model_fn", side_effect=OSError("no such file"))
        mocker.patch.object(ModelClient, "_resolve_model_dir", return_value="models/v1")
        with pytest.raises(ModelUnavailableError, match="Failed to load model"):
            ModelClient(_settings())


class TestResolveModelDir:
    def test_local_backend_returns_models_path(self, mocker: MockerFixture) -> None:
        client = ModelClient.__new__(ModelClient)
        result = client._resolve_model_dir(_settings(backend="local", version="v1"))
        assert result == os.path.join("models", "v1")

    def test_s3_backend_calls_download(self, mocker: MockerFixture) -> None:
        mock_download = mocker.patch.object(ModelClient, "_download_from_s3", return_value="/tmp/model-xyz")
        client = ModelClient.__new__(ModelClient)
        result = client._resolve_model_dir(_settings(backend="s3", version="v1", bucket="my-bucket"))
        mock_download.assert_called_once()
        assert result == "/tmp/model-xyz"


class TestDownloadFromS3:
    def test_downloads_objects_and_returns_tempdir(self, mocker: MockerFixture, tmp_path: pathlib.Path) -> None:
        mock_s3 = MagicMock()
        mock_paginator = MagicMock()
        mock_paginator.paginate.return_value = [
            {"Contents": [
                {"Key": "models/v1/model.keras"},
                {"Key": "models/v1/scaler.joblib"},
            ]}
        ]
        mock_s3.get_paginator.return_value = mock_paginator
        mocker.patch("boto3.client", return_value=mock_s3)
        mocker.patch("tempfile.mkdtemp", return_value=str(tmp_path))

        client = ModelClient.__new__(ModelClient)
        result = client._download_from_s3(_settings(backend="s3", version="v1", bucket="my-bucket"))

        assert result == str(tmp_path)
        assert mock_s3.download_file.call_count == 2

    def test_skips_keys_with_empty_filename(self, mocker: MockerFixture, tmp_path: pathlib.Path) -> None:
        mock_s3 = MagicMock()
        mock_paginator = MagicMock()
        mock_paginator.paginate.return_value = [
            {"Contents": [{"Key": "models/v1/"}]}  # directory key — basename is empty
        ]
        mock_s3.get_paginator.return_value = mock_paginator
        mocker.patch("boto3.client", return_value=mock_s3)
        mocker.patch("tempfile.mkdtemp", return_value=str(tmp_path))

        client = ModelClient.__new__(ModelClient)
        client._download_from_s3(_settings(backend="s3", version="v1", bucket="my-bucket"))

        mock_s3.download_file.assert_not_called()


class TestPredict:
    def test_returns_float_prediction(self, mocker: MockerFixture) -> None:
        client, _ = _loaded_client(mocker, predicted=42.5)
        series = StockPriceSeriesFaker.make(n_prices=60)
        result = client.predict(series, lookback=60)
        assert result == pytest.approx(42.5)

    def test_passes_window_and_model_to_predict_fn(self, mocker: MockerFixture) -> None:
        client, mock_fn = _loaded_client(mocker, predicted=10.0)
        series = StockPriceSeriesFaker.make(n_prices=60)
        client.predict(series, lookback=60)
        args = mock_fn.call_args
        assert isinstance(args[0][0], list)       # instances
        assert args[0][1] == (client._model, client._scaler)

    def test_raises_prediction_error_when_fn_fails(self, mocker: MockerFixture) -> None:
        client, _ = _loaded_client(mocker)
        client._predict_fn = MagicMock(side_effect=RuntimeError("model exploded"))
        series = StockPriceSeriesFaker.make(n_prices=60)
        with pytest.raises(PredictionError, match="Prediction failed"):
            client.predict(series, lookback=60)


class TestEndpointStatus:
    def test_returns_loaded(self, mocker: MockerFixture) -> None:
        client, _ = _loaded_client(mocker)
        assert client.endpoint_status() == "Loaded"

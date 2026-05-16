from __future__ import annotations

import json
from typing import Any
from unittest.mock import MagicMock

import pytest
from pytest_mock import MockerFixture

from assets.fakers.StockPriceSeriesFaker import StockPriceSeriesFaker
from integrations.SageMakerEndpointClient import SageMakerEndpointClient
from settings import Settings
from shared.errors import EndpointUnavailableError, PredictionError


def _patch_boto3(mocker: MockerFixture, runtime: Any, sm: Any) -> None:
    mocker.patch(
        "integrations.SageMakerEndpointClient.boto3.client",
        side_effect=[runtime, sm],
    )


class TestPredict:
    def test_returns_predicted_float(self, mocker: MockerFixture) -> None:
        # arrange
        mock_body = MagicMock()
        mock_body.read.return_value = json.dumps({"predictions": [[152.5]]}).encode()
        mock_runtime = MagicMock()
        mock_runtime.invoke_endpoint.return_value = {"Body": mock_body}
        _patch_boto3(mocker, mock_runtime, MagicMock())

        client = SageMakerEndpointClient(Settings())
        series = StockPriceSeriesFaker.make(n_prices=60)
        # act
        result = client.predict(series, lookback=60)
        # assert
        assert result == pytest.approx(152.5)

    def test_sends_correct_payload(self, mocker: MockerFixture) -> None:
        # arrange
        mock_body = MagicMock()
        mock_body.read.return_value = json.dumps({"predictions": [[100.0]]}).encode()
        mock_runtime = MagicMock()
        mock_runtime.invoke_endpoint.return_value = {"Body": mock_body}
        _patch_boto3(mocker, mock_runtime, MagicMock())

        client = SageMakerEndpointClient(Settings())
        series = StockPriceSeriesFaker.make(n_prices=5)
        # act
        client.predict(series, lookback=3)
        # assert
        call_kwargs = mock_runtime.invoke_endpoint.call_args
        payload = json.loads(call_kwargs.kwargs["Body"])
        assert "instances" in payload
        assert len(payload["instances"][0]) == 3  # window size == lookback

    def test_raises_prediction_error_on_invocation_failure(
        self, mocker: MockerFixture
    ) -> None:
        # arrange
        mock_runtime = MagicMock()
        mock_runtime.invoke_endpoint.side_effect = Exception("connection refused")
        _patch_boto3(mocker, mock_runtime, MagicMock())

        client = SageMakerEndpointClient(Settings())
        series = StockPriceSeriesFaker.make(n_prices=60)
        # act / assert
        with pytest.raises(PredictionError, match="connection refused"):
            client.predict(series, lookback=60)


class TestEndpointStatus:
    def test_returns_status_string(self, mocker: MockerFixture) -> None:
        # arrange
        mock_sm = MagicMock()
        mock_sm.describe_endpoint.return_value = {"EndpointStatus": "InService"}
        _patch_boto3(mocker, MagicMock(), mock_sm)

        client = SageMakerEndpointClient(Settings())
        # act
        result = client.endpoint_status()
        # assert
        assert result == "InService"

    def test_raises_endpoint_unavailable_on_error(self, mocker: MockerFixture) -> None:
        # arrange
        mock_sm = MagicMock()
        mock_sm.describe_endpoint.side_effect = Exception("endpoint not found")
        _patch_boto3(mocker, MagicMock(), mock_sm)

        client = SageMakerEndpointClient(Settings())
        # act / assert
        with pytest.raises(EndpointUnavailableError, match="endpoint not found"):
            client.endpoint_status()

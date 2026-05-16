from __future__ import annotations

import json

import boto3

from domain.stock_prediction import StockPriceSeries
from settings import Settings
from shared.errors import EndpointUnavailableError, PredictionError


class SageMakerEndpointClient:
    def __init__(self, settings: Settings) -> None:
        self._endpoint_name = settings.sagemaker_endpoint_name
        self._runtime = boto3.client("sagemaker-runtime", region_name=settings.aws_region)
        self._sm = boto3.client("sagemaker", region_name=settings.aws_region)

    def predict(self, series: StockPriceSeries, lookback: int = 60) -> float:
        window = series.last_window(lookback)
        payload = json.dumps({"instances": [window]})
        try:
            response = self._runtime.invoke_endpoint(
                EndpointName=self._endpoint_name,
                ContentType="application/json",
                Body=payload,
            )
        except Exception as exc:
            raise PredictionError(f"Endpoint invocation failed: {exc}") from exc

        body = response["Body"].read()
        result: dict[str, list[list[float]]] = json.loads(body)
        return float(result["predictions"][0][0])

    def endpoint_status(self) -> str:
        try:
            response = self._sm.describe_endpoint(EndpointName=self._endpoint_name)
            return str(response["EndpointStatus"])
        except Exception as exc:
            raise EndpointUnavailableError(f"Cannot describe endpoint: {exc}") from exc

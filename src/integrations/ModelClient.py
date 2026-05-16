from __future__ import annotations

import os
import tempfile

from domain.stock_prediction import StockPriceSeries
from settings import Settings
from shared.errors import ModelUnavailableError, PredictionError


class ModelClient:
    def __init__(self, settings: Settings) -> None:
        model_dir = self._resolve_model_dir(settings)
        try:
            from ml.inference import model_fn, predict_fn  # noqa: PLC0415

            self._model, self._scaler = model_fn(model_dir)
            self._predict_fn = predict_fn
        except Exception as exc:
            raise ModelUnavailableError(f"Failed to load model from {model_dir}: {exc}") from exc

    def _resolve_model_dir(self, settings: Settings) -> str:
        if settings.model_backend == "s3":
            return self._download_from_s3(settings)
        return os.path.join("models", settings.model_version)

    def _download_from_s3(self, settings: Settings) -> str:
        import boto3  # noqa: PLC0415

        s3 = boto3.client("s3", region_name=settings.aws_region)
        prefix = f"models/{settings.model_version}/"
        tmp_dir = tempfile.mkdtemp(prefix="model-")

        paginator = s3.get_paginator("list_objects_v2")
        for page in paginator.paginate(Bucket=settings.model_bucket, Prefix=prefix):
            for obj in page.get("Contents", []):
                key: str = obj["Key"]
                filename = os.path.basename(key)
                if filename:
                    dest = os.path.join(tmp_dir, filename)
                    s3.download_file(settings.model_bucket, key, dest)

        return tmp_dir

    def predict(self, series: StockPriceSeries, lookback: int = 60) -> float:
        window = series.last_window(lookback)
        try:
            result: list[list[float]] = self._predict_fn([window], (self._model, self._scaler))
            return float(result[0][0])
        except Exception as exc:
            raise PredictionError(f"Prediction failed: {exc}") from exc

    def endpoint_status(self) -> str:
        return "Loaded"

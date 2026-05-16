from __future__ import annotations

import json
import os
from typing import Any


def model_fn(model_dir: str) -> tuple[Any, Any]:
    import joblib  # noqa: PLC0415
    import tensorflow as tf  # noqa: PLC0415

    model = tf.keras.models.load_model(os.path.join(model_dir, "model.keras"))
    scaler = joblib.load(os.path.join(model_dir, "scaler.joblib"))
    return model, scaler


def input_fn(request_body: str, content_type: str = "application/json") -> list[list[float]]:
    if content_type != "application/json":
        raise ValueError(f"Unsupported content type: {content_type}")
    data: dict[str, list[list[float]]] = json.loads(request_body)
    return data["instances"]


def predict_fn(instances: list[list[float]], model_and_scaler: tuple[Any, Any]) -> list[list[float]]:
    import numpy as np  # noqa: PLC0415

    model, scaler = model_and_scaler
    results: list[list[float]] = []
    for window in instances:
        scaled = scaler.transform([[v] for v in window])
        arr = np.array(scaled).reshape(1, len(window), 1)
        pred_scaled = model.predict(arr, verbose=0)
        pred = scaler.inverse_transform([[float(pred_scaled[0][0])]])
        results.append([float(pred[0][0])])
    return results


def output_fn(predictions: list[list[float]], accept: str = "application/json") -> str:
    return json.dumps({"predictions": predictions})

from __future__ import annotations

import json
import math
import os


def mae(y_true: list[float], y_pred: list[float]) -> float:
    return sum(abs(t - p) for t, p in zip(y_true, y_pred, strict=False)) / len(y_true)


def rmse(y_true: list[float], y_pred: list[float]) -> float:
    return math.sqrt(sum((t - p) ** 2 for t, p in zip(y_true, y_pred, strict=False)) / len(y_true))


def mape(y_true: list[float], y_pred: list[float]) -> float:
    return (
        sum(abs((t - p) / t) for t, p in zip(y_true, y_pred, strict=False) if t != 0)
        / len(y_true)
        * 100
    )


def run_evaluate(
    model_dir: str,
    data_dir: str,
    output_dir: str,
) -> dict[str, float]:
    import numpy as np  # noqa: PLC0415

    import tensorflow as tf  # noqa: F401,PLC0415

    model = tf.keras.models.load_model(os.path.join(model_dir, "model.keras"))

    X_test = np.load(os.path.join(data_dir, "test", "X.npy"))
    y_test = np.load(os.path.join(data_dir, "test", "y.npy"))
    lookback = X_test.shape[1]
    X_test = X_test.reshape(-1, lookback, 1)

    preds = model.predict(X_test, verbose=0)
    y_pred = [float(p[0]) for p in preds]
    y_true = [float(v) for v in y_test]

    metrics = {
        "mae": mae(y_true, y_pred),
        "rmse": rmse(y_true, y_pred),
        "mape": mape(y_true, y_pred),
    }

    os.makedirs(output_dir, exist_ok=True)
    with open(os.path.join(output_dir, "evaluation.json"), "w") as f:
        json.dump({"metrics": metrics}, f)

    return metrics


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", default="/opt/ml/processing/model")
    parser.add_argument("--data-dir", default="/opt/ml/processing/input")
    parser.add_argument("--output-dir", default="/opt/ml/processing/evaluation")
    args = parser.parse_args()

    run_evaluate(
        model_dir=args.model_dir,
        data_dir=args.data_dir,
        output_dir=args.output_dir,
    )

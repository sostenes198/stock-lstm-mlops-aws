"""Generate the forecast-vs-actual chart used in the README.

Usage (from the repository root):
    PYTHONPATH=src poetry run python tools/generate_forecast_chart.py

It downloads the same PETR4.SA history used for training, rebuilds the chronological test split,
runs the versioned model and the naive persistence baseline, and writes docs/assets/forecast_vs_actual.png.
"""

from __future__ import annotations

import os
import tempfile

import joblib
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import tensorflow as tf  # noqa: E402
import yfinance as yf  # noqa: E402

from ml.preprocess import run_preprocess  # noqa: E402

TICKER = "PETR4.SA"
START, END = "2015-01-01", "2024-12-31"
LOOKBACK = 60
MODEL_DIR = os.path.join("models", "v1")
OUTPUT = os.path.join("docs", "assets", "forecast_vs_actual.png")


def main() -> None:
    with tempfile.TemporaryDirectory() as data_dir:
        run_preprocess(TICKER, START, END, LOOKBACK, 1, data_dir)
        x_test = np.load(os.path.join(data_dir, "test", "X.npy"))
        y_test = np.load(os.path.join(data_dir, "test", "y.npy"))

    model = tf.keras.models.load_model(os.path.join(MODEL_DIR, "model.keras"))
    scaler = joblib.load(os.path.join(MODEL_DIR, "scaler.joblib"))

    y_pred = model.predict(x_test.reshape(-1, LOOKBACK, 1), verbose=0).reshape(-1)
    inverse = lambda values: scaler.inverse_transform(np.asarray(values).reshape(-1, 1)).reshape(-1)  # noqa: E731
    actual, lstm, naive = inverse(y_test), inverse(y_pred), inverse(x_test[:, -1])

    dates = yf.Ticker(TICKER).history(start=START, end=END, auto_adjust=True).index[-len(actual) :]

    fig, ax = plt.subplots(figsize=(11, 5), dpi=150)
    ax.plot(dates, actual, label="Actual close", color="#1f2937", linewidth=2)
    ax.plot(dates, lstm, label="LSTM forecast", color="#2563eb", linewidth=1.5)
    ax.plot(dates, naive, label="Naive baseline (previous close)", color="#f59e0b", linewidth=1.2, linestyle="--")
    ax.set_title(f"{TICKER}: next-day close forecast on the held-out test set")
    ax.set_ylabel("Adjusted close (BRL)")
    ax.grid(alpha=0.25)
    ax.legend()
    fig.tight_layout()
    os.makedirs(os.path.dirname(OUTPUT), exist_ok=True)
    fig.savefig(OUTPUT)
    print(f"Saved {OUTPUT}")


if __name__ == "__main__":
    main()

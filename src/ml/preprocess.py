from __future__ import annotations

import os
from typing import Any


def make_windows(
    series: list[float], lookback: int, horizon: int = 1
) -> tuple[list[list[float]], list[float]]:
    X: list[list[float]] = []
    y: list[float] = []
    for i in range(len(series) - lookback - horizon + 1):
        X.append(series[i : i + lookback])
        y.append(series[i + lookback + horizon - 1])
    return X, y


def temporal_split(
    X: list[list[float]],
    y: list[float],
    val_ratio: float = 0.1,
    test_ratio: float = 0.1,
) -> tuple[
    list[list[float]],
    list[float],
    list[list[float]],
    list[float],
    list[list[float]],
    list[float],
]:
    n = len(X)
    n_test = max(1, int(n * test_ratio))
    n_val = max(1, int(n * val_ratio))
    n_train = n - n_val - n_test

    X_train, y_train = X[:n_train], y[:n_train]
    X_val, y_val = X[n_train : n_train + n_val], y[n_train : n_train + n_val]
    X_test, y_test = X[n_train + n_val :], y[n_train + n_val :]
    return X_train, y_train, X_val, y_val, X_test, y_test


def run_preprocess(
    ticker: str,
    start: str,
    end: str,
    lookback: int,
    horizon: int,
    output_dir: str,
) -> None:
    import joblib  # noqa: PLC0415
    import numpy as np  # noqa: PLC0415
    import yfinance as yf  # noqa: PLC0415
    from sklearn.preprocessing import MinMaxScaler  # noqa: PLC0415

    df = yf.Ticker(ticker).history(start=start, end=end, auto_adjust=True)
    if df.empty:
        raise ValueError(f"No data returned for ticker {ticker}")

    closes: list[float] = [float(v) for v in df["Close"].dropna().tolist()]

    scaler: Any = MinMaxScaler(feature_range=(0, 1))
    scaled = scaler.fit_transform([[c] for c in closes])
    scaled_list = [float(row[0]) for row in scaled]

    X, y = make_windows(scaled_list, lookback, horizon)
    X_train, y_train, X_val, y_val, X_test, y_test = temporal_split(X, y)

    for split, Xs, ys in [
        ("train", X_train, y_train),
        ("val", X_val, y_val),
        ("test", X_test, y_test),
    ]:
        split_dir = os.path.join(output_dir, split)
        os.makedirs(split_dir, exist_ok=True)
        np.save(os.path.join(split_dir, "X.npy"), np.array(Xs))
        np.save(os.path.join(split_dir, "y.npy"), np.array(ys))

    scaler_path = os.path.join(output_dir, "scaler.joblib")
    joblib.dump(scaler, scaler_path)


if __name__ == "__main__":
    import subprocess
    import sys

    subprocess.check_call([
        sys.executable, "-m", "pip", "install",
        "pandas==2.2.3",
        "yfinance>=0.2.40,<0.3.0",
    ])

    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("--ticker", required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--lookback", type=int, default=60)
    parser.add_argument("--horizon", type=int, default=1)
    parser.add_argument("--output-dir", default="/opt/ml/processing/output")
    args = parser.parse_args()

    run_preprocess(
        ticker=args.ticker,
        start=args.start,
        end=args.end,
        lookback=args.lookback,
        horizon=args.horizon,
        output_dir=args.output_dir,
    )

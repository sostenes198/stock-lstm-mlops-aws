from __future__ import annotations

import os
import shutil

try:
    from ml.hyperparameters import HyperParameters
    from ml.model import build_lstm_model
except ModuleNotFoundError:  # pragma: no cover
    from hyperparameters import HyperParameters  # type: ignore[no-redef,import-not-found]
    from model import build_lstm_model  # type: ignore[no-redef,import-not-found]


def run_train(
    data_dir: str,
    model_dir: str,
    hp_dict: dict[str, str],
) -> None:
    import numpy as np  # noqa: PLC0415

    hp = HyperParameters.from_dict(hp_dict)

    X_train = np.load(os.path.join(data_dir, "train", "X.npy"))
    y_train = np.load(os.path.join(data_dir, "train", "y.npy"))
    X_val = np.load(os.path.join(data_dir, "val", "X.npy"))
    y_val = np.load(os.path.join(data_dir, "val", "y.npy"))

    X_train = X_train.reshape(-1, hp.lookback, 1)
    X_val = X_val.reshape(-1, hp.lookback, 1)

    model = build_lstm_model(hp)
    model.fit(
        X_train,
        y_train,
        validation_data=(X_val, y_val),
        epochs=hp.epochs,
        batch_size=hp.batch_size,
        verbose=2,
    )

    os.makedirs(model_dir, exist_ok=True)
    model.save(os.path.join(model_dir, "model.keras"))

    scaler_src = os.path.join(data_dir, "scaler.joblib")
    if os.path.exists(scaler_src):
        shutil.copy(scaler_src, os.path.join(model_dir, "scaler.joblib"))




if __name__ == "__main__":
    import argparse
    import json

    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", default=os.environ.get("SM_CHANNEL_TRAIN", "/opt/ml/input/data"))
    parser.add_argument("--model-dir", default=os.environ.get("SM_MODEL_DIR", "/opt/ml/model"))
    parser.add_argument("--hyperparameters", default="{}")
    args = parser.parse_args()

    raw_hp: dict[str, str] = json.loads(args.hyperparameters)
    run_train(data_dir=args.data_dir, model_dir=args.model_dir, hp_dict=raw_hp)

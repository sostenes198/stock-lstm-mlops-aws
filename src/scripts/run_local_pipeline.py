from __future__ import annotations

import argparse
import os
import sys
import tempfile


def main() -> None:
    parser = argparse.ArgumentParser(description="Run local ML training pipeline")
    parser.add_argument("--version", default="v1", help="Model version label (e.g. v1, v2)")
    parser.add_argument("--ticker", default="PETR4.SA")
    parser.add_argument("--start", default="2015-01-01")
    parser.add_argument("--end", default="2024-12-31")
    parser.add_argument("--lookback", type=int, default=60)
    parser.add_argument("--horizon", type=int, default=1)
    parser.add_argument("--units", type=int, default=64)
    parser.add_argument("--layers", type=int, default=2)
    parser.add_argument("--dropout", type=float, default=0.2)
    parser.add_argument("--learning-rate", type=float, default=0.001)
    parser.add_argument("--epochs", type=int, default=50)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--bucket", default="", help="S3 bucket name (required with --upload)")
    parser.add_argument("--upload", action="store_true", help="Upload model artefacts to S3")
    args = parser.parse_args()

    data_dir = os.path.join(tempfile.gettempdir(), "challenge-4", "data")
    model_dir = os.path.join("models", args.version)

    print(f"[1/3] Preprocessing {args.ticker} {args.start}→{args.end}…")
    from ml.preprocess import run_preprocess  # noqa: PLC0415

    run_preprocess(
        ticker=args.ticker,
        start=args.start,
        end=args.end,
        lookback=args.lookback,
        horizon=args.horizon,
        output_dir=data_dir,
    )

    hp_dict = {
        "lookback": str(args.lookback),
        "horizon": str(args.horizon),
        "units": str(args.units),
        "layers": str(args.layers),
        "dropout": str(args.dropout),
        "learning_rate": str(args.learning_rate),
        "epochs": str(args.epochs),
        "batch_size": str(args.batch_size),
    }

    print(f"[2/3] Training LSTM → {model_dir}…")
    from ml.train import run_train  # noqa: PLC0415

    run_train(data_dir=data_dir, model_dir=model_dir, hp_dict=hp_dict)

    print("[3/3] Evaluating…")
    from ml.evaluate import run_evaluate  # noqa: PLC0415

    metrics = run_evaluate(model_dir=model_dir, data_dir=data_dir, output_dir=model_dir)
    print(f"  MAE={metrics['mae']:.4f}  RMSE={metrics['rmse']:.4f}  MAPE={metrics['mape']:.2f}%")

    if args.upload:
        if not args.bucket:
            print("ERROR: --bucket is required when --upload is set", file=sys.stderr)
            sys.exit(1)
        _upload_to_s3(model_dir=model_dir, bucket=args.bucket, version=args.version)

    print(f"\nDone. Model saved to {model_dir}/")


def _upload_to_s3(model_dir: str, bucket: str, version: str) -> None:
    import boto3  # noqa: PLC0415

    s3 = boto3.client("s3")
    prefix = f"models/{version}"
    print(f"Uploading {model_dir}/ → s3://{bucket}/{prefix}/…")
    for filename in sorted(os.listdir(model_dir)):
        local_path = os.path.join(model_dir, filename)
        if os.path.isfile(local_path):
            key = f"{prefix}/{filename}"
            s3.upload_file(local_path, bucket, key)
            print(f"  uploaded {key}")
    print("Upload complete.")


if __name__ == "__main__":
    main()

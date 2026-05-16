from __future__ import annotations

import argparse
import json
import os

from ml.pipeline import PipelineConfig, build_pipeline
from shared.logging import get_logger, setup_logging

logger = get_logger(__name__)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Trigger SageMaker Pipeline execution")
    parser.add_argument("--config", default=None, help="Path to JSON config file")
    parser.add_argument("--pipeline-name", default=None)
    parser.add_argument("--role-arn", default=os.environ.get("SAGEMAKER_ROLE_ARN", ""))
    parser.add_argument("--bucket", default=os.environ.get("SAGEMAKER_BUCKET", ""))
    parser.add_argument("--region", default=os.environ.get("AWS_REGION", "us-east-1"))
    parser.add_argument("--ticker", default="PETR4.SA")
    parser.add_argument("--start-date", default="2015-01-01")
    parser.add_argument("--end-date", default="2024-12-31")
    parser.add_argument("--mape-threshold", type=float, default=10.0)
    parser.add_argument("--wait", action="store_true", help="Wait for pipeline completion")
    return parser.parse_args()


def main() -> None:
    setup_logging()
    args = parse_args()

    cfg_dict: dict[str, object] = {}
    if args.config:
        with open(args.config) as f:
            cfg_dict = json.load(f)

    if args.pipeline_name:
        cfg_dict["pipeline_name"] = args.pipeline_name
    if args.role_arn:
        cfg_dict["role_arn"] = args.role_arn
    if args.bucket:
        cfg_dict["bucket"] = args.bucket
    cfg_dict.setdefault("region", args.region)
    cfg_dict.setdefault("ticker", args.ticker)
    cfg_dict.setdefault("start_date", args.start_date)
    cfg_dict.setdefault("end_date", args.end_date)
    cfg_dict.setdefault("mape_threshold", args.mape_threshold)

    cfg = PipelineConfig.from_dict(cfg_dict)
    logger.info("Building pipeline: %s", cfg.pipeline_name)

    pipeline = build_pipeline(cfg)
    pipeline.upsert(role_arn=cfg.role_arn)
    logger.info("Pipeline upserted: %s", cfg.pipeline_name)

    execution = pipeline.start()
    logger.info("Execution started: %s", execution.arn)

    if args.wait:
        logger.info("Waiting for pipeline to complete...")
        execution.wait()
        logger.info("Pipeline execution finished")


if __name__ == "__main__":
    main()

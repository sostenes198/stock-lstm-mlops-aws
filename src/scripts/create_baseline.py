from __future__ import annotations

import argparse
import os
from typing import Any

import boto3

from shared.logging import get_logger, setup_logging

logger = get_logger(__name__)


def build_monitor(role_arn: str, instance_type: str, region: str) -> Any:
    import sagemaker
    from sagemaker.model_monitor import DefaultModelMonitor

    boto_session = boto3.Session(region_name=region)
    sagemaker_session = sagemaker.Session(boto_session=boto_session)
    return DefaultModelMonitor(
        role=role_arn,
        instance_count=1,
        instance_type=instance_type,
        volume_size_in_gb=20,
        max_runtime_in_seconds=3600,
        sagemaker_session=sagemaker_session,
    )


def create_baseline(
    monitor: Any,
    baseline_uri: str,
    output_uri: str,
    job_name: str,
    wait: bool = True,
) -> None:
    from sagemaker.model_monitor.dataset_format import DatasetFormat

    monitor.suggest_baseline(
        baseline_dataset=baseline_uri,
        dataset_format=DatasetFormat.csv(header=True),
        output_s3_uri=output_uri,
        job_name=job_name,
        wait=wait,
        logs=False,
    )
    logger.info("Baseline job submitted: %s", job_name)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Create SageMaker Model Monitor baseline")
    parser.add_argument("--role-arn", default=os.environ.get("SAGEMAKER_ROLE_ARN", ""))
    parser.add_argument("--baseline-uri", default=os.environ.get("BASELINE_DATA_URI", ""))
    parser.add_argument("--output-uri", default=os.environ.get("MONITOR_OUTPUT_URI", ""))
    parser.add_argument(
        "--job-name", default=os.environ.get("BASELINE_JOB_NAME", "challenge-4-baseline")
    )
    parser.add_argument("--instance-type", default="ml.m5.xlarge")
    parser.add_argument("--region", default=os.environ.get("AWS_REGION", "us-east-1"))
    parser.add_argument("--no-wait", action="store_true", help="Submit job without waiting")
    return parser.parse_args()


def main() -> None:
    setup_logging()
    args = parse_args()
    monitor = build_monitor(
        role_arn=args.role_arn,
        instance_type=args.instance_type,
        region=args.region,
    )
    create_baseline(
        monitor=monitor,
        baseline_uri=args.baseline_uri,
        output_uri=args.output_uri,
        job_name=args.job_name,
        wait=not args.no_wait,
    )


if __name__ == "__main__":
    main()

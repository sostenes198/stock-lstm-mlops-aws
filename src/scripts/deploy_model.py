from __future__ import annotations

import argparse
import os
import time
from typing import Any

import boto3
import botocore.exceptions

from shared.logging import get_logger, setup_logging

logger = get_logger(__name__)


def get_latest_pending_package(sm_client: Any, model_package_group: str) -> str:
    response = sm_client.list_model_packages(
        ModelPackageGroupName=model_package_group,
        ModelApprovalStatus="PendingManualApproval",
        SortBy="CreationTime",
        SortOrder="Descending",
    )
    packages = response.get("ModelPackageSummaryList", [])
    if not packages:
        raise ValueError(f"No pending packages found in group: {model_package_group}")
    return str(packages[0]["ModelPackageArn"])


def approve_package(sm_client: Any, package_arn: str) -> None:
    sm_client.update_model_package(
        ModelPackageArn=package_arn,
        ModelApprovalStatus="Approved",
    )
    logger.info("Approved model package: %s", package_arn)


def update_endpoint(
    sm_client: Any,
    endpoint_name: str,
    package_arn: str,
    role_arn: str,
    instance_type: str,
) -> None:
    ts = int(time.time())
    model_name = f"{endpoint_name}-model-{ts}"
    config_name = f"{endpoint_name}-config-{ts}"

    sm_client.create_model(
        ModelName=model_name,
        PrimaryContainer={"ModelPackageName": package_arn},
        ExecutionRoleArn=role_arn,
    )
    logger.info("Created SageMaker model: %s", model_name)

    sm_client.create_endpoint_config(
        EndpointConfigName=config_name,
        ProductionVariants=[
            {
                "VariantName": "primary",
                "ModelName": model_name,
                "InitialInstanceCount": 1,
                "InstanceType": instance_type,
                "InitialVariantWeight": 1,
            }
        ],
    )
    logger.info("Created endpoint config: %s", config_name)

    try:
        sm_client.describe_endpoint(EndpointName=endpoint_name)
        sm_client.update_endpoint(EndpointName=endpoint_name, EndpointConfigName=config_name)
        logger.info("Updated endpoint: %s", endpoint_name)
    except botocore.exceptions.ClientError:
        sm_client.create_endpoint(EndpointName=endpoint_name, EndpointConfigName=config_name)
        logger.info("Created endpoint: %s", endpoint_name)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Approve and deploy latest LSTM model package")
    parser.add_argument("--model-package-group", default=os.environ.get("MODEL_PACKAGE_GROUP", "challenge-4-lstm-models"))
    parser.add_argument("--endpoint-name", default=os.environ.get("SAGEMAKER_ENDPOINT_NAME", "challenge-4-endpoint"))
    parser.add_argument("--role-arn", default=os.environ.get("SAGEMAKER_ROLE_ARN", ""))
    parser.add_argument("--instance-type", default="ml.t2.medium")
    parser.add_argument("--region", default=os.environ.get("AWS_REGION", "us-east-1"))
    parser.add_argument("--skip-update", action="store_true", help="Only approve, do not update the endpoint")
    return parser.parse_args()


def main() -> None:
    setup_logging()
    args = parse_args()

    sm_client = boto3.client("sagemaker", region_name=args.region)

    package_arn = get_latest_pending_package(sm_client, args.model_package_group)
    logger.info("Found pending package: %s", package_arn)

    approve_package(sm_client, package_arn)

    if not args.skip_update:
        update_endpoint(
            sm_client=sm_client,
            endpoint_name=args.endpoint_name,
            package_arn=package_arn,
            role_arn=args.role_arn,
            instance_type=args.instance_type,
        )


if __name__ == "__main__":
    main()

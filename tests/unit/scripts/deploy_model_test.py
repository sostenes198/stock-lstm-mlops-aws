from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from botocore.exceptions import ClientError

from scripts.deploy_model import (
    approve_package,
    get_latest_pending_package,
    main,
    parse_args,
    update_endpoint,
)


class TestGetLatestPendingPackage:
    def test_returns_arn_of_first_package(self) -> None:
        sm = MagicMock()
        sm.list_model_packages.return_value = {
            "ModelPackageSummaryList": [
                {"ModelPackageArn": "arn:aws:sagemaker:us-east-1:123:model-package/grp/1"},
                {"ModelPackageArn": "arn:aws:sagemaker:us-east-1:123:model-package/grp/2"},
            ]
        }
        arn = get_latest_pending_package(sm, "challenge-4-lstm-models")
        assert arn == "arn:aws:sagemaker:us-east-1:123:model-package/grp/1"

    def test_raises_when_no_packages(self) -> None:
        sm = MagicMock()
        sm.list_model_packages.return_value = {"ModelPackageSummaryList": []}
        with pytest.raises(ValueError, match="No pending packages"):
            get_latest_pending_package(sm, "empty-group")

    def test_calls_with_correct_params(self) -> None:
        sm = MagicMock()
        sm.list_model_packages.return_value = {
            "ModelPackageSummaryList": [{"ModelPackageArn": "arn:x"}]
        }
        get_latest_pending_package(sm, "my-group")
        sm.list_model_packages.assert_called_once_with(
            ModelPackageGroupName="my-group",
            ModelApprovalStatus="PendingManualApproval",
            SortBy="CreationTime",
            SortOrder="Descending",
        )


class TestApprovePackage:
    def test_calls_update_model_package(self) -> None:
        sm = MagicMock()
        approve_package(sm, "arn:x")
        sm.update_model_package.assert_called_once_with(
            ModelPackageArn="arn:x",
            ModelApprovalStatus="Approved",
        )


class TestUpdateEndpoint:
    def test_updates_existing_endpoint(self) -> None:
        sm = MagicMock()
        sm.describe_endpoint.return_value = {"EndpointStatus": "InService"}

        update_endpoint(sm, "my-endpoint", "arn:pkg", "arn:role", "ml.t2.medium")

        sm.create_model.assert_called_once()
        sm.create_endpoint_config.assert_called_once()
        sm.update_endpoint.assert_called_once()
        sm.create_endpoint.assert_not_called()

    def test_creates_endpoint_when_not_found(self) -> None:
        sm = MagicMock()
        sm.describe_endpoint.side_effect = ClientError(
            {"Error": {"Code": "ValidationException", "Message": "Could not find endpoint"}},
            "DescribeEndpoint",
        )

        update_endpoint(sm, "new-endpoint", "arn:pkg", "arn:role", "ml.t2.medium")

        sm.create_endpoint.assert_called_once()
        sm.update_endpoint.assert_not_called()

    def test_model_name_contains_endpoint_name(self) -> None:
        sm = MagicMock()
        sm.describe_endpoint.return_value = {}
        update_endpoint(sm, "ep-name", "arn:pkg", "arn:role", "ml.t2.medium")
        model_name = sm.create_model.call_args[1]["ModelName"]
        assert "ep-name" in model_name


class TestParseArgs:
    def test_defaults_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("MODEL_PACKAGE_GROUP", "my-group")
        monkeypatch.setenv("SAGEMAKER_ENDPOINT_NAME", "my-endpoint")
        monkeypatch.setenv("SAGEMAKER_ROLE_ARN", "arn:role")
        monkeypatch.setenv("AWS_REGION", "eu-west-1")
        with patch("sys.argv", ["deploy_model.py"]):
            args = parse_args()
        assert args.model_package_group == "my-group"
        assert args.endpoint_name == "my-endpoint"
        assert args.region == "eu-west-1"

    def test_skip_update_defaults_false(self) -> None:
        with patch("sys.argv", ["deploy_model.py"]):
            args = parse_args()
        assert args.skip_update is False

    def test_skip_update_flag(self) -> None:
        with patch("sys.argv", ["deploy_model.py", "--skip-update"]):
            args = parse_args()
        assert args.skip_update is True


class TestMain:
    def test_approves_and_updates_endpoint(self) -> None:
        mock_sm = MagicMock()
        mock_sm.list_model_packages.return_value = {
            "ModelPackageSummaryList": [{"ModelPackageArn": "arn:pkg/1"}]
        }
        mock_sm.describe_endpoint.return_value = {"EndpointStatus": "InService"}

        with patch("scripts.deploy_model.boto3") as mock_boto3:
            mock_boto3.client.return_value = mock_sm
            with patch("sys.argv", ["deploy_model.py"]):
                main()

        mock_sm.update_model_package.assert_called_once()
        mock_sm.update_endpoint.assert_called_once()

    def test_skip_update_skips_endpoint(self) -> None:
        mock_sm = MagicMock()
        mock_sm.list_model_packages.return_value = {
            "ModelPackageSummaryList": [{"ModelPackageArn": "arn:pkg/1"}]
        }

        with patch("scripts.deploy_model.boto3") as mock_boto3:
            mock_boto3.client.return_value = mock_sm
            with patch("sys.argv", ["deploy_model.py", "--skip-update"]):
                main()

        mock_sm.update_model_package.assert_called_once()
        mock_sm.update_endpoint.assert_not_called()
        mock_sm.create_endpoint.assert_not_called()

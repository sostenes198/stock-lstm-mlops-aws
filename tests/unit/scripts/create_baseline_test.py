from __future__ import annotations

import sys
from types import ModuleType
from unittest.mock import MagicMock, patch

import pytest


def _sagemaker_modules() -> dict[str, ModuleType]:
    sagemaker = ModuleType("sagemaker")
    mock_session_cls = MagicMock()
    sagemaker.Session = mock_session_cls

    monitor_pkg = ModuleType("sagemaker.model_monitor")
    mock_monitor_cls = MagicMock()
    monitor_pkg.DefaultModelMonitor = mock_monitor_cls

    fmt_pkg = ModuleType("sagemaker.model_monitor.dataset_format")
    mock_fmt = MagicMock()
    fmt_pkg.DatasetFormat = mock_fmt

    return {
        "sagemaker": sagemaker,
        "sagemaker.model_monitor": monitor_pkg,
        "sagemaker.model_monitor.dataset_format": fmt_pkg,
    }


class TestBuildMonitor:
    def test_returns_default_monitor_instance(self) -> None:
        mods = _sagemaker_modules()
        with patch.dict("sys.modules", mods):
            with patch("scripts.create_baseline.boto3") as mock_boto3:
                from scripts.create_baseline import build_monitor

                result = build_monitor("arn:role", "ml.m5.xlarge", "us-east-1")

        mock_monitor_cls = mods["sagemaker.model_monitor"].DefaultModelMonitor
        mock_monitor_cls.assert_called_once()
        assert result is mock_monitor_cls.return_value

    def test_creates_boto_session_with_region(self) -> None:
        mods = _sagemaker_modules()
        with patch.dict("sys.modules", mods):
            with patch("scripts.create_baseline.boto3") as mock_boto3:
                from scripts.create_baseline import build_monitor

                build_monitor("arn:role", "ml.m5.xlarge", "eu-west-1")

        mock_boto3.Session.assert_called_once_with(region_name="eu-west-1")

    def test_passes_role_and_instance_type(self) -> None:
        mods = _sagemaker_modules()
        with patch.dict("sys.modules", mods):
            with patch("scripts.create_baseline.boto3"):
                from scripts.create_baseline import build_monitor

                build_monitor("arn:my-role", "ml.c5.xlarge", "us-east-1")

        call_kwargs = mods["sagemaker.model_monitor"].DefaultModelMonitor.call_args[1]
        assert call_kwargs["role"] == "arn:my-role"
        assert call_kwargs["instance_type"] == "ml.c5.xlarge"


class TestCreateBaseline:
    def test_calls_suggest_baseline_with_correct_params(self) -> None:
        mods = _sagemaker_modules()
        with patch.dict("sys.modules", mods):
            from scripts.create_baseline import create_baseline

            monitor = MagicMock()
            create_baseline(
                monitor=monitor,
                baseline_uri="s3://bucket/data.csv",
                output_uri="s3://bucket/baseline",
                job_name="my-job",
                wait=True,
            )

        monitor.suggest_baseline.assert_called_once()
        kwargs = monitor.suggest_baseline.call_args[1]
        assert kwargs["baseline_dataset"] == "s3://bucket/data.csv"
        assert kwargs["output_s3_uri"] == "s3://bucket/baseline"
        assert kwargs["job_name"] == "my-job"
        assert kwargs["wait"] is True
        assert kwargs["logs"] is False

    def test_uses_dataset_format_csv(self) -> None:
        mods = _sagemaker_modules()
        with patch.dict("sys.modules", mods):
            from scripts.create_baseline import create_baseline

            monitor = MagicMock()
            create_baseline(monitor=monitor, baseline_uri="s3://b/d", output_uri="s3://b/o", job_name="j")

        mock_fmt = mods["sagemaker.model_monitor.dataset_format"].DatasetFormat
        mock_fmt.csv.assert_called_once_with(header=True)
        kwargs = monitor.suggest_baseline.call_args[1]
        assert kwargs["dataset_format"] is mock_fmt.csv.return_value

    def test_wait_false_passed_through(self) -> None:
        mods = _sagemaker_modules()
        with patch.dict("sys.modules", mods):
            from scripts.create_baseline import create_baseline

            monitor = MagicMock()
            create_baseline(
                monitor=monitor,
                baseline_uri="s3://b/d",
                output_uri="s3://b/o",
                job_name="j",
                wait=False,
            )

        assert monitor.suggest_baseline.call_args[1]["wait"] is False


class TestParseArgs:
    def test_defaults_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SAGEMAKER_ROLE_ARN", "arn:role")
        monkeypatch.setenv("BASELINE_DATA_URI", "s3://data/train.csv")
        monkeypatch.setenv("MONITOR_OUTPUT_URI", "s3://monitor/baseline")
        monkeypatch.setenv("BASELINE_JOB_NAME", "env-job")
        monkeypatch.setenv("AWS_REGION", "sa-east-1")
        with patch("sys.argv", ["create_baseline.py"]):
            from scripts.create_baseline import parse_args

            args = parse_args()
        assert args.role_arn == "arn:role"
        assert args.baseline_uri == "s3://data/train.csv"
        assert args.output_uri == "s3://monitor/baseline"
        assert args.job_name == "env-job"
        assert args.region == "sa-east-1"

    def test_no_wait_defaults_false(self) -> None:
        with patch("sys.argv", ["create_baseline.py"]):
            from scripts.create_baseline import parse_args

            args = parse_args()
        assert args.no_wait is False

    def test_no_wait_flag(self) -> None:
        with patch("sys.argv", ["create_baseline.py", "--no-wait"]):
            from scripts.create_baseline import parse_args

            args = parse_args()
        assert args.no_wait is True


class TestMain:
    def test_creates_monitor_and_submits_baseline(self) -> None:
        mods = _sagemaker_modules()
        with patch.dict("sys.modules", mods):
            with patch("scripts.create_baseline.boto3") as mock_boto3:
                with patch("sys.argv", ["create_baseline.py"]):
                    from scripts.create_baseline import main

                    main()

        mock_monitor_cls = mods["sagemaker.model_monitor"].DefaultModelMonitor
        monitor_instance = mock_monitor_cls.return_value
        monitor_instance.suggest_baseline.assert_called_once()

    def test_no_wait_passes_wait_false_to_baseline(self) -> None:
        mods = _sagemaker_modules()
        with patch.dict("sys.modules", mods):
            with patch("scripts.create_baseline.boto3"):
                with patch("sys.argv", ["create_baseline.py", "--no-wait"]):
                    from scripts.create_baseline import main

                    main()

        monitor_instance = mods["sagemaker.model_monitor"].DefaultModelMonitor.return_value
        assert monitor_instance.suggest_baseline.call_args[1]["wait"] is False

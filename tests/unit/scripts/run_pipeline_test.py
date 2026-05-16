from __future__ import annotations

import json
import os
import tempfile
from unittest.mock import MagicMock, patch

import pytest

from scripts.run_pipeline import main, parse_args


class TestParseArgs:
    def test_defaults_from_env(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("SAGEMAKER_ROLE_ARN", "arn:aws:iam::123:role/MyRole")
        monkeypatch.setenv("SAGEMAKER_BUCKET", "my-bucket")
        monkeypatch.setenv("AWS_REGION", "eu-west-1")
        with patch("sys.argv", ["run_pipeline.py"]):
            args = parse_args()
        assert args.role_arn == "arn:aws:iam::123:role/MyRole"
        assert args.bucket == "my-bucket"
        assert args.region == "eu-west-1"

    def test_default_ticker_and_dates(self) -> None:
        with patch("sys.argv", ["run_pipeline.py"]):
            args = parse_args()
        assert args.ticker == "PETR4.SA"
        assert args.start_date == "2015-01-01"
        assert args.end_date == "2024-12-31"
        assert args.mape_threshold == pytest.approx(10.0)

    def test_wait_flag_defaults_false(self) -> None:
        with patch("sys.argv", ["run_pipeline.py"]):
            args = parse_args()
        assert args.wait is False


class TestMain:
    def test_calls_build_pipeline_and_upsert(self, monkeypatch: pytest.MonkeyPatch) -> None:
        mock_pipeline = MagicMock()
        mock_execution = MagicMock()
        mock_pipeline.start.return_value = mock_execution
        mock_build = MagicMock(return_value=mock_pipeline)

        monkeypatch.setenv("SAGEMAKER_ROLE_ARN", "arn:aws:iam::123:role/TestRole")
        monkeypatch.setenv("SAGEMAKER_BUCKET", "test-bucket")

        with patch("scripts.run_pipeline.build_pipeline", mock_build):
            with patch("sys.argv", ["run_pipeline.py"]):
                main()

        mock_build.assert_called_once()
        mock_pipeline.upsert.assert_called_once()
        mock_pipeline.start.assert_called_once()

    def test_loads_config_from_file(self, monkeypatch: pytest.MonkeyPatch) -> None:
        mock_pipeline = MagicMock()
        mock_execution = MagicMock()
        mock_pipeline.start.return_value = mock_execution
        mock_build = MagicMock(return_value=mock_pipeline)

        config = {"pipeline_name": "from-file-pipeline", "ticker": "VALE3.SA"}

        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(config, f)
            config_path = f.name

        try:
            with patch("scripts.run_pipeline.build_pipeline", mock_build):
                with patch("sys.argv", ["run_pipeline.py", "--config", config_path]):
                    main()

            cfg_used = mock_build.call_args[0][0]
            assert cfg_used.pipeline_name == "from-file-pipeline"
            assert cfg_used.ticker == "VALE3.SA"
        finally:
            os.unlink(config_path)

    def test_waits_when_flag_set(self, monkeypatch: pytest.MonkeyPatch) -> None:
        mock_pipeline = MagicMock()
        mock_execution = MagicMock()
        mock_pipeline.start.return_value = mock_execution
        mock_build = MagicMock(return_value=mock_pipeline)

        monkeypatch.setenv("SAGEMAKER_ROLE_ARN", "arn:aws:iam::123:role/R")
        monkeypatch.setenv("SAGEMAKER_BUCKET", "b")

        with patch("scripts.run_pipeline.build_pipeline", mock_build):
            with patch("sys.argv", ["run_pipeline.py", "--wait"]):
                main()

        mock_execution.wait.assert_called_once()

    def test_no_wait_by_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        mock_pipeline = MagicMock()
        mock_execution = MagicMock()
        mock_pipeline.start.return_value = mock_execution
        mock_build = MagicMock(return_value=mock_pipeline)

        monkeypatch.setenv("SAGEMAKER_ROLE_ARN", "arn:aws:iam::123:role/R")
        monkeypatch.setenv("SAGEMAKER_BUCKET", "b")

        with patch("scripts.run_pipeline.build_pipeline", mock_build):
            with patch("sys.argv", ["run_pipeline.py"]):
                main()

        mock_execution.wait.assert_not_called()

    def test_pipeline_name_arg_overrides_config(self, monkeypatch: pytest.MonkeyPatch) -> None:
        mock_pipeline = MagicMock()
        mock_execution = MagicMock()
        mock_pipeline.start.return_value = mock_execution
        mock_build = MagicMock(return_value=mock_pipeline)

        monkeypatch.setenv("SAGEMAKER_ROLE_ARN", "arn:aws:iam::123:role/R")
        monkeypatch.setenv("SAGEMAKER_BUCKET", "b")

        with patch("scripts.run_pipeline.build_pipeline", mock_build):
            with patch("sys.argv", ["run_pipeline.py", "--pipeline-name", "my-override-pipeline"]):
                main()

        cfg_used = mock_build.call_args[0][0]
        assert cfg_used.pipeline_name == "my-override-pipeline"

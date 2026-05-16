from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from ml.pipeline import PipelineConfig, _make_boto_session, build_pipeline


class TestPipelineConfig:
    def test_default_values(self) -> None:
        cfg = PipelineConfig()
        assert cfg.pipeline_name == "challenge-4-lstm-pipeline"
        assert cfg.region == "us-east-1"
        assert cfg.lookback == 60
        assert cfg.horizon == 1
        assert cfg.mape_threshold == pytest.approx(10.0)
        assert cfg.model_package_group == "challenge-4-lstm-models"

    def test_from_dict_parses_all_fields(self) -> None:
        d = {
            "pipeline_name": "my-pipeline",
            "role_arn": "arn:aws:iam::123:role/MyRole",
            "bucket": "my-bucket",
            "region": "eu-west-1",
            "ticker": "AAPL",
            "start_date": "2020-01-01",
            "end_date": "2023-12-31",
            "lookback": 30,
            "horizon": 5,
            "mape_threshold": 5.0,
            "model_package_group": "my-models",
            "instance_type_processing": "ml.m5.large",
            "instance_type_training": "ml.p3.2xlarge",
            "hyperparameters": {"units": 128, "epochs": 20},
        }
        cfg = PipelineConfig.from_dict(d)
        assert cfg.pipeline_name == "my-pipeline"
        assert cfg.role_arn == "arn:aws:iam::123:role/MyRole"
        assert cfg.bucket == "my-bucket"
        assert cfg.region == "eu-west-1"
        assert cfg.ticker == "AAPL"
        assert cfg.start_date == "2020-01-01"
        assert cfg.end_date == "2023-12-31"
        assert cfg.lookback == 30
        assert cfg.horizon == 5
        assert cfg.mape_threshold == pytest.approx(5.0)
        assert cfg.hyperparameters == {"units": "128", "epochs": "20"}

    def test_from_dict_uses_defaults_for_missing_keys(self) -> None:
        cfg = PipelineConfig.from_dict({})
        assert cfg.pipeline_name == "challenge-4-lstm-pipeline"
        assert cfg.ticker == "PETR4.SA"
        assert cfg.lookback == 60

    def test_from_dict_converts_hyperparameters_to_strings(self) -> None:
        cfg = PipelineConfig.from_dict({"hyperparameters": {"units": 64, "dropout": 0.2}})
        assert cfg.hyperparameters["units"] == "64"
        assert cfg.hyperparameters["dropout"] == "0.2"

    def test_from_dict_empty_hyperparameters_by_default(self) -> None:
        cfg = PipelineConfig.from_dict({})
        assert cfg.hyperparameters == {}


class TestMakeBotoSession:
    def test_returns_boto3_session(self) -> None:
        mock_session = MagicMock()
        mock_boto3 = MagicMock()
        mock_boto3.Session.return_value = mock_session

        with patch.dict("sys.modules", {"boto3": mock_boto3}):
            result = _make_boto_session("eu-west-1")

        mock_boto3.Session.assert_called_once_with(region_name="eu-west-1")
        assert result is mock_session


class TestBuildPipeline:
    def _make_cfg(self) -> PipelineConfig:
        return PipelineConfig(
            pipeline_name="test-pipeline",
            role_arn="arn:aws:iam::123:role/TestRole",
            bucket="test-bucket",
            region="us-east-1",
            ticker="AAPL",
            start_date="2023-01-01",
            end_date="2023-12-31",
            lookback=10,
            horizon=1,
        )

    def _make_sagemaker_mock(self) -> MagicMock:
        mock_sm = MagicMock()
        mock_pipeline = MagicMock()
        mock_sm.workflow.pipeline.Pipeline.return_value = mock_pipeline
        return mock_sm

    def test_returns_pipeline_object(self) -> None:
        cfg = self._make_cfg()
        mock_sm = self._make_sagemaker_mock()
        mock_boto3 = MagicMock()

        with patch.dict("sys.modules", {
            "sagemaker": mock_sm,
            "sagemaker.session": mock_sm.session,
            "sagemaker.inputs": mock_sm.inputs,
            "sagemaker.model_metrics": mock_sm.model_metrics,
            "sagemaker.processing": mock_sm.processing,
            "sagemaker.sklearn": mock_sm.sklearn,
            "sagemaker.sklearn.processing": mock_sm.sklearn.processing,
            "sagemaker.tensorflow": mock_sm.tensorflow,
            "sagemaker.workflow": mock_sm.workflow,
            "sagemaker.workflow.pipeline_context": mock_sm.workflow.pipeline_context,
            "sagemaker.workflow.condition_step": mock_sm.workflow.condition_step,
            "sagemaker.workflow.conditions": mock_sm.workflow.conditions,
            "sagemaker.workflow.functions": mock_sm.workflow.functions,
            "sagemaker.workflow.model_step": mock_sm.workflow.model_step,
            "sagemaker.workflow.pipeline": mock_sm.workflow.pipeline,
            "sagemaker.workflow.properties": mock_sm.workflow.properties,
            "sagemaker.workflow.steps": mock_sm.workflow.steps,
            "boto3": mock_boto3,
        }):
            result = build_pipeline(cfg)

        assert result is mock_sm.workflow.pipeline.Pipeline.return_value

    def test_pipeline_name_matches_config(self) -> None:
        cfg = self._make_cfg()
        mock_sm = self._make_sagemaker_mock()
        mock_boto3 = MagicMock()

        modules = {
            "sagemaker": mock_sm,
            "sagemaker.session": MagicMock(),
            "sagemaker.inputs": MagicMock(),
            "sagemaker.model_metrics": MagicMock(),
            "sagemaker.processing": MagicMock(),
            "sagemaker.sklearn": MagicMock(),
            "sagemaker.sklearn.processing": MagicMock(),
            "sagemaker.tensorflow": MagicMock(),
            "sagemaker.workflow": MagicMock(),
            "sagemaker.workflow.pipeline_context": MagicMock(),
            "sagemaker.workflow.condition_step": MagicMock(),
            "sagemaker.workflow.conditions": MagicMock(),
            "sagemaker.workflow.functions": MagicMock(),
            "sagemaker.workflow.model_step": MagicMock(),
            "sagemaker.workflow.pipeline": mock_sm.workflow.pipeline,
            "sagemaker.workflow.properties": MagicMock(),
            "sagemaker.workflow.steps": MagicMock(),
            "boto3": mock_boto3,
        }

        with patch.dict("sys.modules", modules):
            build_pipeline(cfg)

        _, kwargs = mock_sm.workflow.pipeline.Pipeline.call_args
        assert kwargs["name"] == "test-pipeline"

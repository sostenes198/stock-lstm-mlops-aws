from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class PipelineConfig:
    pipeline_name: str = "challenge-4-lstm-pipeline"
    role_arn: str = ""
    bucket: str = ""
    region: str = "us-east-1"
    ticker: str = "PETR4.SA"
    start_date: str = "2015-01-01"
    end_date: str = "2024-12-31"
    lookback: int = 60
    horizon: int = 1
    mape_threshold: float = 10.0
    model_package_group: str = "challenge-4-lstm-models"
    instance_type_processing: str = "ml.t3.medium"
    instance_type_training: str = "ml.m5.large"
    hyperparameters: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> PipelineConfig:
        hp = {k: str(v) for k, v in d.get("hyperparameters", {}).items()}
        return cls(
            pipeline_name=str(d.get("pipeline_name", cls.pipeline_name)),
            role_arn=str(d.get("role_arn", "")),
            bucket=str(d.get("bucket", "")),
            region=str(d.get("region", cls.region)),
            ticker=str(d.get("ticker", cls.ticker)),
            start_date=str(d.get("start_date", cls.start_date)),
            end_date=str(d.get("end_date", cls.end_date)),
            lookback=int(d.get("lookback", cls.lookback)),
            horizon=int(d.get("horizon", cls.horizon)),
            mape_threshold=float(d.get("mape_threshold", cls.mape_threshold)),
            model_package_group=str(d.get("model_package_group", cls.model_package_group)),
            instance_type_processing=str(d.get("instance_type_processing", cls.instance_type_processing)),
            instance_type_training=str(d.get("instance_type_training", cls.instance_type_training)),
            hyperparameters=hp,
        )


def build_pipeline(cfg: PipelineConfig) -> Any:
    import sagemaker
    import sagemaker.workflow.pipeline_context as _ctx
    from sagemaker.inputs import TrainingInput
    from sagemaker.model_metrics import MetricsSource, ModelMetrics
    from sagemaker.processing import ProcessingInput, ProcessingOutput
    from sagemaker.sklearn.processing import SKLearnProcessor
    from sagemaker.tensorflow import TensorFlow
    from sagemaker.workflow.condition_step import ConditionStep
    from sagemaker.workflow.conditions import ConditionLessThanOrEqualTo
    from sagemaker.workflow.functions import JsonGet
    from sagemaker.workflow.model_step import ModelStep
    from sagemaker.workflow.pipeline import Pipeline
    from sagemaker.workflow.properties import PropertyFile
    from sagemaker.workflow.steps import ProcessingStep, TrainingStep

    session = sagemaker.Session(boto_session=_make_boto_session(cfg.region))
    base_uri = f"s3://{cfg.bucket}/challenge-4"

    # ── Preprocess ────────────────────────────────────────────────────────────
    sklearn_processor = SKLearnProcessor(
        framework_version="1.2-1",
        role=cfg.role_arn,
        instance_type=cfg.instance_type_processing,
        instance_count=1,
        sagemaker_session=session,
    )
    preprocess_step = ProcessingStep(
        name="Preprocess",
        processor=sklearn_processor,
        outputs=[
            ProcessingOutput(
                output_name="data",
                source="/opt/ml/processing/output",
                destination=f"{base_uri}/data",
            )
        ],
        code="src/ml/preprocess.py",
        job_arguments=[
            "--ticker", cfg.ticker,
            "--start", cfg.start_date,
            "--end", cfg.end_date,
            "--lookback", str(cfg.lookback),
            "--horizon", str(cfg.horizon),
            "--output-dir", "/opt/ml/processing/output",
        ],
    )

    # ── Train ─────────────────────────────────────────────────────────────────
    hp: dict[str, str] = {
        "lookback": str(cfg.lookback),
        "horizon": str(cfg.horizon),
        **cfg.hyperparameters,
    }
    tensorflow_estimator = TensorFlow(
        entry_point="train.py",
        source_dir="src/ml",
        role=cfg.role_arn,
        instance_count=1,
        instance_type=cfg.instance_type_training,
        framework_version="2.13",
        py_version="py310",
        hyperparameters=hp,
        output_path=f"{base_uri}/model",
        sagemaker_session=session,
    )
    train_step = TrainingStep(
        name="TrainLSTM",
        estimator=tensorflow_estimator,
        inputs={
            "train": TrainingInput(
                s3_data=preprocess_step.properties.ProcessingOutputConfig.Outputs["data"].S3Output.S3Uri,
            )
        },
    )

    # ── Evaluate ─────────────────────────────────────────────────────────────
    eval_processor = SKLearnProcessor(
        framework_version="1.2-1",
        role=cfg.role_arn,
        instance_type=cfg.instance_type_processing,
        instance_count=1,
        sagemaker_session=session,
    )
    evaluation_report = PropertyFile(
        name="EvaluationReport",
        output_name="evaluation",
        path="evaluation.json",
    )
    evaluate_step = ProcessingStep(
        name="Evaluate",
        processor=eval_processor,
        inputs=[
            ProcessingInput(
                source=train_step.properties.ModelArtifacts.S3ModelArtifacts,
                destination="/opt/ml/processing/model",
            ),
            ProcessingInput(
                source=preprocess_step.properties.ProcessingOutputConfig.Outputs["data"].S3Output.S3Uri,
                destination="/opt/ml/processing/input",
            ),
        ],
        outputs=[
            ProcessingOutput(
                output_name="evaluation",
                source="/opt/ml/processing/evaluation",
                destination=f"{base_uri}/evaluation",
            )
        ],
        code="src/ml/evaluate.py",
        property_files=[evaluation_report],
    )

    # ── Register ──────────────────────────────────────────────────────────────
    model_metrics = ModelMetrics(
        model_statistics=MetricsSource(
            s3_uri=f"{base_uri}/evaluation/evaluation.json",
            content_type="application/json",
        )
    )
    from sagemaker.tensorflow import TensorFlowModel

    tf_model = TensorFlowModel(
        model_data=train_step.properties.ModelArtifacts.S3ModelArtifacts,
        role=cfg.role_arn,
        framework_version="2.13",
        sagemaker_session=session,
    )
    register_step = ModelStep(
        name="RegisterModel",
        step_args=tf_model.register(
            content_types=["application/json"],
            response_types=["application/json"],
            inference_instances=["ml.t2.medium"],
            transform_instances=["ml.m5.large"],
            model_package_group_name=cfg.model_package_group,
            approval_status="PendingManualApproval",
            model_metrics=model_metrics,
        ),
    )

    # ── Condition ─────────────────────────────────────────────────────────────
    mape_condition = ConditionLessThanOrEqualTo(
        left=JsonGet(  # type: ignore[arg-type]
            step_name=evaluate_step.name,
            property_file=evaluation_report,
            json_path="metrics.mape",
        ),
        right=cfg.mape_threshold,
    )
    condition_step = ConditionStep(
        name="CheckMetrics",
        conditions=[mape_condition],
        if_steps=[register_step],
        else_steps=[],
    )

    return Pipeline(
        name=cfg.pipeline_name,
        steps=[preprocess_step, train_step, evaluate_step, condition_step],
        sagemaker_session=session,
    )


def _make_boto_session(region: str) -> Any:
    import boto3

    return boto3.Session(region_name=region)

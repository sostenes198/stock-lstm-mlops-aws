# Stock Price Forecasting with LSTM — End-to-End MLOps on AWS

[![CI](https://github.com/sostenes198/stock-lstm-mlops-aws/actions/workflows/ci.yml/badge.svg)](https://github.com/sostenes198/stock-lstm-mlops-aws/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC)
![AWS](https://img.shields.io/badge/AWS-ECS%20Fargate-FF9900)

An end-to-end MLOps pipeline that forecasts the next-day closing price of **PETR4.SA** with a stacked LSTM
(60-day window) and serves it through a **FastAPI** service on **ECS Fargate** behind an ALB. The whole stack is
described with modular **Terraform**, deployed by **GitHub Actions using OIDC** (no static AWS keys), and monitored
with **CloudWatch** dashboards, alarms and SNS notifications.

> **The goal of this project is the engineering around the model** (reproducible training, model versioning on S3,
> infrastructure as code, CI/CD, observability) and an honest evaluation, not a trading strategy.
> See [Results and limitations](#results-and-limitations).

Originally built as the Phase 4 challenge of the FIAP Pos-Tech in Machine Learning Engineering; it has been
extended and cleaned up since.

---

## Table of contents

1. [Results and limitations](#results-and-limitations)
2. [Architecture](#architecture)
3. [API](#api)
4. [Getting started](#getting-started)
5. [Training the model](#training-the-model)
6. [Deploying the infrastructure](#deploying-the-infrastructure)
7. [CI/CD](#cicd)
8. [Monitoring](#monitoring)
9. [Teardown](#teardown)
10. [Project structure](#project-structure)
11. [Roadmap](#roadmap)

---

## Results and limitations

Chronological 80/10/10 train/validation/test split of `PETR4.SA` daily closes (2015-01-01 to 2024-12-31,
dividend-adjusted, 242 test windows). Model hyperparameters: 2 LSTM layers x 64 units, dropout 0.2, 50 epochs.

Errors on the **original price scale (BRL)**, compared with a **naive persistence baseline** (tomorrow's close =
today's close):

| Model                        | MAE (BRL) | RMSE (BRL) | MAPE  |
|------------------------------|-----------|------------|-------|
| LSTM (this project)          | 0.646     | 0.805      | 2.36% |
| Naive persistence baseline   | 0.308     | 0.436      | 1.12% |

**The LSTM does not beat the naive baseline on this test set.** That is a common outcome for single-asset price
forecasting from past closes alone, and it is the reason the evaluation now reports the baseline next to every
model: a model only adds value if it beats a trivial forecast.

Metrics are produced by `poe ml_local_run` and stored in `models/v1/evaluation.json` (scaled and price-scale values,
for the model and the baseline). Results change slightly between runs (random weight initialisation).

Known limitations:

- Univariate input (close price only), a single ticker, no hyperparameter search.
- The scaler is fitted on the training range, so prices far outside it (recent dividend-adjusted closes can exceed the 2015-2024 maximum) are extrapolated by the network and become unreliable. Retrain on a recent window before using it.
- The `/predict` response is a single point estimate with no confidence interval.
- Prices come from `yfinance` (an unofficial Yahoo Finance client): availability and adjustments can change.
- Not financial advice. Forecasts should not be used for trading decisions.

---

## Architecture

```mermaid
flowchart LR
    GH[GitHub Actions<br/>OIDC, no static keys] -->|build and push image| ECR[(ECR)]
    GH -->|terraform plan/apply| TF[Terraform modules<br/>vpc, ecs, ecr, s3, iam, monitoring]
    TRAIN[Local training<br/>poe ml_local_run] -->|models/&lt;version&gt;/| S3[(S3 data bucket)]
    USER([Client]) --> ALB[ALB :80]
    ALB --> ECS[ECS Fargate<br/>FastAPI + gunicorn]
    ECR --> ECS
    ECS -->|loads model at startup| S3
    ECS -->|custom latency metric + logs| CW[CloudWatch<br/>dashboard and alarms]
    CW --> SNS[SNS e-mail alerts]
```

**Model version flow**

1. `ml-pipeline.yml` trains locally and uploads artifacts to `s3://{DATA_BUCKET}/models/{version}/`.
2. It updates the GitHub variable `MODEL_VERSION` via `gh variable set`.
3. It dispatches `cd-infra.yml`, which runs Terraform with `TF_VAR_model_version={version}`.
4. Terraform updates the ECS task definition (`MODEL_VERSION` env var).
5. ECS restarts and loads the new model from S3 at startup.

**Provisioned resources**

| Resource    | Configuration                                       |
|-------------|-----------------------------------------------------|
| ECS Fargate | 1024 CPU / 2048 MB / 1 task                         |
| ALB         | HTTP 80 -> ECS 8080                                 |
| ECR         | API image repository                                |
| S3          | Trained models and data                             |
| VPC         | Public subnets, no NAT Gateway                      |
| IAM         | GitHub OIDC role + ECS task role                    |
| CloudWatch  | Dashboard, alarms and SNS topic                     |

---

## API

| Method | Path                   | Description                                         |
|--------|------------------------|-----------------------------------------------------|
| GET    | `/api/v1/health`       | Liveness check                                      |
| GET    | `/api/v1/health/model` | Readiness: whether the model was loaded             |
| POST   | `/api/v1/predict`      | Next-day close forecast from a 60-day price window  |

Interactive docs (Swagger UI) are served at `http://{ALB_DNS}/docs`, or `http://localhost:8080/docs` locally.

**`POST /api/v1/predict`**: fetches the price history with `yfinance`, builds the 60-day window and runs the LSTM.

```json
// request
{ "ticker": "PETR4.SA", "start_date": "2025-01-01", "end_date": "2026-05-16" }

// response
{ "ticker": "PETR4.SA", "predicted_close": 42.01, "prediction_date": "2026-05-17", "model_version": "v1" }
```

| Status | Meaning                                                    |
|--------|------------------------------------------------------------|
| 422    | Empty ticker, invalid dates or `end_date <= start_date`    |
| 404    | Ticker not found on yfinance                               |
| 422    | Not enough history for the 60-day window                   |
| 503    | Model unavailable (failed to load)                         |
| 500    | Inference failure                                          |

---

## Getting started

| Tool      | Minimum version |
|-----------|-----------------|
| Python    | 3.12            |
| Poetry    | 2.0             |
| Docker    | 24              |
| Terraform | 1.6             |
| AWS CLI   | 2               |

```bash
git clone https://github.com/sostenes198/stock-lstm-mlops-aws.git
cd stock-lstm-mlops-aws

poetry install --with dev,ml   # `ml` adds TensorFlow, yfinance, pandas, numpy
poetry run poe lint
poetry run poe typecheck
poetry run poe test_unit        # 176 unit tests, 100% coverage enforced
poetry run poe test_integration # 5 integration tests (FastAPI + mocks)
```

### Run the API locally

A trained sample model is versioned under `models/v1/` (`model.keras`, `scaler.joblib`, `evaluation.json`), so the API
runs right after cloning:

```bash
MODEL_BACKEND=local MODEL_VERSION=v1 PYTHONPATH=src poetry run python src/api/Main.py
# Swagger UI: http://localhost:8080/docs
```

### Available `poe` tasks

| Task                   | Description                                               |
|------------------------|-----------------------------------------------------------|
| `poe fmt`              | Format with Black                                         |
| `poe lint`             | Ruff                                                      |
| `poe typecheck`        | mypy (strict)                                             |
| `poe audit`            | pip-audit + deptry                                        |
| `poe test_unit`        | Unit tests with coverage (`fail_under=100`)               |
| `poe test_integration` | Integration tests                                         |
| `poe ml_local_run`     | preprocess -> train -> evaluate -> (optional) S3 upload   |

---

## Training the model

Training runs **locally** and publishes artifacts to S3.

```bash
poetry install --with ml
export AWS_PROFILE=<your-profile>   # PowerShell: $env:AWS_PROFILE = "<your-profile>"

poetry run poe ml_local_run -- \
  --version v1 \
  --ticker PETR4.SA \
  --start 2015-01-01 \
  --end 2024-12-31 \
  --epochs 50 \
  --bucket <DATA_BUCKET_NAME> \
  --upload
```

Steps:

1. **Preprocess**: yfinance -> min-max scaling -> 60-day windows -> chronological train/val/test split.
2. **Train**: stacked LSTM (Keras) -> `models/v1/model.keras` + `models/v1/scaler.joblib`.
3. **Evaluate**: MAE / RMSE / MAPE for the model **and the naive baseline**, on scaled and price scales ->
   `models/v1/evaluation.json`.
4. **Upload** (optional): `s3://{DATA_BUCKET}/models/v1/`.

To roll the new model out, either run the `ml-pipeline.yml` workflow, or force a new ECS deployment:

```bash
aws ecs update-service --cluster <ECS_CLUSTER> --service <ECS_SERVICE> --force-new-deployment --no-cli-pager
```

The full step-by-step deployment guide (in Portuguese) is in [`docs/guia-implantacao.md`](docs/guia-implantacao.md),
and the ML scripts are described in [`docs/documentacao-ml-scripts.md`](docs/documentacao-ml-scripts.md).

---

## Deploying the infrastructure

> Naming note: the AWS resource prefix (Terraform `project` variable) and the Terraform state key still use the
> original `challenge-4-deeplearning-ia` name. Changing them would rename the AWS resources of an existing
> deployment, so the repository was renamed without touching them.

### 1. Create the Terraform state bucket (once)

```bash
TF_STATE_BUCKET="stock-lstm-mlops-aws-tfstate-$(aws sts get-caller-identity --query Account --output text)"

aws s3api create-bucket --bucket "$TF_STATE_BUCKET" --region us-east-1
aws s3api put-bucket-versioning --bucket "$TF_STATE_BUCKET" --versioning-configuration Status=Enabled
```

### 2. Provision

```bash
cd infra/terraform/aws

terraform init \
  -backend-config="bucket=${TF_STATE_BUCKET}" \
  -backend-config="key=challenge-4-deeplearning-ia/terraform.tfstate" \
  -backend-config="region=us-east-1"

terraform apply \
  -var="aws_region=us-east-1" \
  -var="github_org=sostenes198" \
  -var="github_repo=stock-lstm-mlops-aws" \
  -var="model_version=v1" \
  -var="alarm_email=<your-email>"
```

### 3. Read the outputs

```bash
terraform output -raw alb_dns_name          # public API URL
terraform output -raw ecr_repository_url    # GitHub variable ECR_REPOSITORY_URL
terraform output -raw ecs_cluster_name      # GitHub variable ECS_CLUSTER
terraform output -raw ecs_service_name      # GitHub variable ECS_SERVICE
terraform output -raw github_oidc_role_arn  # GitHub secret OIDC_ROLE_ARN
terraform output -raw data_bucket_name      # GitHub variable DATA_BUCKET_NAME
```

---

## CI/CD

**Secrets:** `OIDC_ROLE_ARN`, `TF_BACKEND_BUCKET`, `TF_VAR_ALARM_EMAIL`.
**Variables:** `AWS_REGION`, `ECR_REPOSITORY_URL`, `ECS_CLUSTER`, `ECS_SERVICE`, `DATA_BUCKET_NAME`, `MODEL_VERSION`.

| Workflow          | Trigger                      | What it does                                                    |
|-------------------|------------------------------|-----------------------------------------------------------------|
| `ci.yml`          | Push / PR                    | lint -> type-check -> unit + integration tests -> docker build  |
| `cd-app.yml`      | Push to `main` (`src/**`)    | build -> push to ECR -> ECS force deployment                    |
| `cd-infra.yml`    | Push to `main` (`infra/**`)  | `terraform plan` -> `apply` (with `TF_VAR_model_version`)       |
| `ml-pipeline.yml` | Manual (`workflow_dispatch`) | train -> S3 -> update `MODEL_VERSION` -> dispatch infra deploy  |

---

## Monitoring

- **CloudWatch dashboard** with ECS and ALB metrics.
- **Alarms** (SNS e-mail): ECS CPU > 80%, ALB p99 latency > 5 s, ALB 5XX errors.
- **Logs** in CloudWatch Logs (`/ecs/<project>-<env>-api`, 7-day retention).
- **Custom metric:** `MetricsMiddleware` publishes per-request latency.

---

## Teardown

```bash
cd infra/terraform/aws

aws s3 rm "s3://$(terraform output -raw data_bucket_name)" --recursive   # empty the bucket first

terraform destroy \
  -var="aws_region=us-east-1" \
  -var="github_org=sostenes198" \
  -var="github_repo=stock-lstm-mlops-aws" \
  -var="model_version=v1" \
  -var="alarm_email=<your-email>"

aws s3 rm "s3://${TF_STATE_BUCKET}" --recursive
aws s3api delete-bucket --bucket "$TF_STATE_BUCKET"
```

---

## Project structure

```
stock-lstm-mlops-aws/
├── src/
│   ├── domain/         # Rich entities: Ticker, DateRange, StockPriceSeries, PricePrediction
│   ├── services/       # StockPredictionService: orchestrates yfinance + ModelClient
│   ├── integrations/   # YFinanceClient, ModelClient (loads from disk or S3)
│   ├── api/            # FastAPI: routes, schemas, errors, MetricsMiddleware, Main
│   ├── ml/             # preprocess, model, train, evaluate, inference, hyperparameters
│   ├── scripts/        # run_local_pipeline: local training + S3 upload
│   ├── shared/         # error hierarchy, logging, protocols
│   ├── settings.py     # pydantic-settings (MODEL_VERSION, MODEL_BACKEND, ...)
│   └── AppBuilder.py   # DI factory with lazy init, lifespan pre-warm and test overrides
├── tests/              # unit (176), integration (5), fakers and mocks
├── infra/
│   ├── dockerfile/     # multi-stage image, gunicorn 1 worker / 120 s timeout
│   └── terraform/aws/  # root module + vpc, ecs, ecr, s3, monitoring, iam modules
├── models/v1/          # sample trained artifacts (model.keras, scaler.joblib, evaluation.json)
├── docs/               # deployment guide (pt-BR) and ML scripts documentation
├── .github/workflows/  # ci, cd-app, cd-infra, ml-pipeline
├── pyproject.toml      # Poetry + poe tasks + mypy + ruff + pytest + coverage
└── script.sh           # local command dispatcher
```

---

## Roadmap

1. **Beat the baseline first:** richer features (technical indicators, volume), walk-forward validation and
   hyperparameter search, accepting only models that outperform persistence.
2. **Experiment tracking with MLflow** (hyperparameters, metrics, artifacts per run).
3. **Amazon SageMaker Pipelines / Model Registry / Model Monitor** instead of local training.
4. **Multi-step forecasts with prediction intervals** (Monte Carlo dropout or conformal prediction).
5. **Alternative signals:** news sentiment (FinBERT) and fundamentals.
6. **Continuous retraining** triggered by schedule, metric degradation or data drift, behind a quality gate.

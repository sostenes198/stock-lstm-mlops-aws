# Challenge 4 — Deep Learning IA

Previsão de preço de fechamento de ações via rede LSTM com arquitetura MLOps completa na AWS.  
**Pós-Tech FIAP — ML Engineering, Fase 4.**

---

## Sumário

1. [Arquitetura](#arquitetura)
2. [API — Endpoints](#api--endpoints)
3. [Pré-requisitos](#pré-requisitos)
4. [Setup local](#setup-local)
5. [Executando testes](#executando-testes)
6. [Deploy da infraestrutura (Terraform)](#deploy-da-infraestrutura-terraform)
7. [Treinando o modelo (SageMaker Pipeline)](#treinando-o-modelo-sagemaker-pipeline)
8. [Deploy do modelo no endpoint](#deploy-do-modelo-no-endpoint)
9. [Baseline do Model Monitor](#baseline-do-model-monitor)
10. [GitHub Actions — Configuração](#github-actions--configuração)
11. [Monitoramento](#monitoramento)
12. [Teardown](#teardown)
13. [Estrutura do projeto](#estrutura-do-projeto)

---

## Arquitetura

```
┌─────────────────────────────────────────────────────────────────────┐
│  GitHub Actions CI/CD (OIDC — sem credenciais estáticas)           │
│  ci.yml · cd-app.yml · cd-infra.yml · ml-pipeline.yml              │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
                    ┌───────────▼───────────┐
                    │  ALB (HTTPS / HTTP)   │
                    └───────────┬───────────┘
                                │
                    ┌───────────▼───────────┐
                    │  ECS Fargate          │
                    │  FastAPI + gunicorn   │  ← imagem ECR (sem TensorFlow)
                    │  MetricsMiddleware    │
                    └───────────┬───────────┘
                                │ InvokeEndpoint
                    ┌───────────▼───────────┐
                    │  SageMaker Endpoint   │  ← ml.t2.medium
                    │  TF/Keras LSTM        │
                    │  + MinMaxScaler       │
                    └───────────┬───────────┘
                                │ DataCapture
              ┌─────────────────▼──────────────────────┐
              │  S3 (datacapture)  →  Model Monitor    │
              │  S3 (monitor)      ←  baseline         │
              └─────────────────┬──────────────────────┘
                                │
                    ┌───────────▼───────────┐
                    │  CloudWatch           │
                    │  Dashboard + Alarmes  │──► SNS → e-mail
                    └───────────────────────┘
```

> Decisões de arquitetura detalhadas em [`docs/arquitetura.md`](docs/arquitetura.md).

---

## API — Endpoints

### `GET /api/v1/health`

Liveness check.

```json
{
  "status": "ok"
}
```

### `GET /api/v1/health/model`

Readiness — consulta status do SageMaker Endpoint.

```json
{
  "status": "InService"
}
```

### `POST /api/v1/predict`

Coleta histórico de preços via yfinance, monta janela de 60 dias e invoca o endpoint LSTM.

**Request:**

```json
{
  "ticker": "PETR4.SA",
  "start_date": "2023-01-01",
  "end_date": "2024-01-01"
}
```

**Response:**

```json
{
  "ticker": "PETR4.SA",
  "predicted_close": 38.74,
  "prediction_date": "2024-01-02",
  "model_version": "challenge-4-lstm-models/1"
}
```

**Erros:**
| Status | Situação |
|--------|----------|
| 422 | Ticker vazio, datas inválidas ou `end_date ≤ start_date` |
| 404 | Ticker não encontrado no yfinance |
| 422 | Histórico insuficiente para a janela de 60 dias |
| 503 | SageMaker Endpoint fora de serviço |
| 500 | Falha na inferência |

---

## Pré-requisitos

| Ferramenta | Versão mínima |
|------------|---------------|
| Python     | 3.12.10       |
| Poetry     | 2.0           |
| Docker     | 24            |
| Terraform  | 1.6           |
| AWS CLI    | 2             |
| Git        | qualquer      |

---

## Setup local

```bash
# 1. Clonar o repositório
git clone https://github.com/<org>/challenge-4-deeplearning-ia.git
cd challenge-4-deeplearning-ia

# 2. Instalar dependências de desenvolvimento
poetry install --with dev

# 3. Verificar toolchain
poetry run poe lint
poetry run poe typecheck
poetry run poe test_unit
poetry run poe test_integration
```

Para trabalhar também com o modelo LSTM ou a SageMaker Pipeline:

```bash
# Inclui TensorFlow, scikit-learn, yfinance, sagemaker SDK
poetry install --with dev,ml,pipeline
```

### Tasks disponíveis (`poe`)

| Task                   | Descrição                                       |
|------------------------|-------------------------------------------------|
| `poe fmt`              | Formata com Black                               |
| `poe lint`             | Ruff (linting)                                  |
| `poe typecheck`        | mypy                                            |
| `poe audit`            | pip-audit + deptry                              |
| `poe test_unit`        | Testes unitários com coverage (fail_under=100)  |
| `poe test_integration` | Testes de integração (FastAPI + mocks)          |
| `poe ml_pipeline_run`  | Dispara a SageMaker Pipeline                    |
| `poe ml_deploy_model`  | Aprova pacote no Registry e atualiza o Endpoint |
| `poe ml_baseline`      | Gera baseline do Model Monitor                  |

### Script dispatcher (`./script.sh`)

```bash
./script.sh help              # lista todos os alvos
./script.sh ci:all            # CI completo local (lint + typecheck + testes)
./script.sh infra:init        # terraform init
./script.sh infra:plan        # terraform plan
./script.sh infra:apply       # terraform apply
./script.sh infra:destroy     # terraform destroy (use após gravar vídeo)
./script.sh ml:pipeline:run   # dispara a pipeline de treino
./script.sh ml:deploy         # aprova + atualiza endpoint
./script.sh ml:baseline       # gera baseline do Model Monitor
```

---

## Deploy da infraestrutura (Terraform)

### 1. Criar o bucket de estado do Terraform (uma vez)

```bash
aws s3api create-bucket \
  --bucket <seu-bucket-tfstate> \
  --region us-east-1

aws s3api put-bucket-versioning \
  --bucket <seu-bucket-tfstate> \
  --versioning-configuration Status=Enabled
```

### 2. Provisionar

```bash
cd infra/terraform/aws

terraform init \
  -backend-config="bucket=<seu-bucket-tfstate>" \
  -backend-config="key=challenge-4-deeplearning-ia/terraform.tfstate" \
  -backend-config="region=us-east-1"

terraform plan \
  -var="github_org=<sua-org>" \
  -var="github_repo=challenge-4-deeplearning-ia" \
  -var="alarm_email=<seu-email>"

terraform apply -auto-approve \
  -var="github_org=<sua-org>" \
  -var="github_repo=challenge-4-deeplearning-ia" \
  -var="alarm_email=<seu-email>"
```

### 3. Capturar os outputs

```bash
terraform output -json
```

Os outputs relevantes:

| Output                     | Uso                                       |
|----------------------------|-------------------------------------------|
| `alb_dns_name`             | URL pública da API                        |
| `ecr_repository_url`       | Tag das imagens Docker                    |
| `ecs_cluster_name`         | GitHub Variable `ECS_CLUSTER`             |
| `ecs_service_name`         | GitHub Variable `ECS_SERVICE`             |
| `github_oidc_role_arn`     | GitHub Secret `OIDC_ROLE_ARN`             |
| `sagemaker_role_arn`       | GitHub Secret `SAGEMAKER_ROLE_ARN`        |
| `sagemaker_endpoint_name`  | GitHub Variable `SAGEMAKER_ENDPOINT_NAME` |
| `artifacts_bucket_name`    | GitHub Variable `S3_ARTIFACTS_BUCKET`     |
| `model_package_group_name` | GitHub Variable `MODEL_PACKAGE_GROUP`     |

---

## Treinando o modelo (SageMaker Pipeline)

```bash
# Requer: AWS credentials + poetry install --with pipeline
export SAGEMAKER_ROLE_ARN=$(cd infra/terraform/aws && terraform output -raw sagemaker_role_arn)
export S3_ARTIFACTS_BUCKET=$(cd infra/terraform/aws && terraform output -raw artifacts_bucket_name)
export MODEL_PACKAGE_GROUP=$(cd infra/terraform/aws && terraform output -raw model_package_group_name)
export AWS_REGION=us-east-1

poetry run poe ml_pipeline_run
```

A pipeline executa 5 etapas no SageMaker:

1. **Preprocess** — coleta dados do yfinance, normaliza e monta janelas de 60 dias
2. **TrainLSTM** — treina o modelo Keras, salva `model.keras` + `scaler.joblib`
3. **Evaluate** — calcula MAE, RMSE e MAPE no conjunto de teste
4. **CheckMetrics** — bloqueia o registro se MAPE > threshold
5. **RegisterModel** — registra o pacote no Model Registry com status `PendingManualApproval`

---

## Deploy do modelo no endpoint

```bash
export SAGEMAKER_ENDPOINT_NAME=$(cd infra/terraform/aws && terraform output -raw sagemaker_endpoint_name)
export MODEL_PACKAGE_GROUP=challenge-4-lstm-models

# Aprova o último pacote e cria/atualiza o endpoint
poetry run poe ml_deploy_model
```

Após o primeiro deploy, re-provisione o Terraform com `create_endpoint=true` para o Terraform
passar a gerenciar o endpoint:

```bash
terraform apply -auto-approve -var="create_endpoint=true"
```

---

## Baseline do Model Monitor

```bash
export SAGEMAKER_ROLE_ARN=<arn>
export BASELINE_DATA_URI=s3://<artifacts-bucket>/preprocess/train.csv
export MONITOR_OUTPUT_URI=s3://<monitor-bucket>/baseline
export AWS_REGION=us-east-1

poetry run poe ml_baseline
```

Após o baseline, habilite o `MonitoringSchedule`:

```bash
terraform apply -auto-approve -var="create_monitoring_schedule=true"
```

---

## GitHub Actions — Configuração

Após o `terraform apply`, configure no repositório GitHub:

### Secrets

| Nome                 | Valor                                        |
|----------------------|----------------------------------------------|
| `OIDC_ROLE_ARN`      | `terraform output -raw github_oidc_role_arn` |
| `SAGEMAKER_ROLE_ARN` | `terraform output -raw sagemaker_role_arn`   |
| `TF_BACKEND_BUCKET`  | nome do bucket de estado do Terraform        |
| `TF_VAR_ALARM_EMAIL` | e-mail para alarmes CloudWatch               |

### Variables

| Nome                      | Valor                                            |
|---------------------------|--------------------------------------------------|
| `AWS_REGION`              | `us-east-1`                                      |
| `ECR_REPOSITORY_URL`      | `terraform output -raw ecr_repository_url`       |
| `ECS_CLUSTER`             | `terraform output -raw ecs_cluster_name`         |
| `ECS_SERVICE`             | `terraform output -raw ecs_service_name`         |
| `SAGEMAKER_ENDPOINT_NAME` | `terraform output -raw sagemaker_endpoint_name`  |
| `MODEL_PACKAGE_GROUP`     | `terraform output -raw model_package_group_name` |
| `S3_ARTIFACTS_BUCKET`     | `terraform output -raw artifacts_bucket_name`    |

### Workflows

| Workflow          | Gatilho                    | O que faz                                |
|-------------------|----------------------------|------------------------------------------|
| `ci.yml`          | Push / PR                  | lint → typecheck → testes → docker build |
| `cd-app.yml`      | Push a `main` (`src/**`)   | build ECR → push → ECS force deploy      |
| `cd-infra.yml`    | Push a `main` (`infra/**`) | terraform plan → apply                   |
| `ml-pipeline.yml` | Manual / semanal           | SageMaker Pipeline run + deploy opcional |

---

## Monitoramento

- **Dashboard CloudWatch** — `<project>-<env>-dashboard` com métricas do Endpoint, ECS e ALB
- **Alarmes** — SageMaker 5XX, ECS CPU >80%, ALB p99 >5s → notificação via SNS/e-mail
- **Model Monitor** — schedule diário (`cron(0 0 ? * * *)`) compara capturas com o baseline; violações aparecem em
  CloudWatch

---

## Teardown

```bash
# Após gravar o vídeo de demonstração, destruir toda a infra para evitar custos
./script.sh infra:destroy

# Ou diretamente:
cd infra/terraform/aws
terraform destroy -auto-approve \
  -var="github_org=<sua-org>" \
  -var="github_repo=challenge-4-deeplearning-ia" \
  -var="alarm_email=<seu-email>"
```

> O bucket de tfstate e o ECR precisam estar vazios antes do destroy. Esvaziar manualmente via console ou AWS CLI.

---

## Estrutura do projeto

```
challenge-4-deeplearning-ia/
├── src/
│   ├── domain/              # Entidades ricas: Ticker, DateRange, StockPriceSeries, PricePrediction
│   ├── services/            # StockPredictionService — orquestra yfinance + SageMaker
│   ├── integrations/        # YFinanceClient, SageMakerEndpointClient
│   ├── api/                 # FastAPI: routes, schemas, errors, MetricsMiddleware, Main
│   ├── ml/                  # Scripts SageMaker: preprocess, train, evaluate, inference, pipeline
│   ├── scripts/             # run_pipeline, deploy_model, create_baseline
│   ├── shared/              # errors.py (hierarquia de exceções), logging.py
│   ├── settings.py          # pydantic-settings (env vars)
│   └── AppBuilder.py        # DI factory com lazy init + override_instances() para testes
├── tests/
│   ├── unit/                # 193 testes, 100% cobertura de branches
│   ├── integration/         # 5 testes end-to-end com mocks via ASGITransport
│   └── assets/              # Fakers e mocks reutilizáveis
├── infra/
│   ├── dockerfile/          # Imagem multi-stage — Poetry → runtime sem TensorFlow
│   └── terraform/aws/       # Root module + módulos: vpc, ecs, ecr, s3, sagemaker, monitoring, iam
├── docs/
│   ├── PLANO_EXECUCAO.md    # Plano detalhado das 8 fases
│   ├── arquitetura.md       # Decisões de arquitetura
│   └── roteiro-video.md     # Roteiro da demonstração em vídeo
├── .github/workflows/       # ci.yml, cd-app.yml, cd-infra.yml, ml-pipeline.yml
├── pyproject.toml           # Poetry + poe tasks + mypy + ruff + pytest + coverage
└── script.sh                # Dispatcher de comandos locais
```

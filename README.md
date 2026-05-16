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
6. [Treinando o modelo](#treinando-o-modelo)
7. [Deploy da infraestrutura (Terraform)](#deploy-da-infraestrutura-terraform)
8. [GitHub Actions — Configuração](#github-actions--configuração)
9. [Monitoramento](#monitoramento)
10. [Teardown](#teardown)
11. [Estrutura do projeto](#estrutura-do-projeto)

---

## Arquitetura

```
┌─────────────────────────────────────────────────────────────────────┐
│  GitHub Actions CI/CD (OIDC — sem credenciais estáticas)           │
│  ci.yml · cd-app.yml · cd-infra.yml · ml-pipeline.yml              │
└───────────────────────────────┬─────────────────────────────────────┘
                                │
                    ┌───────────▼───────────┐
                    │  ALB (HTTP)           │
                    └───────────┬───────────┘
                                │
                    ┌───────────▼───────────┐
                    │  ECS Fargate          │
                    │  FastAPI + gunicorn   │  ← imagem ECR
                    │  1 worker / 1024 CPU  │
                    │  2048 MB / timeout120s│
                    └───────────┬───────────┘
                                │ carrega modelo na inicialização
                    ┌───────────▼───────────┐
                    │  S3 (data bucket)     │
                    │  models/{version}/    │
                    │  model.keras          │
                    │  scaler.joblib        │
                    └───────────────────────┘

  Treino local ──► S3 ──► ml-pipeline.yml atualiza MODEL_VERSION ──► cd-infra.yml redeploya ECS

                    ┌───────────────────────┐
                    │  CloudWatch           │
                    │  Dashboard + Alarmes  │──► SNS → e-mail
                    └───────────────────────┘
```

**Fluxo de versão do modelo:**

1. `ml-pipeline.yml` treina localmente e faz upload para `s3://{DATA_BUCKET}/models/{version}/`
2. Atualiza a GitHub Variable `MODEL_VERSION` via `gh variable set`
3. Dispara `cd-infra.yml` que roda Terraform com `TF_VAR_model_version={version}`
4. Terraform atualiza o task definition do ECS com a nova env var `MODEL_VERSION`
5. ECS reinicia e carrega o novo modelo do S3 no startup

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

Readiness — verifica se o modelo foi carregado com sucesso.

```json
{
  "status": "Loaded"
}
```

### `POST /api/v1/predict`

Coleta histórico de preços via yfinance, monta janela de 60 dias e aplica o modelo LSTM.

**Request:**

```json
{
  "ticker": "PETR4.SA",
  "start_date": "2024-01-01",
  "end_date": "2026-05-16"
}
```

**Response:**

```json
{
  "ticker": "PETR4.SA",
  "predicted_close": 38.74,
  "prediction_date": "2024-01-02",
  "model_version": "v1"
}
```

**Erros:**

| Status | Situação                                                 |
|--------|----------------------------------------------------------|
| 422    | Ticker vazio, datas inválidas ou `end_date ≤ start_date` |
| 404    | Ticker não encontrado no yfinance                        |
| 422    | Histórico insuficiente para a janela de 60 dias          |
| 503    | Modelo não disponível (falha no carregamento)            |
| 500    | Falha na inferência                                      |

**Swagger UI:** `http://{ALB_DNS}/docs`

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
git clone https://github.com/Pos-Tech-Fiap-ML-Engineering/challenge-4-deeplearning-ia.git
cd challenge-4-deeplearning-ia

# 2. Instalar dependências de desenvolvimento
poetry install --with dev

# 3. Verificar toolchain
poetry run poe lint
poetry run poe typecheck
poetry run poe test_unit
poetry run poe test_integration
```

Para trabalhar com o modelo LSTM localmente:

```bash
# Inclui TensorFlow, scikit-learn, yfinance, joblib
poetry install --with dev,ml
```

### Rodar a API localmente (PyCharm/IDE)

Configure o run configuration com:

- **Script:** `src/api/Main.py`
- **Working directory:** raiz do projeto
- **Environment variables:**
  ```
  MODEL_BACKEND=local
  MODEL_VERSION=v1
  PYTHONPATH=src
  ```

O modelo deve existir em `models/v1/model.keras` e `models/v1/scaler.joblib`.  
Acesse: `http://localhost:8080/docs`

### Tasks disponíveis (`poe`)

| Task                   | Descrição                                                 |
|------------------------|-----------------------------------------------------------|
| `poe fmt`              | Formata com Black                                         |
| `poe lint`             | Ruff (linting)                                            |
| `poe typecheck`        | mypy strict                                               |
| `poe audit`            | pip-audit + deptry                                        |
| `poe test_unit`        | 172 testes unitários com coverage (fail_under=100)        |
| `poe test_integration` | 5 testes de integração (FastAPI + mocks)                  |
| `poe ml_local_run`     | Treina localmente: preprocess → train → evaluate → upload |

---

## Executando testes

```bash
poetry run poe test_unit

poetry run poe test_integration
```

---

## Treinando o modelo

O treinamento roda **localmente** e publica os artefatos no S3.

```bash
# Instalar dependências de ML
poetry install --with ml

# Configurar credenciais AWS
export AWS_PROFILE=challenge-4-deeplearning-ia   # Linux/macOS
# $env:AWS_PROFILE = "challenge-4-deeplearning-ia"  # Windows PowerShell

# Treinar e publicar
poetry run poe ml_local_run -- \
  --version v1 \
  --ticker PETR4.SA \
  --start 2015-01-01 \
  --end 2024-12-31 \
  --epochs 50 \
  --bucket <DATA_BUCKET_NAME> \
  --upload
```

O script executa sequencialmente:

1. **Preprocessing** — yfinance → normalização → janelas de 60 dias → split train/val/test
2. **Training** — LSTM Keras → `models/v1/model.keras` + `models/v1/scaler.joblib`
3. **Evaluation** — MAE, RMSE, MAPE → `models/v1/evaluation.json`
4. **Upload** → `s3://{DATA_BUCKET}/models/v1/`

Após o upload, force um novo deploy do ECS:

```bash
aws ecs update-service \
  --cluster <ECS_CLUSTER> \
  --service <ECS_SERVICE> \
  --force-new-deployment \
  --no-cli-pager
```

Ou use o **workflow `ml-pipeline.yml`** no GitHub Actions — ele faz tudo automaticamente.

---

## Deploy da infraestrutura (Terraform)

### 1. Criar o bucket de estado do Terraform (uma vez)

```bash
TF_STATE_BUCKET="challenge-4-deeplearning-ia-tfstate-$(aws sts get-caller-identity --query Account --output text)"

aws s3api create-bucket --bucket "$TF_STATE_BUCKET" --region us-east-1
aws s3api put-bucket-versioning --bucket "$TF_STATE_BUCKET" \
  --versioning-configuration Status=Enabled
```

### 2. Provisionar

```bash
cd infra/terraform/aws

terraform init \
  -backend-config="bucket=${TF_STATE_BUCKET}" \
  -backend-config="key=challenge-4-deeplearning-ia/terraform.tfstate" \
  -backend-config="region=us-east-1"

terraform apply \
  -var="aws_region=us-east-1" \
  -var="github_org=Pos-Tech-Fiap-ML-Engineering" \
  -var="github_repo=challenge-4-deeplearning-ia" \
  -var="model_version=v1" \
  -var="alarm_email=<seu-email>" \
  -auto-approve
```

### 3. Capturar os outputs

```bash
terraform output -raw alb_dns_name        # URL pública da API
terraform output -raw ecr_repository_url  # GitHub Variable ECR_REPOSITORY_URL
terraform output -raw ecs_cluster_name    # GitHub Variable ECS_CLUSTER
terraform output -raw ecs_service_name    # GitHub Variable ECS_SERVICE
terraform output -raw github_oidc_role_arn # GitHub Secret OIDC_ROLE_ARN
terraform output -raw data_bucket_name    # GitHub Variable DATA_BUCKET_NAME
```

### Recursos provisionados

| Recurso     | Configuração                                  |
|-------------|-----------------------------------------------|
| ECS Fargate | 1024 CPU / 2048 MB / 1 task                   |
| ALB         | HTTP 80 → ECS 8080                            |
| ECR         | Repositório da imagem da API                  |
| S3 (data)   | Modelos treinados + dados                     |
| VPC         | Subnets públicas, sem NAT Gateway             |
| IAM         | Role OIDC para GitHub Actions + task role ECS |
| CloudWatch  | Dashboard + alarmes + SNS                     |

---

## GitHub Actions — Configuração

### Secrets

| Nome                 | Valor                                        |
|----------------------|----------------------------------------------|
| `OIDC_ROLE_ARN`      | `terraform output -raw github_oidc_role_arn` |
| `TF_BACKEND_BUCKET`  | nome do bucket de estado do Terraform        |
| `TF_VAR_ALARM_EMAIL` | seu e-mail para alarmes CloudWatch           |

### Variables

| Nome                 | Valor                                                    |
|----------------------|----------------------------------------------------------|
| `AWS_REGION`         | `us-east-1`                                              |
| `ECR_REPOSITORY_URL` | `terraform output -raw ecr_repository_url`               |
| `ECS_CLUSTER`        | `terraform output -raw ecs_cluster_name`                 |
| `ECS_SERVICE`        | `terraform output -raw ecs_service_name`                 |
| `DATA_BUCKET_NAME`   | `terraform output -raw data_bucket_name`                 |
| `MODEL_VERSION`      | `v1` (atualizado automaticamente pelo `ml-pipeline.yml`) |

### Workflows

| Workflow          | Gatilho                      | O que faz                                                    |
|-------------------|------------------------------|--------------------------------------------------------------|
| `ci.yml`          | Push / PR                    | lint → typecheck → 172 testes → docker build                 |
| `cd-app.yml`      | Push a `main` (`src/**`)     | build ECR → push → ECS force deploy                          |
| `cd-infra.yml`    | Push a `main` (`infra/**`)   | terraform plan → apply (com `TF_VAR_model_version`)          |
| `ml-pipeline.yml` | Manual (`workflow_dispatch`) | treino local → S3 → atualiza `MODEL_VERSION` → dispara infra |

---

## Monitoramento

- **Dashboard CloudWatch** — `<project>-<env>-dashboard` com métricas do ECS e ALB
- **Alarmes** — ECS CPU >80%, ALB p99 >5s, ALB 5XX → notificação via SNS/e-mail
- **Logs** — CloudWatch Logs `/ecs/<project>-<env>-api` com retenção de 7 dias
- **Métricas customizadas** — `MetricsMiddleware` publica latência por request no CloudWatch

---

## Teardown

```bash
cd infra/terraform/aws

# Esvaziar S3 e ECR antes
aws s3 rm "s3://$(terraform output -raw data_bucket_name)" --recursive

terraform destroy -auto-approve \
  -var="aws_region=us-east-1" \
  -var="github_org=Pos-Tech-Fiap-ML-Engineering" \
  -var="github_repo=challenge-4-deeplearning-ia" \
  -var="model_version=v1" \
  -var="alarm_email=<seu-email>"

# Apagar bucket de tfstate
aws s3 rm "s3://${TF_STATE_BUCKET}" --recursive
aws s3api delete-bucket --bucket "$TF_STATE_BUCKET"
```

---

## Estrutura do projeto

```
challenge-4-deeplearning-ia/
├── src/
│   ├── domain/              # Entidades ricas: Ticker, DateRange, StockPriceSeries, PricePrediction
│   ├── services/            # StockPredictionService — orquestra yfinance + ModelClient
│   ├── integrations/        # YFinanceClient, ModelClient (carrega do disco ou S3)
│   ├── api/                 # FastAPI: routes, schemas, errors, MetricsMiddleware, Main
│   ├── ml/                  # preprocess, model, train, evaluate, inference, hyperparameters
│   ├── scripts/             # run_local_pipeline — treino local + upload S3
│   ├── shared/              # errors.py (hierarquia de exceções), logging.py, protocols.py
│   ├── settings.py          # pydantic-settings (MODEL_VERSION, MODEL_BACKEND, MODEL_BUCKET...)
│   └── AppBuilder.py        # DI factory com lazy init + lifespan pre-warm + override para testes
├── tests/
│   ├── unit/                # 172 testes, 100% cobertura de branches
│   ├── integration/         # 5 testes end-to-end com modelo mockado
│   └── assets/              # Fakers e mocks reutilizáveis
├── infra/
│   ├── dockerfile/          # Imagem multi-stage — gunicorn 1 worker / 120s timeout
│   └── terraform/aws/       # Root module + módulos: vpc, ecs, ecr, s3, monitoring, iam
├── models/                  # Artefatos locais (gitignored) — models/v1/model.keras etc.
├── docs/
│   ├── guia-implantacao.md  # Guia completo do zero ao ar
│   ├── roteiro-video.md     # Roteiro da demonstração em vídeo
│   └── PLANO_EXECUCAO.md    # Plano detalhado das fases de desenvolvimento
├── .github/workflows/       # ci.yml, cd-app.yml, cd-infra.yml, ml-pipeline.yml
├── pyproject.toml           # Poetry + poe tasks + mypy + ruff + pytest + coverage
└── script.sh                # Dispatcher de comandos locais
```

---

## Futuras Melhorias

### 1. Plataforma MLOps com Amazon SageMaker

Substituir o treinamento local pelo **SageMaker Pipelines**, adicionando etapas declarativas de pré-processamento,
treinamento, avaliação e registro de modelo. O **SageMaker Model Registry** centralizaria o versionamento, aprovação (
manual ou automatizada) e promoção entre ambientes (staging → production). O **SageMaker Model Monitor** detectaria data
drift e degradação de performance em produção, disparando alertas e retreinamentos automáticos via EventBridge.

### 2. Enriquecimento de Features — Notícias e Sentimento de Mercado

Integrar fontes de dados não-estruturados como feeds de notícias financeiras (Reuters, Bloomberg), redes sociais (
Twitter/X) e relatórios de analistas. Aplicar modelos de NLP (FinBERT, GPT) para extrair scores de sentimento por ticker
e utilizá-los como features adicionais na janela de entrada do LSTM — correlacionando eventos de mercado com movimentos
de preço.

### 3. Enriquecimento de Features — Dados Fundamentalistas

Incorporar indicadores de balanço patrimonial e demonstrativo de resultados (P/L, EV/EBITDA, ROE, dívida líquida,
crescimento de receita) obtidos via APIs como Fundamentus ou Economatica. Combinar análise técnica (RSI, MACD, Bollinger
Bands, volume ponderado) com análise fundamentalista para reduzir previsões contrárias a fundamentos da empresa.

### 4. Rastreamento de Experimentos com MLflow

Instrumentar o pipeline de treinamento com **MLflow Tracking** para registrar automaticamente hiperparâmetros,
métricas (MAE, RMSE, MAPE) e artefatos de cada run. Isso permitiria comparar experimentos sistematicamente, reproduzir
resultados e promover apenas modelos que superem a baseline de produção — substituindo a decisão manual de versão.

### 5. Previsão Multi-Step e Intervalo de Confiança

Expandir o modelo para prever **N dias à frente** (não apenas o próximo fechamento), retornando junto à previsão um
intervalo de confiança estimado via Monte Carlo Dropout ou Conformal Prediction. Isso tornaria a API mais útil para
tomada de decisão, expondo o grau de incerteza da previsão em vez de um único valor pontual.

### 6. Retreinamento Contínuo e Detecção de Drift

Implementar um pipeline de retreinamento automático disparado por: (a) agendamento periódico (semanal/mensal), (b)
degradação de métricas monitoradas em produção via CloudWatch, ou (c) detecção de data drift nas features de entrada. O
modelo retreinado passaria por gate de qualidade antes de ser promovido, garantindo que a versão em produção nunca seja
substituída por uma versão pior.
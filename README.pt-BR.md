[English](README.md) | **Português (Brasil)**

<img src="docs/assets/banner.pt-BR.png" alt="Previsão de ações na AWS. LSTM (Keras), FastAPI, ECS Fargate, Terraform. Fechamento de PETR4 do dia seguinte, com CI/CD via OIDC e alarmes no CloudWatch, avaliado contra uma linha de base ingênua." width="100%">

# Previsão de Preço de Ações com LSTM — MLOps Ponta a Ponta na AWS

[![CI](https://github.com/sostenes198/stock-lstm-mlops-aws/actions/workflows/ci.yml/badge.svg)](https://github.com/sostenes198/stock-lstm-mlops-aws/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC)
![AWS](https://img.shields.io/badge/AWS-ECS%20Fargate-FF9900)

Pipeline de MLOps ponta a ponta que prevê o preço de fechamento do dia seguinte da **PETR4.SA** com uma LSTM empilhada
(janela de 60 dias) e a serve por uma API **FastAPI** no **ECS Fargate**, atrás de um ALB. Toda a stack é descrita com
**Terraform** modular, implantada por **GitHub Actions com OIDC** (sem chaves estáticas da AWS) e monitorada com
dashboards, alarmes e notificações via SNS no **CloudWatch**.

> **O objetivo deste projeto é a engenharia em volta do modelo** (treino reproduzível, versionamento de modelo no S3,
> infraestrutura como código, CI/CD, observabilidade) e uma avaliação honesta, não uma estratégia de trading.
> Veja [Resultados e limitações](#resultados-e-limitações).

Construído originalmente como desafio da Fase 4 da Pós-Tech FIAP em Machine Learning Engineering; foi estendido e
refinado desde então.

## Demo

![Demo do Swagger UI: health check e previsão do próximo dia](docs/assets/demo.gif)

A API rodando localmente com o modelo de exemplo versionado (vídeo em qualidade total:
[`docs/assets/demo.mp4`](docs/assets/demo.mp4)).

> A stack na AWS não fica no ar, para evitar custo. Ela foi provisionada com Terraform e implantada pelos
> workflows descritos abaixo; a demo mostra a API com o modelo de exemplo versionado. Os deploys automáticos ficam
> desligados até a variável de repositório `DEPLOY_ENABLED` ser definida como `true` (veja [CI/CD](#cicd)).

---

## Sumário

1. [Demo](#demo)
2. [Resultados e limitações](#resultados-e-limitações)
3. [Arquitetura](#arquitetura)
4. [API](#api)
5. [Primeiros passos](#primeiros-passos)
6. [Treinando o modelo](#treinando-o-modelo)
7. [Implantando a infraestrutura](#implantando-a-infraestrutura)
8. [CI/CD](#cicd)
9. [Monitoramento](#monitoramento)
10. [Teardown](#teardown)
11. [Estrutura do projeto](#estrutura-do-projeto)
12. [Roadmap](#roadmap)

---

## Resultados e limitações

Divisão cronológica 80/10/10 (treino/validação/teste) dos fechamentos diários da `PETR4.SA` (2015-01-01 a 2024-12-31,
ajustados por dividendos, 242 janelas de teste). Hiperparâmetros: 2 camadas LSTM x 64 unidades, dropout 0,2, 50 épocas.

Erros na **escala original de preço (BRL)**, comparados a uma **baseline ingênua de persistência** (fechamento de
amanhã = fechamento de hoje):

| Modelo                       | MAE (BRL) | RMSE (BRL) | MAPE  |
|------------------------------|-----------|------------|-------|
| LSTM (este projeto)          | 0,646     | 0,805      | 2,36% |
| Baseline ingênua             | 0,308     | 0,436      | 1,12% |

![Previsão no conjunto de teste da PETR4.SA: fechamento real vs LSTM vs baseline ingênua](docs/assets/forecast_vs_actual.png)

**A LSTM não supera a baseline ingênua neste conjunto de teste.** Esse é um resultado comum ao prever o preço de um único
ativo usando apenas fechamentos passados, e é o motivo de a avaliação agora reportar a baseline ao lado de todo modelo:
um modelo só agrega valor se superar uma previsão trivial.

O gráfico é gerado por `tools/generate_forecast_chart.py`: a LSTM acompanha a tendência, mas tem viés para cima, enquanto
a baseline apenas atrasa o fechamento real em um dia.

As métricas são produzidas por `poe ml_local_run` e gravadas em `models/v1/evaluation.json` (valores em escala
normalizada e em escala de preço, para o modelo e para a baseline). Os resultados variam um pouco entre execuções
(inicialização aleatória dos pesos).

Limitações conhecidas:

- Entrada univariada (apenas preço de fechamento), um único ticker, sem busca de hiperparâmetros.
- O scaler é ajustado na faixa de treino; preços muito fora dela (fechamentos recentes ajustados podem superar o máximo
  de 2015-2024) são extrapolados pela rede e deixam de ser confiáveis. Retreine com uma janela recente antes de usar.
- A resposta de `/predict` é uma estimativa pontual, sem intervalo de confiança.
- Os preços vêm do `yfinance` (cliente não oficial do Yahoo Finance): disponibilidade e ajustes podem mudar.
- Não é recomendação financeira. As previsões não devem ser usadas para decisões de investimento.

---

## Arquitetura

```mermaid
flowchart LR
    GH[GitHub Actions<br/>OIDC, sem chaves estáticas] -->|build e push da imagem| ECR[(ECR)]
    GH -->|terraform plan/apply| TF[Módulos Terraform<br/>vpc, ecs, ecr, s3, iam, monitoring]
    TRAIN[Treino local<br/>poe ml_local_run] -->|models/&lt;versão&gt;/| S3[(Bucket S3 de dados)]
    USER([Cliente]) --> ALB[ALB :80]
    ALB --> ECS[ECS Fargate<br/>FastAPI + gunicorn]
    ECR --> ECS
    ECS -->|carrega o modelo na inicialização| S3
    ECS -->|métrica de latência e logs| CW[CloudWatch<br/>dashboard e alarmes]
    CW --> SNS[Alertas por e-mail via SNS]
```

**Fluxo de versão do modelo**

1. O `ml-pipeline.yml` treina localmente e envia os artefatos para `s3://{DATA_BUCKET}/models/{versão}/`.
2. Ele atualiza a variável `MODEL_VERSION` do GitHub via `gh variable set`.
3. Dispara o `cd-infra.yml`, que roda o Terraform com `TF_VAR_model_version={versão}`.
4. O Terraform atualiza a task definition do ECS (variável de ambiente `MODEL_VERSION`).
5. O ECS reinicia e carrega o novo modelo do S3 na inicialização.

**Recursos provisionados**

| Recurso     | Configuração                                        |
|-------------|-----------------------------------------------------|
| ECS Fargate | 1024 CPU / 2048 MB / 1 task                         |
| ALB         | HTTP 80 -> ECS 8080                                 |
| ECR         | Repositório da imagem da API                        |
| S3          | Modelos treinados e dados                           |
| VPC         | Subnets públicas, sem NAT Gateway                   |
| IAM         | Role OIDC do GitHub + task role do ECS              |
| CloudWatch  | Dashboard, alarmes e tópico SNS                     |

---

## API

| Método | Caminho                | Descrição                                                    |
|--------|------------------------|--------------------------------------------------------------|
| GET    | `/api/v1/health`       | Liveness                                                     |
| GET    | `/api/v1/health/model` | Readiness: se o modelo foi carregado                         |
| POST   | `/api/v1/predict`      | Previsão do fechamento do próximo dia a partir de 60 dias    |

A documentação interativa (Swagger UI) fica em `http://{ALB_DNS}/docs`, ou em `http://localhost:8080/docs` localmente.

**`POST /api/v1/predict`**: busca o histórico de preços no `yfinance`, monta a janela de 60 dias e executa a LSTM.

```json
// requisição
{ "ticker": "PETR4.SA", "start_date": "2025-01-01", "end_date": "2026-05-16" }

// resposta
{ "ticker": "PETR4.SA", "predicted_close": 42.01, "prediction_date": "2026-05-17", "model_version": "v1" }
```

| Status | Significado                                                       |
|--------|-------------------------------------------------------------------|
| 422    | Ticker vazio, datas inválidas ou `end_date <= start_date`         |
| 404    | Ticker não encontrado no yfinance                                 |
| 422    | Histórico insuficiente para a janela de 60 dias                   |
| 503    | Modelo indisponível (falha ao carregar)                           |
| 500    | Falha na inferência                                               |

---

## Primeiros passos

| Ferramenta | Versão mínima |
|------------|---------------|
| Python     | 3.12          |
| Poetry     | 2.0           |
| Docker     | 24            |
| Terraform  | 1.6           |
| AWS CLI    | 2             |

```bash
git clone https://github.com/sostenes198/stock-lstm-mlops-aws.git
cd stock-lstm-mlops-aws

poetry install --with dev,ml   # `ml` adiciona TensorFlow, yfinance, pandas, numpy
poetry run poe lint
poetry run poe typecheck
poetry run poe test_unit        # 176 testes unitários, 100% de cobertura exigida
poetry run poe test_integration # 5 testes de integração (FastAPI + mocks)
```

### Rodar a API localmente

Um modelo de exemplo treinado está versionado em `models/v1/` (`model.keras`, `scaler.joblib`, `evaluation.json`), então a
API roda logo após o clone:

```bash
MODEL_BACKEND=local MODEL_VERSION=v1 PYTHONPATH=src poetry run python src/api/Main.py
# Swagger UI: http://localhost:8080/docs
```

### Tarefas `poe` disponíveis

| Tarefa                 | Descrição                                                       |
|------------------------|-----------------------------------------------------------------|
| `poe fmt`              | Formata com Black                                               |
| `poe lint`             | Ruff                                                            |
| `poe typecheck`        | mypy (strict)                                                   |
| `poe audit`            | pip-audit + deptry                                              |
| `poe test_unit`        | Testes unitários com cobertura (`fail_under=100`)               |
| `poe test_integration` | Testes de integração                                            |
| `poe ml_local_run`     | preprocess -> treino -> avaliação -> (opcional) upload para S3  |

---

## Treinando o modelo

O treino roda **localmente** e publica os artefatos no S3.

```bash
poetry install --with ml
export AWS_PROFILE=<seu-profile>   # PowerShell: $env:AWS_PROFILE = "<seu-profile>"

poetry run poe ml_local_run -- \
  --version v1 \
  --ticker PETR4.SA \
  --start 2015-01-01 \
  --end 2024-12-31 \
  --epochs 50 \
  --bucket <NOME_DO_BUCKET_DE_DADOS> \
  --upload
```

Etapas:

1. **Preprocess**: yfinance -> normalização min-max -> janelas de 60 dias -> divisão cronológica treino/val/teste.
2. **Treino**: LSTM empilhada (Keras) -> `models/v1/model.keras` + `models/v1/scaler.joblib`.
3. **Avaliação**: MAE / RMSE / MAPE do modelo **e da baseline ingênua**, em escala normalizada e de preço ->
   `models/v1/evaluation.json`.
4. **Upload** (opcional): `s3://{DATA_BUCKET}/models/v1/`.

Para publicar o novo modelo, rode o workflow `ml-pipeline.yml` ou force um novo deploy no ECS:

```bash
aws ecs update-service --cluster <ECS_CLUSTER> --service <ECS_SERVICE> --force-new-deployment --no-cli-pager
```

O guia completo de implantação (em português) está em [`docs/guia-implantacao.md`](docs/guia-implantacao.md), e os scripts
de ML estão descritos em [`docs/documentacao-ml-scripts.md`](docs/documentacao-ml-scripts.md).

---

## Implantando a infraestrutura

> Nota sobre nomes: o prefixo dos recursos AWS (variável `project` do Terraform) e a chave do estado do Terraform ainda
> usam o nome original `challenge-4-deeplearning-ia`. Alterá-los renomearia os recursos AWS de um deploy existente,
> então o repositório foi renomeado sem mexer neles.

### 1. Criar o bucket de estado do Terraform (uma vez)

```bash
TF_STATE_BUCKET="stock-lstm-mlops-aws-tfstate-$(aws sts get-caller-identity --query Account --output text)"

aws s3api create-bucket --bucket "$TF_STATE_BUCKET" --region us-east-1
aws s3api put-bucket-versioning --bucket "$TF_STATE_BUCKET" --versioning-configuration Status=Enabled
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
  -var="github_org=sostenes198" \
  -var="github_repo=stock-lstm-mlops-aws" \
  -var="model_version=v1" \
  -var="alarm_email=<seu-email>"
```

### 3. Ler os outputs

```bash
terraform output -raw alb_dns_name          # URL pública da API
terraform output -raw ecr_repository_url    # variável do GitHub ECR_REPOSITORY_URL
terraform output -raw ecs_cluster_name      # variável do GitHub ECS_CLUSTER
terraform output -raw ecs_service_name      # variável do GitHub ECS_SERVICE
terraform output -raw github_oidc_role_arn  # secret do GitHub OIDC_ROLE_ARN
terraform output -raw data_bucket_name      # variável do GitHub DATA_BUCKET_NAME
```

---

## CI/CD

**Secrets:** `OIDC_ROLE_ARN`, `TF_BACKEND_BUCKET`, `TF_VAR_ALARM_EMAIL`.
**Variables:** `AWS_REGION`, `ECR_REPOSITORY_URL`, `ECS_CLUSTER`, `ECS_SERVICE`, `DATA_BUCKET_NAME`, `MODEL_VERSION`,
e `DEPLOY_ENABLED` (`true` liga as execuções automáticas de `cd-app` e `cd-infra`; sem ela, elas são puladas e só execuções manuais fazem deploy).

| Workflow          | Gatilho                      | O que faz                                                          |
|-------------------|------------------------------|--------------------------------------------------------------------|
| `ci.yml`          | Push / PR                    | lint -> type-check -> testes unitários e de integração -> docker build |
| `cd-app.yml`      | Depois do CI na `main`, se `DEPLOY_ENABLED` | build -> push no ECR -> deploy forçado no ECS                      |
| `cd-infra.yml`    | Push na `main` (`infra/**`), se `DEPLOY_ENABLED` | `terraform plan` -> `apply` (com `TF_VAR_model_version`)           |
| `ml-pipeline.yml` | Manual (`workflow_dispatch`) | treino -> S3 -> atualiza `MODEL_VERSION` -> dispara o deploy de infra |

---

## Monitoramento

- **Dashboard no CloudWatch** com métricas do ECS e do ALB.
- **Alarmes** (e-mail via SNS): CPU do ECS > 80%, latência p99 do ALB > 5 s, erros 5XX do ALB.
- **Logs** no CloudWatch Logs (`/ecs/<project>-<env>-api`, retenção de 7 dias).
- **Métrica customizada:** o `MetricsMiddleware` publica a latência por requisição.

---

## Teardown

```bash
cd infra/terraform/aws

aws s3 rm "s3://$(terraform output -raw data_bucket_name)" --recursive   # esvazie o bucket antes

terraform destroy \
  -var="aws_region=us-east-1" \
  -var="github_org=sostenes198" \
  -var="github_repo=stock-lstm-mlops-aws" \
  -var="model_version=v1" \
  -var="alarm_email=<seu-email>"

aws s3 rm "s3://${TF_STATE_BUCKET}" --recursive
aws s3api delete-bucket --bucket "$TF_STATE_BUCKET"
```

---

## Estrutura do projeto

```
stock-lstm-mlops-aws/
├── src/
│   ├── domain/         # Entidades ricas: Ticker, DateRange, StockPriceSeries, PricePrediction
│   ├── services/       # StockPredictionService: orquestra yfinance + ModelClient
│   ├── integrations/   # YFinanceClient, ModelClient (carrega do disco ou do S3)
│   ├── api/            # FastAPI: routes, schemas, errors, MetricsMiddleware, Main
│   ├── ml/             # preprocess, model, train, evaluate, inference, hyperparameters
│   ├── scripts/        # run_local_pipeline: treino local + upload para S3
│   ├── shared/         # hierarquia de erros, logging, protocols
│   ├── settings.py     # pydantic-settings (MODEL_VERSION, MODEL_BACKEND, ...)
│   └── AppBuilder.py   # fábrica de DI com init preguiçoso, pre-warm no lifespan e overrides para testes
├── tests/              # unitários (176), integração (5), fakers e mocks
├── infra/
│   ├── dockerfile/     # imagem multi-stage, gunicorn 1 worker / timeout de 120 s
│   └── terraform/aws/  # módulo raiz + módulos vpc, ecs, ecr, s3, monitoring, iam
├── models/v1/          # artefatos de exemplo (model.keras, scaler.joblib, evaluation.json)
├── docs/               # guia de implantação (pt-BR), docs dos scripts de ML e mídias do README (assets/)
├── tools/              # generate_forecast_chart.py (gráfico do README)
├── .github/workflows/  # ci, cd-app, cd-infra, ml-pipeline
├── pyproject.toml      # Poetry + tarefas poe + mypy + ruff + pytest + coverage
└── script.sh           # dispatcher de comandos locais
```

---

## Roadmap

1. **Superar a baseline primeiro:** features mais ricas (indicadores técnicos, volume), validação walk-forward e busca de
   hiperparâmetros, aceitando apenas modelos que superem a persistência.
2. **Rastreamento de experimentos com MLflow** (hiperparâmetros, métricas e artefatos por execução).
3. **Amazon SageMaker Pipelines / Model Registry / Model Monitor** no lugar do treino local.
4. **Previsões multi-step com intervalos de confiança** (Monte Carlo dropout ou conformal prediction).
5. **Sinais alternativos:** sentimento de notícias (FinBERT) e dados fundamentalistas.
6. **Retreinamento contínuo** disparado por agenda, degradação de métricas ou data drift, com gate de qualidade.

---

## Licença

[MIT](LICENSE)

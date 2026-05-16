# Plano de Execução — Tech Challenge Fase 4 (Deep Learning e IA)

> **Status:** código completo — aguardando provisionamento AWS e gravação do vídeo.
> **Última atualização:** 2026-05-16.
>
> | Fase | Status |
> |------|--------|
> | Fase 0 — Fundação e toolchain | ✅ Concluída |
> | Fase 1 — Domínio, serviços e integrações | ✅ Concluída |
> | Fase 2 — Modelo LSTM e SageMaker Pipeline | ✅ Concluída |
> | Fase 3 — Infraestrutura Terraform | ✅ Concluída |
> | Fase 4 — API FastAPI e deploy | ✅ Concluída |
> | Fase 5 — Monitoramento | ✅ Concluída |
> | Fase 6 — CI/CD | ✅ Concluída |
> | Fase 7 — Documentação e entrega | ✅ Concluída (vídeo pendente) |

---

## 1. Visão geral e objetivo

Criar um modelo preditivo de redes neurais **LSTM** para prever o valor de fechamento de uma ação,
cobrindo toda a pipeline de ML — coleta de dados, treino, avaliação, registro, deploy e monitoramento —
em uma **arquitetura MLOps na AWS**, containerizada, provisionada com **Terraform** e automatizada com **GitHub Actions
**.

Do projeto de referência `challange-1-book-search` (mesmo workspace), este projeto herda apenas o **tooling**
(Poetry, poe, mypy/ruff/black, layout `infra/`, `conftest.py`) — **não** a arquitetura (sem hexagonal, sem use cases,
sem ports). A arquitetura segue Clean Architecture pragmática descrita na §6.

---

## 2. Requisitos do desafio e onde são atendidos

| # | Requisito do desafio                                                         | Onde é atendido neste plano                                                                                               |
|---|------------------------------------------------------------------------------|---------------------------------------------------------------------------------------------------------------------------|
| 1 | Coleta e pré-processamento dos dados (yfinance)                              | Fase 1 + Fase 2 — `src/integrations/YFinanceClient.py` e step `Preprocess` (`src/ml/preprocess.py`) da SageMaker Pipeline |
| 2 | Desenvolvimento do modelo LSTM (construção, treino, avaliação MAE/RMSE/MAPE) | Fase 2 — `src/ml/{model,train,evaluate}.py` + steps `TrainLSTM` e `Evaluate`                                              |
| 3 | Salvamento e exportação do modelo                                            | Fase 2 — artefato `model.tar.gz` no S3 + **SageMaker Model Registry**                                                     |
| 4 | Deploy do modelo (API RESTful FastAPI)                                       | Fase 3 + Fase 4 — FastAPI em **ECS Fargate** chamando um **SageMaker Endpoint**                                           |
| 5 | Escalabilidade e monitoramento (tempo de resposta, uso de recursos)          | Fase 5 — **SageMaker Model Monitor** + **CloudWatch** (dashboards, alarmes, SNS)                                          |
| — | Código-fonte + documentação no Git                                           | Todas as fases — repositório + `docs/`                                                                                    |
| — | Scripts/contêineres Docker para deploy                                       | Fase 3 — `infra/dockerfile/Dockerfile`                                                                                    |
| — | Link da API em produção (cloud)                                              | Fase 4 — DNS do ALB exposto como output do Terraform                                                                      |
| — | Vídeo explicando o funcionamento da API                                      | Fase 7 — roteiro em `docs/`                                                                                               |

---

## 3. Decisões de arquitetura (já tomadas pelo usuário)

| Decisão                          | Escolha                                                                         | Observação                                                                         |
|----------------------------------|---------------------------------------------------------------------------------|------------------------------------------------------------------------------------|
| Serving                          | **FastAPI (ECS Fargate, atrás de ALB) → SageMaker Endpoint**                    | Atende o requisito explícito de API FastAPI e usa serviço gerenciado de inferência |
| Tipo de endpoint + monitoramento | **SageMaker Real-time Endpoint** com data capture + **SageMaker Model Monitor** | Maior custo (endpoint sempre ligado), mas monitoramento de modelo completo         |
| CI/CD                            | **GitHub Actions** com **OIDC** (sem chaves estáticas)                          | Workflows de CI, ML pipeline, CD de infra e CD de app                              |
| Orquestração da pipeline de ML   | **SageMaker Pipelines**                                                         | Processing → Training → Evaluation → Condition → Register → Deploy                 |
| Gerenciador de pacotes           | **Poetry**                                                                      | `package-mode = false`                                                             |
| Versão do Python                 | **3.12.10**                                                                     | `.python-version` + `requires-python = ">=3.12,<3.13"`                             |
| IaC                              | **Terraform** (`hashicorp/aws` 5.63.0, `required_version >= 1.6.0`)             | Workspaces por ambiente, mesmo layout do projeto de referência                     |
| Framework do modelo              | **TensorFlow / Keras**                                                          | Container TF gerenciado do SageMaker em *script mode*                              |

---

## 4. Arquitetura AWS

```
 GitHub Actions (OIDC → AWS, sem chaves estáticas)
   ├── ci.yml          → lint + typecheck + testes + build da imagem
   ├── ml-pipeline.yml → dispara a SageMaker Pipeline
   ├── cd-infra.yml    → terraform plan/apply
   └── cd-app.yml      → build/push imagem no ECR + update do ECS service

 ┌──────────────────────────── AWS ────────────────────────────┐
 │                                                              │
 │  SageMaker Pipeline                                          │
 │   [Preprocess] → [TrainLSTM] → [Evaluate] → [Condition]      │
 │        │             │            │              │          │
 │        ▼             ▼            ▼              ▼          │
 │   S3 (dados)   S3 (modelo)  evaluation.json  RegisterModel  │
 │                                            (Model Registry) │
 │                                                  │           │
 │                            deploy (script/Lambda)│           │
 │                                                  ▼           │
 │  ECS Fargate (FastAPI)  ──invoke_endpoint──►  SageMaker      │
 │        ▲          │                          Real-time      │
 │        │ ALB      │ CloudWatch EMF            Endpoint       │
 │   Internet        │ (latência, contadores)        │          │
 │                   │                       Data Capture → S3 │
 │                   │                               │          │
 │                   ▼                               ▼          │
 │            CloudWatch  ◄───────────────  Model Monitor       │
 │       (Dashboards + Alarmes) ──► SNS      (baseline +        │
 │                                            schedule de drift)│
 └──────────────────────────────────────────────────────────────┘
```

**Fronteira de responsabilidade entre Terraform e a pipeline/scripts:**

- **Terraform** provisiona a infra *estável*: VPC, ECR, S3, IAM (roles de execução SageMaker, task roles ECS, role OIDC
  do GitHub), ECS+ALB, Model Package Group, EndpointConfig "casca", Monitoring Schedule, dashboards, alarmes e SNS.
- **A SageMaker Pipeline + scripts** cuidam do *ciclo de vida do modelo*: treino, avaliação, registro de versões e
  atualização do Endpoint para apontar para o último pacote aprovado. Isso evita que cada novo modelo gere
  `terraform apply`.

---

## 5. Estrutura do repositório

Estrutura **enxuta**, inspirada em Clean Architecture (domínio rico no centro, dependências apontando para dentro),
porém **sem** camadas de use case, boundary, ports formais ou `infrastructure` separada. Reaproveita do
`challange-1-book-search` apenas o **tooling** (Poetry, poe, mypy/ruff/black, layout `infra/`) — não a arquitetura. Cada
arquivo em `src/` tem um teste unitário correspondente (cobertura 100%); `tests/` espelha `src/`.

```
challenge-4-deeplearning-ia/
├── pyproject.toml
├── poetry.lock
├── README.md
├── script.sh                       # dispatcher (infra / ci / cd / ml) — ver §7.3
├── .python-version                 # 3.12.10
├── .gitignore
├── docs/
│   ├── PLANO_EXECUCAO.md            # este documento
│   ├── arquitetura.md               # diagrama + decisões (gerado na Fase 7)
│   ├── roteiro-video.md             # roteiro do vídeo (Fase 7)
│   └── Pos_Tech - MLET - Tech Challenge Fase 4.pdf
├── src/
│   ├── __init__.py
│   ├── AppBuilder.py                # wiring/DI (constrói e injeta os clients no service) + override p/ testes
│   ├── settings.py                  # pydantic-settings: env vars (SAGEMAKER_ENDPOINT_NAME, AWS_REGION...)
│   ├── domain/
│   │   ├── __init__.py
│   │   └── stock_prediction.py      # domínio RICO num único módulo: entidades StockPriceSeries,
│   │                                #   PricePrediction + value objects Ticker, ClosePrice, DateRange
│   │                                #   (validação e comportamento dentro das próprias classes)
│   ├── services/
│   │   ├── __init__.py
│   │   └── StockPredictionService.py # orquestra coleta de dados + inferência; recebe os clients
│   │                                 #   concretos no construtor (DI). Sem interface/port.
│   ├── integrations/
│   │   ├── __init__.py
│   │   ├── YFinanceClient.py         # coleta de preços históricos (yfinance) — classe concreta
│   │   └── SageMakerEndpointClient.py # inferência via boto3 invoke_endpoint — classe concreta
│   ├── api/
│   │   ├── __init__.py
│   │   ├── Main.py                   # app = AppBuilder().fast_api
│   │   ├── routes.py                 # APIRouter com prefixo /api/v1: /predict, /health, /health/model
│   │   ├── schemas.py                # pydantic: PredictRequest, PredictResponse, HealthResponse
│   │   ├── errors.py                 # exception handlers do FastAPI (mapeiam exceções tipadas → HTTP)
│   │   └── MetricsMiddleware.py      # mede latência e publica métricas (CloudWatch EMF)
│   ├── ml/
│   │   ├── __init__.py
│   │   ├── hyperparameters.py        # dataclass tipada com defaults dos hiperparâmetros
│   │   ├── pipeline.py               # definição da SageMaker Pipeline (SDK sagemaker)
│   │   ├── preprocess.py             # entrypoint do step Preprocess
│   │   ├── model.py                  # build_lstm_model(...) — arquitetura Keras
│   │   ├── train.py                  # entrypoint do step TrainLSTM (script mode)
│   │   ├── evaluate.py               # entrypoint do step Evaluate → evaluation.json
│   │   └── inference.py              # handler do endpoint: model_fn/input_fn/predict_fn/output_fn
│   ├── scripts/
│   │   ├── __init__.py
│   │   ├── run_pipeline.py           # dispara a SageMaker Pipeline
│   │   ├── deploy_model.py           # aprova último pacote do Registry e atualiza o Endpoint
│   │   └── create_baseline.py        # gera baseline do Model Monitor
│   └── shared/
│       ├── __init__.py
│       ├── errors.py                 # exceções tipadas do domínio/aplicação
│       └── logging.py                # setup de logging
├── tests/                            # espelha src/ — 1 arquivo de teste por arquivo de src/
│   ├── conftest.py                   # auto-tag por diretório (unit/integration)
│   ├── unit/
│   │   ├── domain/stock_prediction_test.py
│   │   ├── services/StockPredictionService_test.py
│   │   ├── integrations/{YFinanceClient_test.py, SageMakerEndpointClient_test.py}
│   │   ├── api/{routes_test.py, schemas_test.py, errors_test.py, MetricsMiddleware_test.py}
│   │   ├── ml/{preprocess_test.py, model_test.py, train_test.py, evaluate_test.py,
│   │   │       inference_test.py, pipeline_test.py, hyperparameters_test.py}
│   │   ├── scripts/{run_pipeline_test.py, deploy_model_test.py, create_baseline_test.py}
│   │   ├── shared/{errors_test.py, logging_test.py}
│   │   └── AppBuilder_test.py
│   ├── integration/
│   │   ├── conftest.py
│   │   └── api/endpoints_test.py      # /predict, /health, /health/model — SageMaker mockado (moto/respx)
│   └── assets/
│       ├── mocks/                    # SageMakerEndpointClientMock, YFinanceClientMock...
│       └── fakers/                   # StockPriceSeriesFaker
├── infra/
│   ├── dockerfile/
│   │   └── Dockerfile                # imagem da API FastAPI (multi-stage, Poetry)
│   └── terraform/
│       ├── aws/                      # root module
│       │   ├── main.tf
│       │   ├── variables.tf
│       │   ├── locals.tf
│       │   └── outputs.tf
│       └── modules/
│           ├── common/metadata/      # retorna locals com tags padrão: project, environment, managed_by
│           └── aws/
│               ├── iam/              # roles: SageMaker exec, ECS task/exec, GitHub OIDC
│               ├── vpc/              # VPC, subnets pública/privada, NAT
│               ├── ecr/              # repositório da imagem da API
│               ├── ecs/              # cluster Fargate + service + ALB (copiar/adaptar)
│               ├── s3/               # buckets: dados, artefatos, data-capture, monitor
│               ├── sagemaker/        # Model Package Group, EndpointConfig, Endpoint
│               └── monitoring/       # CloudWatch dashboards/alarmes, SNS, Monitoring Schedule
└── .github/
    └── workflows/
        ├── ci.yml
        ├── ml-pipeline.yml
        ├── cd-infra.yml
        └── cd-app.yml
```

---

## 6. Convenções de código e arquitetura (obrigatórias)

Princípio: **Clean Architecture pragmática** — domínio rico no centro, dependências apontando para dentro, **mínimo de
arquivos**, só o que é útil em produção.

### Arquitetura

- **Domínio rico**: `src/domain/stock_prediction.py` concentra entidades e value objects com **comportamento e validação
  dentro das próprias classes** (não classes anêmicas). Ex.: `Ticker` valida o símbolo no construtor; `StockPriceSeries`
  sabe gerar suas janelas e expor seus `closes`; `ClosePrice` rejeita valores negativos. O domínio **não importa** nada
  de `services`, `integrations`, `api` ou libs externas (exceto stdlib).
- **Serviços** (`src/services/`): orquestram o fluxo. `StockPredictionService` recebe `YFinanceClient` e
  `SageMakerEndpointClient` **concretos** no construtor (injeção de dependência). Sem `UseCase`/`UseCaseManager`
  /input-output handlers/validators e **sem interfaces/ports** — uma implementação por integração não justifica o
  overhead; nos testes os clients são mockados com `pytest-mock`.
- **Integrações** (`src/integrations/`): classes concretas que encapsulam o mundo externo (yfinance, boto3/SageMaker). É
  a única camada que conhece libs de I/O.
- **API** (`src/api/`): fina — `routes.py` chama o `StockPredictionService`; `schemas.py` valida entrada/saída com
  pydantic; `errors.py` mapeia exceções tipadas de `src/shared/errors.py` para respostas HTTP.
- **Injeção de dependências**: `AppBuilder` com `@property` lazy + `override_instances(...)` para testes (único ponto de
  wiring; reutilizado por `api/Main.py` e pelos `scripts/`).
- **Erros**: exceções tipadas em `src/shared/errors.py`; nada de "notification handlers". A API as converte em HTTP via
  `api/errors.py`.

### Estilo

- **Nomes de arquivo**: PascalCase quando o módulo é uma classe (`StockPredictionService.py`, `YFinanceClient.py`,
  `AppBuilder.py`); snake_case quando é um conjunto de funções/script (`stock_prediction.py`, `routes.py`,
  `preprocess.py`, `hyperparameters.py`).
- **`__init__.py` em todos os pacotes**; **`from __future__ import annotations`** no topo dos módulos.
- **Tipagem estrita** (mypy strict): toda função anotada; sem `Any` desnecessário.
- **Camada `ml/`**: os entrypoints de step do SageMaker (`preprocess.py`, `train.py`, `evaluate.py`, `inference.py`,
  `pipeline.py`) são scripts standalone executados pelos containers do SageMaker — não seguem a estrutura de
  domínio/serviços, mas continuam **tipados e 100% cobertos por testes unitários**. A lógica reutilizável (janelamento,
  métricas, build do modelo) fica em funções puras e testáveis.

### Testes — **prioridade do projeto**

- **100% de cobertura unitária**: todo arquivo de `src/` tem um `_test.py` correspondente em `tests/unit/` (espelhando a
  árvore). `coverage` configurado com `fail_under = 100`.
- **Testes de integração dos endpoints**: `tests/integration/api/endpoints_test.py` exercita `/predict`, `/health` e
  `/health/model` com o SageMaker mockado (`moto`/`respx`), subindo o app via `ASGITransport` + `LifespanManager`.
- **Padrão dos testes**: sufixo `_test.py`, classes `TestXxx`, fixture `setup_teardown` autouse, comentários
  `# arrange / # act / # assert`. `conftest.py` na raiz de `tests/` auto-marca por diretório (`unit`/`integration`).
- **Mocks e fakers** em `tests/assets/` — clients mockados e geradores de dados de domínio (`StockPriceSeriesFaker`).

---

## 7. Toolchain e configuração

### 7.1 `pyproject.toml` (base — ajustar versões de libs ML conforme disponibilidade)

```toml
[project]
name = "challenge-4-deeplearning-ia"
version = "0.1.0"
description = "LSTM stock price prediction — MLOps on AWS"
authors = [{ name = "Sóstenes Souza", email = "sostenes198br@hotmail.com" }]
readme = "README.md"
requires-python = ">=3.12,<3.13"
dependencies = [
    # runtime da API FastAPI — NÃO inclui TensorFlow (inferência é no SageMaker Endpoint)
    "fastapi (>=0.116.2,<0.117.0)",
    "boto3 (>=1.35.0,<2.0.0)",
    "pydantic (>=2.9.0,<3.0.0)",
    "pydantic-settings (>=2.5.0,<3.0.0)",
]

[tool.poetry]
package-mode = false

[tool.poetry.group.ml.dependencies]
# treino / pré-processamento / handler de inferência (rodam nos containers do SageMaker
# e localmente nos testes)
tensorflow-cpu = ">=2.16,<2.18"
scikit-learn = ">=1.5,<2.0"
pandas = ">=2.2,<3.0"
numpy = ">=1.26,<2.0"
yfinance = ">=0.2.40,<0.3.0"
joblib = ">=1.4,<2.0"

[tool.poetry.group.pipeline.dependencies]
# SDK para definir e disparar a SageMaker Pipeline
sagemaker = ">=2.230.0,<3.0.0"

[tool.poetry.group.dev.dependencies]
mypy = "1.18.1"
ruff = "0.13.0"
black = "25.1.0"
pytest = "8.4.2"
pytest-cov = "7.0.0"
pytest-asyncio = "1.2.0"
pytest-mock = "3.15.1"
pytest-xdist = "3.8.0"
poethepoet = "0.37.0"
poetry-plugin-export = "1.9.0"
pip-audit = "2.9.0"
deptry = "0.23.1"
faker = "37.8.0"
httpx = ">=0.28.1,<0.29.0"
asgi-lifespan = "2.1.0"
respx = "0.22.0"
moto = { extras = ["sagemaker", "s3"], version = ">=5.0,<6.0" }   # mock AWS nos testes
boto3-stubs = { extras = ["sagemaker-runtime", "sagemaker", "s3", "cloudwatch"], version = "*" }
filelock = "3.19.1"

[build-system]
requires = ["poetry-core>=2.0.0,<3.0.0"]
build-backend = "poetry.core.masonry.api"

# --- black / ruff / mypy / pytest / coverage: copiar os blocos do
#     challange-1-book-search/pyproject.toml, ajustando:
#       [tool.ruff.lint.isort]  known-first-party = ["src"]
#       [tool.deptry.per_rule_ignores]  conforme as libs deste projeto
#       [tool.coverage.report]  fail_under = 100   # cobertura unitária obrigatória
#       [tool.coverage.run]     omit = ["*/__init__.py", "src/api/Main.py"]  # mínimo possível
#       [tool.pytest.ini_options]  markers = unit/integration (e2e não é usado neste projeto)
```

> **Blocos `[tool.black]`, `[tool.ruff]`, `[tool.mypy]`, `[tool.pytest.ini_options]`, `[tool.coverage.*]`**:
> reaproveitar do projeto de referência (black line-length 100, ruff line-length 120, mypy strict, `testpaths=["tests"]`,
`pythonpath=["src"]`, `asyncio_mode="auto"`, `coverage source=["src"]`) — com **`fail_under = 100`** no
`[tool.coverage.report]` e `omit` reduzido ao mínimo (`__init__.py` e o entrypoint `Main.py`). Todo o resto de `src/`
> deve ser coberto por testes unitários.

### 7.2 Tasks do `poethepoet` (`[tool.poe.tasks]`)

Reaproveitar as tasks do projeto de referência (`fmt`, `lint`, `typecheck`, `audit`, `test_unit`, `test_integration`,
`test_e2e`, `pre_commit`, `clean_coverage`, `clean_all`) e **adaptar/adicionar**:

```toml
# exports separados por grupo (a imagem da API só precisa do grupo principal)
export_requirements_api = { cmd = "poetry export -f requirements.txt --without-hashes -o requirements.txt" }
export_requirements_ml = { cmd = "poetry export -f requirements.txt --without-hashes --only ml -o requirements-ml.txt" }
export_requirements_pipeline = { cmd = "poetry export -f requirements.txt --without-hashes --only pipeline -o requirements-pipeline.txt" }
export_requirements_all = { cmd = "poetry export -f requirements.txt --without-hashes --with dev,ml,pipeline -o requirements-all.txt" }

# tarefas de ML
ml_pipeline_run = { cmd = "python -m src.scripts.run_pipeline" }
ml_deploy_model = { cmd = "python -m src.scripts.deploy_model" }
ml_baseline = { cmd = "python -m src.scripts.create_baseline" }
```

`test_unit` deve continuar rodando `pytest -m unit --cov=src ... -n auto --dist loadfile`.

### 7.3 `script.sh` (dispatcher)

Reaproveitar o `script.sh` do projeto de referência (helpers de log, `check_required_dependencies_commands`,
`load_default_configs`, `infra_*`, `ci_*`, `cd_*`) e **adicionar um bloco `ml:*`**:

| Alvo                                                                                         | Ação                                                                           |
|----------------------------------------------------------------------------------------------|--------------------------------------------------------------------------------|
| `infra:init` / `infra:plan` / `infra:apply` / `infra:destroy`                                | Terraform (workspaces por ambiente)                                            |
| `ci:setup:env` / `ci:build` / `ci:audit` / `ci:test:unit` / `ci:test:integration` / `ci:all` | Pipeline de CI local                                                           |
| `cd:build` / `cd:push` / `cd:deploy` / `cd:build:push:deploy`                                | Build/push da imagem da API e update do ECS                                    |
| `ml:pipeline:run`                                                                            | Dispara a SageMaker Pipeline (`poe ml_pipeline_run`)                           |
| `ml:deploy:model`                                                                            | Aprova último pacote do Registry e atualiza o Endpoint (`poe ml_deploy_model`) |
| `ml:baseline`                                                                                | Gera baseline do Model Monitor (`poe ml_baseline`)                             |

Manter `required_dependencies` incluindo `python poetry docker terraform aws jq` (sem dependência de scraping).

### 7.4 `Dockerfile` (imagem da API)

Multi-stage com Poetry, baseado no `infra/dockerfile/Dockerfile` do projeto de referência, com as diferenças:

- **Não instalar TensorFlow** — a API só faz `boto3.invoke_endpoint`. Exportar apenas o grupo principal (
  `poe export_requirements_api`).
- Healthcheck em `GET /api/v1/health`.
- Entrypoint: `gunicorn -k uvicorn.workers.UvicornWorker src.api.Main:app -b 0.0.0.0:8000`.
- Remover New Relic; o monitoramento de infra/app é via CloudWatch (logs `awslogs` + métricas EMF emitidas pela
  `MetricsMiddleware`).

---

## 8. Componentes detalhados

### 8.1 Domínio, serviços e integrações

**Domínio rico** (`src/domain/stock_prediction.py` — módulo único):

- **`StockPriceSeries`** — entidade da janela de preços históricos; valida tamanho mínimo, expõe `closes()` e gera
  janelas deslizantes.
- **`PricePrediction`** — entidade-resultado: ticker, data prevista, preço previsto, versão/métricas do modelo usado.
- **Value objects** — `Ticker` (valida o símbolo no construtor), `ClosePrice` (rejeita valor negativo), `DateRange` (
  garante início < fim).
- Sem dependências de I/O — apenas stdlib. Validação e comportamento ficam nas próprias classes.

**Serviço** (`src/services/StockPredictionService.py`):

- Único serviço da camada; recebe `YFinanceClient` e `SageMakerEndpointClient` **concretos** no construtor (wiring no
  `AppBuilder`). Métodos tipados:
    - `predict_close_price(...)` — recebe ticker + janela histórica (ou busca via `YFinanceClient`), chama o
      `SageMakerEndpointClient` e retorna um `PricePrediction`.
    - `get_model_health()` — verifica se o endpoint SageMaker está `InService` (para o `/api/v1/health/model`).
- Falhas sinalizadas com **exceções tipadas** de `src/shared/errors.py`.

**Integrações** (`src/integrations/`):

- **`YFinanceClient`** — `get_history(ticker, date_range) -> StockPriceSeries`. Encapsula a lib `yfinance`.
- **`SageMakerEndpointClient`** — `predict(series) -> float` e `endpoint_status() -> str`. Usa `boto3` (
  `sagemaker-runtime.invoke_endpoint` e `sagemaker.describe_endpoint`); o nome do endpoint vem de `src/settings.py`.

### 8.2 Pipeline de ML — SageMaker Pipelines (`src/ml/pipeline.py`)

Steps, na ordem:

1. **`Preprocess` (ProcessingStep)** — entrypoint `src/ml/preprocess.py`.
    - Parâmetros: `ticker`, `start_date`, `end_date`, `lookback` (ex.: 60), `horizon` (1).
    - Baixa via `yfinance`, trata `NaN`, normaliza com `MinMaxScaler`, gera janelas deslizantes, faz split temporal *
      *train/val/test**.
    - Saídas no S3: `train/`, `val/`, `test/` (arrays) e `scaler.joblib`.
    - **Atenção**: yfinance precisa de internet — rodar o Processing job **sem `network_config`** (SageMaker usa rede gerenciada com acesso à internet por padrão). Isso elimina a necessidade de NAT Gateway na VPC.
2. **`TrainLSTM` (TrainingStep)** — `TensorFlow` Estimator em *script mode*, entrypoint `src/ml/train.py`.
    - `src/ml/model.py::build_lstm_model(...)` — arquitetura LSTM (camadas LSTM + Dropout + Dense), parametrizada por
      `hyperparameters.py`.
    - Hiperparâmetros como argumentos do estimator (units, layers, dropout, learning_rate, epochs, batch_size,
      lookback).
    - Empacota no `model.tar.gz`: modelo Keras (SavedModel/`.keras`) + `scaler.joblib` + `inference.py`.
3. **`Evaluate` (ProcessingStep)** — `src/ml/evaluate.py`.
    - Carrega modelo + `test/`, calcula **MAE, RMSE, MAPE**, grava `evaluation.json` exposto como `PropertyFile`.
4. **`CheckMetrics` (ConditionStep)** — `ConditionLessThanOrEqualTo` sobre o MAPE (ou RMSE) do `PropertyFile` vs.
   `var threshold`. Só prossegue se o modelo for bom o suficiente.
5. **`RegisterModel` (ModelStep / RegisterModel)** — registra a versão no **Model Package Group** com
   `approval_status = "PendingManualApproval"`, anexando as métricas (`ModelMetrics`) e o `inference.py`.

O **deploy** não faz parte da pipeline: é feito por `src/scripts/deploy_model.py` (ou um `LambdaStep` opcional), que
aprova o último pacote e atualiza o Endpoint — disparável pelo workflow `ml-pipeline.yml` ou manualmente.

### 8.3 Handler de inferência (`src/ml/inference.py`)

Implementa o contrato do container TF do SageMaker: `model_fn`, `input_fn`, `predict_fn`, `output_fn`.
**Faz o pré e o pós-processamento dentro do endpoint** (aplica e inverte o `scaler.joblib` que vai junto no artefato),
de modo que a `FastAPI` permaneça fina — ela envia a janela de preços "crua" e recebe o preço previsto já
desnormalizado.

### 8.4 API FastAPI (`src/api/`)

- **`POST /api/v1/predict`** — body: `{ "ticker": "AAPL", "history": [<closes>...] }` ou
  `{ "ticker", "start_date", "end_date" }`. Resposta:
  `{ "ticker", "predicted_close", "prediction_date", "model_version" }`.
- **`GET /api/v1/health`** — liveness simples (usado pelo healthcheck do ECS/ALB).
- **`GET /api/v1/health/model`** — readiness "profundo": status do Endpoint SageMaker.
- **`routes.py`** — `APIRouter` com prefixo `/api/v1`; cada rota chama o `StockPredictionService` injetado pelo
  `AppBuilder`. **`schemas.py`** valida entrada/saída (pydantic). **`errors.py`** registra exception handlers que
  mapeiam as exceções tipadas de `src/shared/errors.py` para respostas HTTP.
- **`MetricsMiddleware`** — mede latência de cada request e publica métricas customizadas no CloudWatch (formato **EMF**
  nos logs, sem custo de PutMetricData), além de contador de previsões.
- O nome do endpoint SageMaker e a região vêm de `src/settings.py` (pydantic-settings), populados por env vars injetadas
  na task definition do ECS.

### 8.5 Infraestrutura Terraform (`infra/terraform/`)

Root module `infra/terraform/aws/` compõe os módulos (mesmo padrão do projeto de referência: `common-metadata` para
tags, workspaces por ambiente). Módulos:

**Estratégia de tagging:** o root module configura o provider AWS com `default_tags`, garantindo que **todos** os
recursos criados pelo Terraform recebam as tags automaticamente — sem precisar passá-las em cada módulo:

```hcl
# infra/terraform/aws/main.tf
provider "aws" {
  region = var.region
  default_tags {
    tags = module.metadata.tags
  }
}
```

O módulo `common/metadata` retorna o mapa de tags:

```hcl
# modules/common/metadata/outputs.tf
output "tags" {
  value = {
    project     = "challenge-4-deeplearning-ia"   # filtra todos os recursos no Console AWS
    environment = var.environment                   # dev / staging / prod
    managed_by  = "terraform"
  }
}
```

Com isso, qualquer recurso criado pode ser encontrado na AWS com o filtro `project = challenge-4-deeplearning-ia`
(no Console → Resource Groups & Tag Editor → região `us-east-1` → buscar pela tag).

| Módulo            | Conteúdo                                                                                                                                                                                                                                                          |
|-------------------|-------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------|
| `common/metadata` | Retorna `output "tags"` com `project = "challenge-4-deeplearning-ia"`, `environment`, `managed_by = "terraform"`. Consumido pelo root module via `default_tags` do provider (ver acima).                                                                          |
| `aws/iam`         | Role de execução do SageMaker; task role + task execution role do ECS (com permissão `sagemaker:InvokeEndpoint`, `cloudwatch:PutMetricData`); **role OIDC para o GitHub Actions**                                                                                 |
| `aws/vpc`         | VPC, subnets públicas (sem NAT Gateway — ECS tasks com `assign_public_ip = true`; SageMaker jobs rodam sem `network_config`, usando rede gerenciada com internet)                                                                                                  |
| `aws/ecr`         | Repositório da imagem da API                                                                                                                                                                                                                                      |
| `aws/ecs`         | Cluster Fargate + service + ALB + target group + security groups + log group (adaptar do projeto de referência; healthcheck em `/api/v1/health`; env var `SAGEMAKER_ENDPOINT_NAME`; `cpu=256, memory=512`, `desired_count=1`, subnets públicas, `assign_public_ip=true`) |
| `aws/s3`          | Buckets: `data`, `artifacts`, `datacapture`, `monitor`. Versionamento ligado, bloqueio de acesso público. **Lifecycle rule** no `datacapture`: expirar objetos após 30 dias para conter custo de armazenamento.                                                    |
| `aws/sagemaker`   | `aws_sagemaker_model_package_group`; `aws_sagemaker_endpoint_configuration` com `data_capture_config` apontando para o bucket `datacapture`; `aws_sagemaker_endpoint`. (O *model* em si é criado/atualizado pelo `deploy_model.py` a partir do Registry — ver §4) |
| `aws/monitoring`  | `aws_sagemaker_data_quality_job_definition` + `aws_sagemaker_monitoring_schedule`; `aws_cloudwatch_dashboard` (latência da API, invocations/erros do endpoint, CPU/memória do ECS, métricas customizadas); `aws_cloudwatch_metric_alarm` → `aws_sns_topic`        |

Variáveis a expor: `region`, `project_name`, `environment`, `ecs_cpu` (default `256`), `ecs_memory` (default `512`),
`ecs_desired_count` (default `1`), `ecr_repository_tag`, `ticker`, `endpoint_instance_type` (default `ml.t2.medium`),
`monitor_schedule_expression` (default `cron(0 0 * * ? *)`), `alarm_email`.
Outputs: `alb_dns_name` (link da API), `ecr_repository_url`, `ecs_cluster_name`, `ecs_service_name`,
`sagemaker_endpoint_name`, `model_package_group_name`, `data_bucket`, `artifacts_bucket`.

### 8.6 Monitoramento (Fase 5)

- **SageMaker Model Monitor (qualidade de dados / drift)**: `create_baseline.py` gera o baseline a partir do dataset de
  treino; o `MonitoringSchedule` roda periodicamente sobre os dados capturados pelo Endpoint e publica violações no
  CloudWatch.
- **CloudWatch**:
    - Métricas nativas do **Endpoint** (`ModelLatency`, `Invocations`, `Invocation4XXErrors/5XX`, `OverheadLatency`).
    - Métricas nativas do **ECS/ALB** (CPU, memória, `TargetResponseTime`, `RequestCount`, `HTTPCode_Target_5XX`).
    - Métricas **customizadas** da API via EMF (`PredictionLatencyMs`, `PredictionCount`).
    - **Dashboard** consolidando tudo + **alarmes** (latência alta, erros 5XX, drift detectado) → **SNS** (e-mail).

### 8.7 CI/CD (GitHub Actions, OIDC)

| Workflow          | Gatilho                                                          | Passos                                                                                                               |
|-------------------|------------------------------------------------------------------|----------------------------------------------------------------------------------------------------------------------|
| `ci.yml`          | push / PR                                                        | `poetry sync` → `poe lint` → `poe typecheck` → `poe test_unit` → `poe test_integration` → build da imagem (sem push) |
| `ml-pipeline.yml` | manual (`workflow_dispatch`) / agendado                          | assume role OIDC → `poe ml_pipeline_run` → (opcional) `poe ml_deploy_model`                                          |
| `cd-infra.yml`    | push em `main` que toca `infra/**` / manual                      | assume role OIDC → `terraform plan` → `terraform apply`                                                              |
| `cd-app.yml`      | push em `main` que toca `src/**`, `infra/dockerfile/**` / manual | assume role OIDC → build/push no ECR → update do ECS service                                                         |

A role OIDC e a *trust policy* (restrita ao repositório/branch) são criadas pelo módulo `aws/iam`.

---

## 9. Fases de execução

> Cada fase tem **critérios de aceite** verificáveis. O implementador deve concluir uma fase antes de avançar. Ordem de
> dependência: 0 → 1 → 2 → 3 → 4 → 5 → 6 → 7 (a Fase 3 pode começar em paralelo à 2, mas o Endpoint só sobe depois de
> existir um modelo registrado).

### Fase 0 — Fundação do repositório e toolchain ✅

- [x] Criar estrutura de pastas (`src/`, `tests/unit/`, `tests/integration/`, `tests/assets/`, `infra/`, `docs/`,
  `.github/workflows/`)
- [x] `pyproject.toml` completo (§7.1) com blocos de config copiados do projeto de referência (`black`, `ruff`, `mypy`,
  `pytest`, `coverage` com `fail_under = 100`)
- [x] Tasks `poe` (§7.2) — incluindo `export_requirements_*` e tarefas `ml_*`
- [x] `script.sh` (§7.3) — dispatcher com blocos `infra:*`, `ci:*`, `cd:*`, `ml:*`
- [x] `.python-version` (3.12.10), `.gitignore`, `README.md` esqueleto
- [x] `src/shared/errors.py` — exceções tipadas do domínio/aplicação
- [x] `src/shared/logging.py` — setup de logging estruturado
- [x] `__init__.py` em todos os pacotes criados
- [x] `tests/conftest.py` — auto-tag por diretório (`unit` / `integration`)
- [x] `tests/unit/shared/errors_test.py` + `tests/unit/shared/logging_test.py` — 17 testes, 100% cobertura

**Aceite**: ✅ `poe lint` (all checks passed) · ✅ `poe typecheck` (11 files, no issues) · ✅ `poe test_unit` (17 passed, 100% coverage)

### Fase 1 — Domínio, serviços e integrações ✅

- [x] `src/domain/stock_prediction.py` — entidades ricas `StockPriceSeries` e `PricePrediction` + value objects
  `Ticker`, `ClosePrice`, `DateRange` (validação e comportamento internos, zero imports de I/O)
- [x] `src/services/StockPredictionService.py` — orquestra coleta + inferência; recebe `YFinanceClient` e
  `SageMakerEndpointClient` concretos no construtor
- [x] `src/integrations/YFinanceClient.py` — `get_history(ticker, date_range) -> StockPriceSeries`
- [x] `src/integrations/SageMakerEndpointClient.py` — `predict(series) -> float` e `endpoint_status() -> str`
- [x] `src/AppBuilder.py` — DI lazy `@property` + `override_instances(...)` para testes
- [x] `src/settings.py` — pydantic-settings (`SAGEMAKER_ENDPOINT_NAME`, `AWS_REGION`, `LOOKBACK`)
- [x] Testes unitários em `tests/unit/` para todos os módulos acima (domínio, serviço, integrations, AppBuilder,
  settings)
- [x] Fakers e mocks em `tests/assets/` (`StockPriceSeriesFaker`, `YFinanceClientMock`, `SageMakerEndpointClientMock`)

**Aceite**: ✅ `poe test_unit` (76 passed, 100% coverage) · ✅ `poe typecheck` (31 files, no issues) · ✅ `poe lint`

### Fase 2 — Modelo LSTM e SageMaker Pipeline ✅

- [x] `src/ml/hyperparameters.py` — dataclass tipada com defaults (units, layers, dropout, lr, epochs, batch_size,
  lookback)
- [x] `src/ml/model.py` — `build_lstm_model(hp: HyperParameters)` — arquitetura Keras (LSTM + Dropout + Dense)
- [x] `src/ml/preprocess.py` — entrypoint step Preprocess: yfinance → NaN → MinMaxScaler → janelas → split → S3
- [x] `src/ml/train.py` — entrypoint step TrainLSTM (script mode TF); salva `model.keras` + `scaler.joblib`
- [x] `src/ml/evaluate.py` — entrypoint step Evaluate: carrega modelo + test set → MAE/RMSE/MAPE → `evaluation.json`
- [x] `src/ml/inference.py` — `model_fn`, `input_fn`, `predict_fn`, `output_fn` para o container SageMaker TF
- [x] `src/ml/pipeline.py` — definição completa da SageMaker Pipeline (5 steps — ver §8.2)
- [x] `src/scripts/run_pipeline.py` — dispara a pipeline via SDK
- [x] Testes unitários em `tests/unit/ml/` para todos os módulos acima (59 testes, 100% cobertura)

**Resultado**: `poe test_unit` ✅ — 140 testes, 100% coverage — 2026-05-16

### Fase 3 — Infraestrutura Terraform ✅

- [x] `infra/dockerfile/Dockerfile` — multi-stage (build + runtime), Poetry, sem TF, entrypoint gunicorn
- [x] Módulo `common/metadata` — output `tags` com `project = "challenge-4-deeplearning-ia"`, `environment`, `managed_by = "terraform"`
- [x] Root module: configurar `provider "aws"` com `default_tags { tags = module.metadata.tags }` — tags aplicadas a **todos** os recursos automaticamente
- [x] Módulo `aws/iam` — roles: SageMaker exec, ECS task/exec, GitHub OIDC + trust policy
- [x] Módulo `aws/vpc` — VPC com subnets **públicas** apenas (sem NAT Gateway); ECS tasks com `assign_public_ip = true`; SageMaker jobs rodam sem `network_config`
- [x] Módulo `aws/ecr` — repositório da imagem da API
- [x] Módulo `aws/ecs` — cluster Fargate + service + ALB (healthcheck `/api/v1/health`; env var `SAGEMAKER_ENDPOINT_NAME`; cpu=256/memory=512)
- [x] Módulo `aws/s3` — buckets: `data`, `artifacts`, `datacapture`, `monitor` (versionamento + bloqueio de acesso público + SSE-AES256)
- [x] Módulo `aws/sagemaker` — Model Package Group, EndpointConfig com `data_capture_config`, Endpoint (`create_endpoint=false` por default)
- [x] Módulo `aws/monitoring` — dashboard CloudWatch, alarmes SNS (SageMaker 5XX, ECS CPU, ALB latency p99), `MonitoringSchedule`
- [x] Root module `infra/terraform/aws/` — `main.tf`, `variables.tf`, `locals.tf`, `outputs.tf`

**Resultado**: `terraform validate` ✅ limpo — 2026-05-16  
`terraform plan` requer credenciais AWS reais (falha localmente apenas na autenticação STS — código correto).

### Fase 4 — API FastAPI e deploy do modelo ✅

- [x] `src/api/schemas.py` — `PredictRequest`, `PredictResponse`, `HealthResponse` (pydantic)
- [x] `src/api/errors.py` — exception handlers mapeando exceções tipadas (`src/shared/errors.py`) → respostas HTTP
- [x] `src/api/routes.py` — `APIRouter` com `/predict`, `/health`, `/health/model`; chama `StockPredictionService`
- [x] `src/api/MetricsMiddleware.py` — mede latência por request e publica no CloudWatch via EMF
- [x] `src/api/Main.py` — `app = AppBuilder().fast_api` (entrypoint gunicorn)
- [x] Testes unitários em `tests/unit/api/` para todos os módulos acima
- [x] `tests/integration/conftest.py` + `tests/integration/api/endpoints_test.py` — `/predict`, `/health`,
  `/health/model` com SageMaker mockado, via `ASGITransport` + `LifespanManager`
- [x] `src/scripts/deploy_model.py` — aprova último pacote do Model Registry e atualiza o Endpoint
- [ ] Build/push da imagem no ECR + update do ECS service; Endpoint SageMaker apontando para pacote aprovado

**Resultado**: `poe test_unit` ✅ — 182 testes, 100% coverage; `poe test_integration` ✅ — 5 testes — 2026-05-16

### Fase 5 — Monitoramento ✅

- [x] `src/scripts/create_baseline.py` — gera baseline do Model Monitor via `DefaultModelMonitor.suggest_baseline()`
- [x] Testes unitários para `create_baseline.py` em `tests/unit/scripts/` (11 testes, 100% cobertura)
- [x] Verificado: `data_capture_config` no módulo `aws/sagemaker` — capture habilitado, 100% sampling, Input + Output
- [x] Verificado e corrigido: `MonitoringSchedule` em `aws/monitoring` — cron diário `cron(0 0 ? * * *)` (era horário)
- [ ] Executar `poe ml_baseline` para popular o baseline no bucket `monitor` — requer AWS real
- [ ] Confirmar dashboard CloudWatch — requer AWS real

**Resultado**: `poe test_unit` ✅ — 193 testes, 100% coverage — 2026-05-16

### Fase 6 — CI/CD ✅

- [x] `.github/workflows/ci.yml` — lint → typecheck → test_unit → test_integration → docker build (sem push)
- [x] `.github/workflows/ml-pipeline.yml` — assume role OIDC → `poe ml_pipeline_run`; input opcional `deploy_model`
- [x] `.github/workflows/cd-infra.yml` — OIDC → terraform init/validate/plan; apply somente em push a `main`
- [x] `.github/workflows/cd-app.yml` — OIDC → ECR login → docker build+push (sha + latest) → `ecs update-service --force-new-deployment` → wait stable
- [x] Bug corrigido: poe tasks `ml_*` usavam `python -m src.scripts.X` sem `PYTHONPATH=src`; corrigido para `python -m scripts.X` com `env = { PYTHONPATH = "src" }`
- [ ] Configurar no GitHub: secrets `OIDC_ROLE_ARN`, `SAGEMAKER_ROLE_ARN`, `TF_BACKEND_BUCKET`, `TF_VAR_ALARM_EMAIL`; variables `AWS_REGION`, `ECR_REPOSITORY_URL`, `ECS_CLUSTER`, `ECS_SERVICE`, `SAGEMAKER_ENDPOINT_NAME`, `MODEL_PACKAGE_GROUP`, `S3_ARTIFACTS_BUCKET` — requer AWS provisionado

**Resultado**: workflows criados e `poe test_unit` ✅ — 193 testes, 100% coverage — 2026-05-16

### Fase 7 — Documentação, vídeo e entrega ✅

- [x] `README.md` completo — setup local, arquitetura, endpoints, deploy, secrets/vars, teardown
- [x] `docs/arquitetura.md` — decisões de arquitetura (LSTM, SageMaker, ECS, OIDC, Clean Arch)
- [x] `docs/roteiro-video.md` — roteiro detalhado da demonstração (8 partes, ~10 min)
- [ ] Gravar o vídeo demonstrando a API em produção — requer AWS provisionado
- [ ] **`terraform destroy` após a gravação** para conter custos

**Resultado**: documentação completa — 2026-05-16

---

## 10. Checklist de entregáveis

- [ ] Código-fonte do modelo LSTM no repositório Git.
- [ ] Documentação do projeto (`README.md` + `docs/`).
- [ ] `Dockerfile` / contêiner para deploy da API.
- [ ] API em produção na AWS (link = DNS do ALB).
- [ ] Pipeline de ML (SageMaker Pipelines) funcional e versionando modelos no Registry.
- [ ] Monitoramento ativo (Model Monitor + dashboard + alarmes CloudWatch).
- [ ] CI/CD no GitHub Actions.
- [ ] Vídeo explicando o funcionamento da API.

---

## 11. Riscos, custos e teardown

- **Custo contínuo e configuração low-cost** (estimativa enquanto o stack está ativo):

  | Recurso | Configuração low-cost | Custo aprox./mês |
  |---|---|---|
  | SageMaker Real-time Endpoint | `ml.t2.medium` (1 instância) | ~$40 |
  | ECS Fargate | `cpu=256 / memory=512`, `desired_count=1` | ~$5 |
  | ALB | 1 ALB | ~$16 |
  | NAT Gateway | **eliminado** — ECS em subnet pública + SageMaker jobs sem `network_config` | $0 |
  | S3 | lifecycle 30 dias no bucket `datacapture` | <$2 |
  | CloudWatch | Métricas via EMF (sem custo de PutMetricData); logs retention=3d | <$2 |
  | Model Monitor Schedule | `cron(0 0 * * ? *)` — diário (não horário) | ~$1/execução |
  | **Total estimado** | | **~$65/mês** |

  **Rodar `./script.sh infra:destroy` imediatamente após a gravação do vídeo** — os maiores custos (Endpoint + ALB) param instantaneamente.
- **yfinance sem internet**: SageMaker jobs rodam **sem `network_config`** — usam rede gerenciada do SageMaker, que já tem acesso à internet. Nenhum NAT Gateway necessário.
- **Tamanho da imagem**: a imagem da API **não** deve incluir TensorFlow (inferência é no Endpoint) — manter o
  `Dockerfile` exportando só o grupo principal.
- **Estado do Terraform**: o projeto de referência usa workspaces com estado local; considerar um backend S3 + DynamoDB
  para trabalho em grupo (decisão opcional, registrar no README se adotado).

---

## 12. Parâmetros a definir antes de implementar

| Parâmetro              | Sugestão padrão                        | Observação                                      |
|------------------------|----------------------------------------|-------------------------------------------------|
| Ticker da ação         | `AAPL`                                 | Qualquer ação líquida; fixar em `var.ticker`    |
| Intervalo de dados     | `2010-01-01` → data atual              | Mais histórico = melhor para LSTM               |
| `lookback` / `horizon` | 60 / 1                                 | Janela de 60 dias prevendo o próximo fechamento |
| Região AWS             | `us-east-1`                            | Consistente com o projeto de referência         |
| `environment`          | `dev`                                  | Workspace do Terraform                          |
| Threshold de aprovação | MAPE ≤ 0.10 (ajustar após 1ª execução) | Usado no `ConditionStep`                        |
| Instância do Endpoint  | `ml.t2.medium`                         | Instância mais barata compatível com TF; ~$0.056/hr |
| ECS cpu / memory       | `256` / `512`                          | Mínimo para FastAPI + boto3; `desired_count=1`  |
| Monitor schedule       | `cron(0 0 * * ? *)`                    | Diário (reduz custo vs. horário)                |
| E-mail dos alarmes     | (definir)                              | Assinatura do tópico SNS                        |

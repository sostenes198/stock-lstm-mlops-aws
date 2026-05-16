# Decisões de Arquitetura — Challenge 4

## 1. Visão geral do fluxo de dados

```
yfinance (histórico) ──► SageMaker Pipeline ──► Model Registry
                                                      │
                                              deploy (aprovação manual)
                                                      │
Cliente HTTP ──► ALB ──► ECS/FastAPI ──► SageMaker Endpoint ──► previsão
                              │
                     MetricsMiddleware ──► CloudWatch (latência, erros)
                                                │
                                         S3 DataCapture
                                                │
                                        Model Monitor ──► violações no CW
```

---

## 2. Modelo — LSTM

**Por que LSTM e não outro modelo?**

O enunciado exige explicitamente deep learning com séries temporais de preços de ações. LSTM é a arquitetura canônica
para esse domínio: captura dependências de longo prazo sem a limitação de janela fixa dos modelos ARIMA, e escala melhor
que Transformers para sequências curtas (60 dias).

**Arquitetura escolhida:**

```
Input (60, 1)
  └─► LSTM(128, return_sequences=True)
        └─► Dropout(0.2)
              └─► LSTM(64)
                    └─► Dropout(0.2)
                          └─► Dense(1)   # preço de fechamento desnormalizado
```

- Duas camadas LSTM empilhadas capturam padrões em múltiplas escalas temporais.
- Dropout (0.2) reduz overfitting sem prejudicar a capacidade do modelo.
- Janela de 60 dias (~3 meses de pregão) cobre ciclos sazonais curtos.
- `MinMaxScaler` normaliza os preços para `[0, 1]`; a inversão acontece no `inference.py`, dentro do endpoint.

---

## 3. Infraestrutura de serving

### SageMaker Real-time Endpoint (vs Lambda vs EC2 vs ECS)

| Opção                  | Por que não                                                                          |
|------------------------|--------------------------------------------------------------------------------------|
| Lambda                 | Limite de 10 GB de memória e 15 min; TensorFlow + modelo pesam >500 MB               |
| EC2                    | Gerenciamento de SO, escalabilidade manual, sem integração nativa com Model Registry |
| ECS (FastAPI com TF)   | Imagem gigante (~3 GB), ECS não tem Model Monitor nativo                             |
| **SageMaker Endpoint** | Integrado ao Registry, DataCapture, Model Monitor e métricas nativas no CloudWatch   |

O SageMaker Endpoint permite que a **imagem FastAPI fique leve** (sem TensorFlow): ela apenas empacota o JSON e chama
`InvokeEndpoint`. O TensorFlow fica encapsulado no container gerenciado do SageMaker.

### ECS Fargate (vs EC2 ou App Runner)

- Serverless de containers: sem gerenciamento de instâncias EC2.
- `cpu=256 / memory=512` é suficiente para FastAPI + boto3 (~$5/mês).
- Subnet pública com `assign_public_ip = true` elimina NAT Gateway (~$35/mês de economia).
- ALB na frente garante health check e futuro TLS.

### Sem NAT Gateway

A configuração usa apenas subnets públicas. Os containers no ECS recebem IP público diretamente. Em produção real seria
preferível subnets privadas + NAT, mas o custo de NAT (~$35/mês) não se justifica para um projeto de demonstração.

---

## 4. API — FastAPI com Clean Architecture pragmática

A camada de aplicação segue uma versão simplificada de Clean Architecture:

```
api/routes.py          ← HTTP (entrada/saída)
    │
services/StockPredictionService.py   ← regras de negócio, sem I/O
    │
integrations/{YFinanceClient, SageMakerEndpointClient}   ← I/O externo
    │
domain/stock_prediction.py           ← entidades ricas, zero dependências
```

**Por que não ports & adapters completo?**  
O projeto tem exatamente dois clientes externos fixos (yfinance + SageMaker). Abstrair interfaces formais adicionaria ~
150 linhas de código sem benefício testável — os mocks são injetados diretamente via `AppBuilder.override_instances()`.

**AppBuilder (DI factory)**  
Lazy init com `@property` + `override_instances()` para testes. Isso elimina um framework de DI (FastAPI Depends,
dependency-injector) sem perder testabilidade.

**MetricsMiddleware**  
`BaseHTTPMiddleware` que mede latência de cada request e publica no CloudWatch via `put_metric_data`. Erros no
CloudWatch nunca quebram a resposta ao cliente (`try/except` silencioso).

---

## 5. SageMaker Pipeline — 5 etapas

```
Preprocess ──► TrainLSTM ──► Evaluate ──► CheckMetrics ──► RegisterModel
                                               │
                                        MAPE > 15%? → falha (modelo não registrado)
```

- **ConditionStep** (`CheckMetrics`) impede o registro de modelos ruins automaticamente.
- O modelo vai para o Registry com status `PendingManualApproval` — a aprovação é explícita via `deploy_model.py` ou via
  console.
- Isso implementa o padrão **human-in-the-loop** antes do deploy em produção.

---

## 6. CI/CD — GitHub Actions com OIDC

**Por que OIDC e não chaves de acesso estáticas?**  
Chaves estáticas (`AWS_ACCESS_KEY_ID`) têm validade indefinida e podem vazar em logs. OIDC emite tokens temporários (~
1h) vinculados ao repositório e branch específico, conforme a trust policy criada pelo módulo `aws/iam`.

**Quatro workflows independentes:**

| Workflow          | Gatilho                 | Responsabilidade    |
|-------------------|-------------------------|---------------------|
| `ci.yml`          | Todo push/PR            | Qualidade de código |
| `cd-app.yml`      | Push em `main` (src/)   | Deploy da API       |
| `cd-infra.yml`    | Push em `main` (infra/) | Infra imutável      |
| `ml-pipeline.yml` | Manual / semanal        | Retreino do modelo  |

Separar `cd-app` e `cd-infra` evita o antipadrão de re-aplicar toda a infra a cada mudança de código da API.

---

## 7. Monitoramento — Model Monitor + CloudWatch

**DataCapture** (configurado no `EndpointConfig`) salva 100% das requisições e respostas em S3. O **Model Monitor** roda
diariamente, compara os dados capturados com o baseline (gerado por `create_baseline.py`) e publica violações de
distribuição no CloudWatch.

**Alarmes configurados:**

| Alarme           | Métrica                     | Threshold           |
|------------------|-----------------------------|---------------------|
| SageMaker errors | `Invocation5XXErrors`       | >5 em 5 min         |
| ECS CPU          | `CPUUtilization`            | >80% por 2 períodos |
| ALB 5XX          | `HTTPCode_Target_5XX_Count` | >10 em 1 min        |
| ALB p99 latência | `TargetResponseTime` p99    | >5s por 2 períodos  |

Todos os alarmes disparam para um tópico SNS com assinatura de e-mail.

---

## 8. Segurança

- Buckets S3 com bloqueio de acesso público + SSE-AES256.
- Lifecycle rule no bucket `datacapture`: expirar objetos após 30 dias (evita acúmulo de custo).
- OIDC role com trust policy restrita a `repo:<org>/<repo>:ref:refs/heads/main`.
- Nenhuma credencial AWS no código ou nos logs.
- `pip-audit` na task `poe audit` detecta CVEs nas dependências.

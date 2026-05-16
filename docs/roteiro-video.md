# Roteiro do Vídeo — Tech Challenge Fase 4

**Duração estimada:** 8–12 minutos  
**Ferramenta sugerida:** OBS Studio (gravação de tela) + câmera opcional

---

## Checklist pré-gravação

- [ ] `terraform apply` concluído — ALB DNS disponível
- [ ] Pipeline de treino executada — modelo registrado no Model Registry
- [ ] `poe ml_deploy_model` executado — endpoint `InService`
- [ ] Baseline do Model Monitor gerado
- [ ] `create_monitoring_schedule=true` aplicado no Terraform
- [ ] Dashboard CloudWatch carregado no browser
- [ ] Terminal aberto na raiz do projeto
- [ ] Postman / curl / httpie pronto com o DNS do ALB

---

## Parte 1 — Introdução (1 min)

> "Olá, este é o Tech Challenge Fase 4 da Pós-Tech FIAP ML Engineering.  
> O objetivo é construir uma API de previsão de preço de ações usando uma rede LSTM,  
> com pipeline de ML no SageMaker, deploy automatizado via CI/CD e monitoramento ativo."

**Mostrar:** diagrama de arquitetura do `README.md` ou `docs/arquitetura.md`

Mencionar as tecnologias:
- Modelo LSTM (TensorFlow/Keras) treinado no SageMaker
- FastAPI em ECS Fargate, atrás de ALB
- SageMaker Pipelines + Model Registry
- Model Monitor + CloudWatch
- GitHub Actions com OIDC (sem chaves estáticas)

---

## Parte 2 — Repositório e estrutura (1 min)

**Mostrar no terminal:**
```bash
# Estrutura do projeto
ls src/
ls infra/terraform/aws/modules/aws/
ls .github/workflows/
```

**Mostrar no GitHub:**
- Aba "Actions" → workflows disponíveis
- Arquivo `ci.yml` — etapas do CI

---

## Parte 3 — Testes e qualidade (1 min)

**Executar no terminal:**
```bash
poetry run poe test_unit
```

**Mostrar:**
- 193 testes passando
- 100% de cobertura de branches
- Output do coverage report

Mencionar: testes unitários com mocks, testes de integração com `ASGITransport` + `LifespanManager` (sem AWS real).

---

## Parte 4 — Infraestrutura (Terraform) (1 min)

**Mostrar no AWS Console:**
- ECS Cluster → Service → Task rodando
- ECR → repositório com a imagem da API
- S3 → buckets: `data`, `artifacts`, `datacapture`, `monitor`
- IAM → role do GitHub OIDC

**Mostrar no terminal (opcional):**
```bash
cd infra/terraform/aws
terraform output
```

---

## Parte 5 — SageMaker Pipeline (2 min)

**Mostrar no AWS Console (SageMaker → Pipelines):**
- Pipeline `challenge-4-lstm-pipeline` com execução concluída
- Etapas: Preprocess → TrainLSTM → Evaluate → CheckMetrics → RegisterModel
- Clicar em cada etapa e mostrar os logs/métricas

**Mostrar no SageMaker → Model Registry:**
- Grupo `challenge-4-lstm-models`
- Pacote com status `Approved`
- Métricas de avaliação (MAE, RMSE, MAPE)

---

## Parte 6 — API em produção (2 min)

**Executar no terminal (substituir `<alb-dns>` pelo DNS real):**

```bash
# Health check
curl http://<alb-dns>/api/v1/health
# → {"status":"ok"}

# Readiness (modelo)
curl http://<alb-dns>/api/v1/health/model
# → {"status":"InService"}

# Previsão
curl -X POST http://<alb-dns>/api/v1/predict \
  -H "Content-Type: application/json" \
  -d '{"ticker":"PETR4.SA","start_date":"2023-01-01","end_date":"2024-01-01"}'
# → {"ticker":"PETR4.SA","predicted_close":38.74,...}
```

**Mostrar:** resposta com `predicted_close`, `prediction_date` e `model_version`.

**Testar erro (422):**
```bash
curl -X POST http://<alb-dns>/api/v1/predict \
  -H "Content-Type: application/json" \
  -d '{"ticker":"  ","start_date":"2023-01-01","end_date":"2024-01-01"}'
# → 422 Unprocessable Entity
```

---

## Parte 7 — Monitoramento (2 min)

**Mostrar no AWS Console (CloudWatch → Dashboards):**
- Dashboard `challenge-4-...-dashboard`
- Widget: SageMaker — Invocations & Errors (pico das requisições anteriores)
- Widget: ECS — CPU & Memory
- Widget: ALB — Request Count & Latency

**Mostrar CloudWatch → Alarms:**
- Alarmes configurados (estado OK ou ALARM)

**Mostrar SageMaker → Model Monitor:**
- MonitoringSchedule com status `Scheduled`
- Execução mais recente e resultado

---

## Parte 8 — CI/CD no GitHub Actions (1 min)

**Mostrar no GitHub → Actions:**
- Workflow `ci.yml` — execução verde (lint, typecheck, testes, docker build)
- Workflow `cd-app.yml` — execução mais recente (build ECR → ECS deploy)
- Mostrar que não há `AWS_ACCESS_KEY_ID` nos secrets — apenas `OIDC_ROLE_ARN`

---

## Parte 9 — Encerramento (30 s)

> "O projeto cobre o ciclo completo de MLOps:  
> do treino automatizado no SageMaker, passando pelo Model Registry com aprovação manual,  
> até o serving via FastAPI com monitoramento ativo de drift e CI/CD sem credenciais estáticas.  
> Obrigado!"

---

## Pós-gravação — Teardown

```bash
# Destruir toda a infraestrutura para evitar custos contínuos
./script.sh infra:destroy
```

> Lembrar de esvaziar os buckets S3 e o ECR antes do destroy,
> ou usar `force_destroy = true` no Terraform (adicionar nas variáveis se necessário).

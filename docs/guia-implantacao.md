# Guia de Implantação em Produção — Do Zero ao Ar

Este guia cobre **tudo** que precisa ser feito uma única vez para ter o projeto rodando na AWS com CI/CD ativo.  
Siga as fases em ordem. Cada fase tem um critério de "pronto" antes de avançar.

---

## Visão geral do que vai acontecer

```
[A] Ferramentas locais
[B] Conta AWS — usuário bootstrap + CLI
[C] Bucket de estado do Terraform
[D] terraform apply — provisiona toda a infra
[E] GitHub — secrets, variables, permissão extra
[F] Primeiro push → CI verde + imagem no ECR
[G] Pipeline de ML → modelo treinado no Registry
[H] Deploy do modelo → SageMaker Endpoint InService
[I] Baseline do Model Monitor
[J] Habilitar monitoring schedule
[K] Verificação final (smoke test)
[L] Gravar o vídeo
[M] Teardown (após o vídeo)
```

Tempo estimado: **2–3 horas** (excluindo o tempo de treino da pipeline, ~30 min).

---

## A — Ferramentas locais

Instale o que ainda não tiver:

```bash
# Python 3.12 via pyenv (Windows: pyenv-win)
pyenv install 3.12.10
pyenv local 3.12.10

# Poetry
pip install pipx && pipx install poetry

# AWS CLI v2
# → https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html

# Terraform >= 1.6
# → https://developer.hashicorp.com/terraform/install

# Docker Desktop
# → https://www.docker.com/products/docker-desktop/

# Git (se ainda não tiver)
# → https://git-scm.com/downloads
```

**Verifique:**

```bash
python --version      # 3.12.x
poetry --version      # 2.x
aws --version         # aws-cli/2.x
terraform --version   # >= 1.6
docker --version      # >= 24
```

---

## B — Conta AWS — Usuário bootstrap

> Este usuário é usado **apenas para o primeiro `terraform apply`** (fase D).  
> Após isso, o GitHub Actions assume uma role via OIDC — sem chaves estáticas.

### B.1 — Criar o usuário no console AWS

1. Acesse **IAM → Users → Create user**
2. Nome: `challenge-4-bootstrap`
3. **Não** habilite acesso ao console AWS
4. Em _Permissions_: **Attach policies directly** → `AdministratorAccess`
   > Para um projeto real usaríamos uma política restrita. Para este desafio, AdministratorAccess agiliza o processo.
5. Clique em **Create user**

### B.2 — Criar chaves de acesso

1. Abra o usuário recém-criado → aba **Security credentials**
2. **Create access key** → _Command Line Interface (CLI)_
3. Anote: `Access key ID` e `Secret access key`  
   ⚠️ Você só verá a secret key uma vez — copie agora.

### B.3 — Configurar o AWS CLI localmente

```bash
aws configure --profile challenge-4
# AWS Access Key ID:     <Access key ID copiado>
# AWS Secret Access Key: <Secret access key copiado>
# Default region name:   us-east-1
# Default output format: json

# Testar
aws sts get-caller-identity --profile challenge-4
# Deve retornar: { "Account": "123456789012", "Arn": "arn:aws:iam::...:user/challenge-4-bootstrap" }
```

Exporte o perfil para a sessão atual:

```bash
export AWS_PROFILE=challenge-4
# (Windows PowerShell: $env:AWS_PROFILE = "challenge-4")
```

---

## C — Bucket de estado do Terraform

O Terraform precisa de um bucket S3 para armazenar o estado. Crie-o **antes** do `terraform apply`:

```bash
# Escolha um nome único (globalmente) para o bucket
export TF_STATE_BUCKET="challenge-4-tfstate-$(aws sts get-caller-identity --query Account --output text)"

aws s3api create-bucket \
  --bucket "$TF_STATE_BUCKET" \
  --region us-east-1

# Habilitar versionamento (obrigatório para uso seguro do Terraform)
aws s3api put-bucket-versioning \
  --bucket "$TF_STATE_BUCKET" \
  --versioning-configuration Status=Enabled

# Bloquear acesso público
aws s3api put-public-access-block \
  --bucket "$TF_STATE_BUCKET" \
  --public-access-block-configuration \
    "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true"

echo "Bucket de estado criado: $TF_STATE_BUCKET"
```

---

## D — Primeiro `terraform apply`

### D.1 — Clonar e instalar dependências

```bash
git clone https://github.com/<sua-org>/challenge-4-deeplearning-ia.git
cd challenge-4-deeplearning-ia

# Instalar dependências de dev (lint, testes)
poetry install --with dev
```

### D.2 — Verificar o projeto localmente

```bash
poetry run poe lint
poetry run poe typecheck
poetry run poe test_unit
poetry run poe test_integration
# Todos devem passar. Se algum falhar, não avance.
```

### D.3 — Inicializar o Terraform

```bash
cd infra/terraform/aws

terraform init \
  -backend-config="bucket=${TF_STATE_BUCKET}" \
  -backend-config="key=challenge-4-deeplearning-ia/terraform.tfstate" \
  -backend-config="region=us-east-1"
```

### D.4 — Planejar

```bash
terraform plan \
  -var="github_org=<sua-org-no-github>" \
  -var="github_repo=challenge-4-deeplearning-ia" \
  -var="alarm_email=<seu-email>"
```

Leia o plano. Você deve ver ~40–50 recursos a criar (VPC, subnets, ECS, ECR, SageMaker, S3, IAM, CloudWatch...).

### D.5 — Aplicar

```bash
terraform apply -auto-approve \
  -var="github_org=<sua-org-no-github>" \
  -var="github_repo=challenge-4-deeplearning-ia" \
  -var="alarm_email=<seu-email>"

# Aguardar ~3–5 minutos
```

### D.6 — Capturar os outputs

```bash
terraform output -json > /tmp/tf-outputs.json
cat /tmp/tf-outputs.json

# Anotar os valores que serão usados nas próximas fases:
terraform output -raw alb_dns_name
terraform output -raw ecr_repository_url
terraform output -raw ecs_cluster_name
terraform output -raw ecs_service_name
terraform output -raw github_oidc_role_arn
terraform output -raw sagemaker_role_arn
terraform output -raw sagemaker_endpoint_name
terraform output -raw model_package_group_name
terraform output -raw artifacts_bucket_name
```

**Pronto da fase D:** Terraform termina sem erros, todos os outputs retornam valores.

---

## E — GitHub — Secrets, Variables e permissão extra

### E.1 — Dar ao role OIDC permissão para rodar o Terraform

O role OIDC criado pelo Terraform tem permissões restritas (ECR, ECS, SageMaker).  
Para que o workflow `cd-infra.yml` consiga rodar `terraform apply`, o role precisa de permissões mais amplas:

```bash
# Pegue o ARN do role OIDC
OIDC_ROLE_ARN=$(cd infra/terraform/aws && terraform output -raw github_oidc_role_arn)
OIDC_ROLE_NAME=$(echo "$OIDC_ROLE_ARN" | cut -d'/' -f2)

# Anexar AdministratorAccess ao role
aws iam attach-role-policy \
  --role-name "$OIDC_ROLE_NAME" \
  --policy-arn "arn:aws:iam::aws:policy/AdministratorAccess"

echo "Permissão Terraform adicionada ao role: $OIDC_ROLE_NAME"
```

> O role já é protegido pela trust policy OIDC (só o repositório GitHub pode assumí-lo).

### E.2 — Confirmar e-mail do SNS

Você receberá um e-mail da AWS com assunto **"AWS Notification - Subscription Confirmation"**.  
**Clique em "Confirm subscription"** para ativar os alarmes por e-mail.

### E.3 — Configurar Secrets no GitHub

Acesse: **GitHub → seu repositório → Settings → Secrets and variables → Actions → Secrets**

| Nome do Secret       | Valor                                        |
|----------------------|----------------------------------------------|
| `OIDC_ROLE_ARN`      | `terraform output -raw github_oidc_role_arn` |
| `SAGEMAKER_ROLE_ARN` | `terraform output -raw sagemaker_role_arn`   |
| `TF_BACKEND_BUCKET`  | valor de `$TF_STATE_BUCKET` (fase C)         |
| `TF_VAR_ALARM_EMAIL` | seu e-mail                                   |

### E.4 — Configurar Variables no GitHub

Acesse: **GitHub → Settings → Secrets and variables → Actions → Variables**

| Nome da Variable          | Valor                                            |
|---------------------------|--------------------------------------------------|
| `AWS_REGION`              | `us-east-1`                                      |
| `ECR_REPOSITORY_URL`      | `terraform output -raw ecr_repository_url`       |
| `ECS_CLUSTER`             | `terraform output -raw ecs_cluster_name`         |
| `ECS_SERVICE`             | `terraform output -raw ecs_service_name`         |
| `SAGEMAKER_ENDPOINT_NAME` | `terraform output -raw sagemaker_endpoint_name`  |
| `MODEL_PACKAGE_GROUP`     | `terraform output -raw model_package_group_name` |
| `S3_ARTIFACTS_BUCKET`     | `terraform output -raw artifacts_bucket_name`    |

**Pronto da fase E:** Todos os secrets e variables preenchidos. E-mail SNS confirmado.

---

## F — Primeiro push → CI verde + imagem no ECR

### F.1 — Fazer push do código

```bash
# Voltar para a raiz do projeto
cd ../../..   # (se ainda estiver em infra/terraform/aws)

git add .
git commit -m "feat: projeto completo challenge-4"
git push origin main
```

### F.2 — Acompanhar os workflows no GitHub Actions

Acesse **GitHub → Actions** e observe:

1. **`CI`** — dispara imediatamente. Deve passar em ~5–8 min:
    - lint ✅ → typecheck ✅ → test_unit ✅ → test_integration ✅ → docker build ✅

2. **`CD — App`** — dispara em seguida (push a `main` tocou `src/`). Deve passar em ~3–5 min:
    - ECR login ✅ → docker build ✅ → push ✅ → ECS force deploy ✅ → wait stable ✅

### F.3 — Verificar que o ECS está rodando

```bash
ECS_CLUSTER=$(cd infra/terraform/aws && terraform output -raw ecs_cluster_name)
ECS_SERVICE=$(cd infra/terraform/aws && terraform output -raw ecs_service_name)

aws ecs describe-services \
  --cluster "$ECS_CLUSTER" \
  --services "$ECS_SERVICE" \
  --query "services[0].{Status:status,Running:runningCount,Desired:desiredCount}"
# Esperado: { "Status": "ACTIVE", "Running": 1, "Desired": 1 }
```

### F.4 — Testar o health check da API

```bash
ALB_DNS=$(cd infra/terraform/aws && terraform output -raw alb_dns_name)

curl http://${ALB_DNS}/api/v1/health
# → {"status":"ok"}

curl http://${ALB_DNS}/api/v1/health/model
# → {"status":"EndpointNotFound"} ou similar — normal, o endpoint ainda não existe
```

**Pronto da fase F:** CI verde, imagem no ECR, ECS running 1/1, `/api/v1/health` retorna 200.

---

## G — Pipeline de ML → treinamento do modelo

### G.1 — Instalar dependências da pipeline

```bash
poetry install --with pipeline
```

### G.2 — Exportar variáveis de ambiente

```bash
export AWS_REGION=us-east-1
export SAGEMAKER_ROLE_ARN=$(cd infra/terraform/aws && terraform output -raw sagemaker_role_arn)
export MODEL_PACKAGE_GROUP=$(cd infra/terraform/aws && terraform output -raw model_package_group_name)
export SAGEMAKER_ENDPOINT_NAME=$(cd infra/terraform/aws && terraform output -raw sagemaker_endpoint_name)
export S3_ARTIFACTS_BUCKET=$(cd infra/terraform/aws && terraform output -raw artifacts_bucket_name)
```

### G.3 — Disparar a pipeline

```bash
poetry run poe ml_pipeline_run
# Ou via script: ./script.sh ml:pipeline:run
```

A pipeline roda no SageMaker (~20–40 minutos). Você pode acompanhar em:
**AWS Console → SageMaker → Pipelines → challenge-4-lstm-pipeline → Executions**

Etapas esperadas:

```
Preprocess    ✅ (~3 min)
TrainLSTM     ✅ (~15–25 min)
Evaluate      ✅ (~3 min)
CheckMetrics  ✅ (MAPE ≤ 15%?)
RegisterModel ✅ (status: PendingManualApproval)
```

> Se `CheckMetrics` reprovar: o MAPE do modelo ficou acima do threshold. Verifique os logs da etapa `Evaluate`.  
> Ajuste os hiperparâmetros em `src/ml/hyperparameters.py` e re-execute.

### G.4 — Verificar o registro no Model Registry

**AWS Console → SageMaker → Model Registry → challenge-4-lstm-models**

Deve aparecer um pacote com status **PendingManualApproval**.

**Pronto da fase G:** Pipeline concluída com sucesso, pacote registrado no Model Registry.

---

## H — Deploy do modelo → SageMaker Endpoint

### H.1 — Aprovar o pacote e criar o endpoint

```bash
poetry run poe ml_deploy_model
# Ou: ./script.sh ml:deploy
```

Este comando:

1. Busca o último pacote com status `PendingManualApproval`
2. Muda o status para `Approved`
3. Cria um Model + EndpointConfig + Endpoint no SageMaker

Acompanhe em: **AWS Console → SageMaker → Endpoints**  
O endpoint demora ~5–10 minutos para ficar `InService`.

### H.2 — Verificar

```bash
aws sagemaker describe-endpoint \
  --endpoint-name "$SAGEMAKER_ENDPOINT_NAME" \
  --query "EndpointStatus"
# Esperado: "InService"
```

### H.3 — Informar o Terraform sobre o endpoint

Agora que o endpoint existe, faça o Terraform gerenciá-lo:

```bash
cd infra/terraform/aws

terraform apply -auto-approve \
  -var="github_org=<sua-org>" \
  -var="github_repo=challenge-4-deeplearning-ia" \
  -var="alarm_email=<seu-email>" \
  -var="create_endpoint=true"
```

### H.4 — Testar a previsão

```bash
curl -X POST http://${ALB_DNS}/api/v1/predict \
  -H "Content-Type: application/json" \
  -d '{"ticker":"PETR4.SA","start_date":"2023-01-01","end_date":"2024-01-01"}'

# Resposta esperada:
# {
#   "ticker": "PETR4.SA",
#   "predicted_close": 38.74,
#   "prediction_date": "2024-01-02",
#   "model_version": "challenge-4-lstm-models/1"
# }
```

**Pronto da fase H:** `/api/v1/health/model` retorna `{"status":"InService"}`, `/api/v1/predict` retorna previsão.

---

## I — Baseline do Model Monitor

### I.1 — Identificar o dataset de treino gerado pela pipeline

```bash
# O step Preprocess salva os dados de treino no bucket de artefatos
BASELINE_DATA_URI="s3://${S3_ARTIFACTS_BUCKET}/preprocess/train.csv"

# Verificar que o arquivo existe
aws s3 ls "$BASELINE_DATA_URI"
```

> Se o arquivo não aparecer: a pipeline usou um caminho diferente. Verifique os outputs do step `Preprocess`  
> em **SageMaker → Pipelines → Executions → Preprocess → Output**.

### I.2 — Exportar variáveis adicionais

```bash
MONITOR_BUCKET=$(cd infra/terraform/aws && terraform output -raw artifacts_bucket_name | sed 's/artifacts/monitor/')
# Ou busque diretamente — o bucket monitor tem "monitor" no nome
# Verifique: aws s3 ls | grep monitor

export BASELINE_DATA_URI
export MONITOR_OUTPUT_URI="s3://${MONITOR_BUCKET}/baseline"
export BASELINE_JOB_NAME="challenge-4-baseline-$(date +%Y%m%d)"
```

### I.3 — Gerar o baseline

```bash
poetry run poe ml_baseline
# Ou: ./script.sh ml:baseline
```

O job roda no SageMaker (~10–15 min). Acompanhe em: **SageMaker → Processing Jobs**

Ao terminar, dois arquivos devem existir em S3:

```bash
aws s3 ls "s3://${MONITOR_BUCKET}/baseline/"
# constraints.json
# statistics.json
```

**Pronto da fase I:** `constraints.json` e `statistics.json` existem no bucket monitor.

---

## J — Habilitar o Monitoring Schedule

Agora que o baseline existe, habilite o schedule diário:

```bash
cd infra/terraform/aws

terraform apply -auto-approve \
  -var="github_org=<sua-org>" \
  -var="github_repo=challenge-4-deeplearning-ia" \
  -var="alarm_email=<seu-email>" \
  -var="create_endpoint=true" \
  -var="create_monitoring_schedule=true"
```

Verificar:

```bash
aws sagemaker describe-monitoring-schedule \
  --monitoring-schedule-name "challenge-4-dev-monitor-schedule" \
  --query "MonitoringScheduleStatus"
# Esperado: "Scheduled"
```

**Pronto da fase J:** MonitoringSchedule com status `Scheduled`.

---

## K — Verificação final

Execute todos os testes de aceitação:

```bash
ALB_DNS=$(cd infra/terraform/aws && terraform output -raw alb_dns_name)

# 1. Liveness
curl -s http://${ALB_DNS}/api/v1/health
# → {"status":"ok"}

# 2. Readiness (modelo)
curl -s http://${ALB_DNS}/api/v1/health/model
# → {"status":"InService"}

# 3. Previsão válida
curl -s -X POST http://${ALB_DNS}/api/v1/predict \
  -H "Content-Type: application/json" \
  -d '{"ticker":"PETR4.SA","start_date":"2023-01-01","end_date":"2024-01-01"}' \
  | python3 -m json.tool

# 4. Erro 422 — ticker vazio
curl -s -o /dev/null -w "%{http_code}" -X POST http://${ALB_DNS}/api/v1/predict \
  -H "Content-Type: application/json" \
  -d '{"ticker":"  ","start_date":"2023-01-01","end_date":"2024-01-01"}'
# → 422

# 5. Erro 404 — ticker inválido
curl -s -o /dev/null -w "%{http_code}" -X POST http://${ALB_DNS}/api/v1/predict \
  -H "Content-Type: application/json" \
  -d '{"ticker":"INEXISTENTE999","start_date":"2023-01-01","end_date":"2024-01-01"}'
# → 404
```

**Verificar no console AWS:**

- **CloudWatch → Dashboards → challenge-4-dev-dashboard** — widgets com dados
- **CloudWatch → Alarms** — alarmes em estado OK
- **GitHub Actions** — `CI` verde nos últimos commits

---

## Resumo: o que roda onde

| Ação                                     | Onde rodar                                                  | Quando                                         |
|------------------------------------------|-------------------------------------------------------------|------------------------------------------------|
| `terraform apply` (bootstrap)            | Local (sua máquina)                                         | Primeira vez e mudanças de infra               |
| `poe ml_pipeline_run`                    | Local ou `ml-pipeline.yml` (manual)                         | Para treinar novo modelo                       |
| `poe ml_deploy_model`                    | Local ou `ml-pipeline.yml` (input `deploy_model=true`)      | Após pipeline bem-sucedida                     |
| `poe ml_baseline`                        | Local                                                       | Uma única vez (ou após retreino significativo) |
| `poe test_unit` + `poe test_integration` | Local (desenvolvimento) + `ci.yml` (automático)             | A cada mudança de código                       |
| Build + push ECR + ECS deploy            | `cd-app.yml` (automático em push a `main`)                  | A cada merge na main                           |
| `terraform apply` (mudanças infra)       | `cd-infra.yml` (automático em push a `main` com `infra/**`) | A cada mudança de infra                        |

---

## M — Teardown (após gravar o vídeo)

> ⚠️ O stack custa ~$45–55/mês enquanto estiver ativo. Destrua logo após o vídeo.

### M.1 — Esvaziar buckets S3 (obrigatório antes do destroy)

```bash
# Listar buckets do projeto
aws s3 ls | grep challenge-4

# Esvaziar cada bucket (substitua os nomes reais)
for bucket in $(aws s3 ls | grep challenge-4 | awk '{print $3}'); do
  echo "Esvaziando $bucket..."
  aws s3 rm "s3://${bucket}" --recursive
done
```

### M.2 — Apagar imagens do ECR

```bash
ECR_URL=$(cd infra/terraform/aws && terraform output -raw ecr_repository_url)
ECR_REPO=$(echo "$ECR_URL" | cut -d'/' -f2)
ECR_REGISTRY=$(echo "$ECR_URL" | cut -d'/' -f1)
ACCOUNT_ID=$(echo "$ECR_REGISTRY" | cut -d'.' -f1)

# Listar e apagar todas as imagens
aws ecr list-images \
  --repository-name "$ECR_REPO" \
  --query 'imageIds[*]' \
  --output json | \
  xargs -I{} aws ecr batch-delete-image \
    --repository-name "$ECR_REPO" \
    --image-ids {} 2>/dev/null || true
```

### M.3 — Destruir a infraestrutura

```bash
cd infra/terraform/aws

terraform destroy -auto-approve \
  -var="github_org=<sua-org>" \
  -var="github_repo=challenge-4-deeplearning-ia" \
  -var="alarm_email=<seu-email>" \
  -var="create_endpoint=true" \
  -var="create_monitoring_schedule=true"
```

### M.4 — Apagar o bucket de estado

```bash
aws s3 rm "s3://${TF_STATE_BUCKET}" --recursive
aws s3api delete-bucket --bucket "$TF_STATE_BUCKET" --region us-east-1
```

### M.5 — Deletar o usuário bootstrap (opcional mas recomendado)

```bash
# No console AWS: IAM → Users → challenge-4-bootstrap
# → Security credentials → Delete access keys
# → Delete user
```

---

## Referência rápida — comandos do dia a dia

```bash
# Rodar CI completo local
./script.sh ci:all

# Ver outputs do Terraform
cd infra/terraform/aws && terraform output

# Verificar status do ECS
aws ecs describe-services \
  --cluster $(terraform output -raw ecs_cluster_name) \
  --services $(terraform output -raw ecs_service_name) \
  --query "services[0].{Status:status,Running:runningCount}"

# Verificar status do endpoint SageMaker
aws sagemaker describe-endpoint \
  --endpoint-name $(terraform output -raw sagemaker_endpoint_name) \
  --query "{Status:EndpointStatus}"

# Forçar novo deploy da API manualmente
aws ecs update-service \
  --cluster $(terraform output -raw ecs_cluster_name) \
  --service $(terraform output -raw ecs_service_name) \
  --force-new-deployment

# Ver logs do ECS (últimos 5 min)
aws logs tail /ecs/challenge-4-dev-api --since 5m --follow
```

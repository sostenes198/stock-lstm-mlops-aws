# Guia de Implantação em Produção — Do Zero ao Ar

Este guia cobre **tudo** que precisa ser feito para ter o projeto rodando na AWS com CI/CD ativo.  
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
[G] Treinamento local → modelo publicado no S3
[H] Verificação final (smoke test)
[I] Teardown (após o vídeo)
[J] Roteiro de limpeza completa / Terraform destroy
```

Tempo estimado: **1,5–2,5 horas** (excluindo o tempo de treino local, ~10–30 min dependendo da máquina).

### Arquitetura de carga do modelo

| Ambiente    | `MODEL_BACKEND` | De onde carrega                                         |
|-------------|-----------------|---------------------------------------------------------|
| Local (dev) | `local`         | `models/{MODEL_VERSION}/model.keras`                    |
| ECS (prod)  | `s3`            | `s3://{DATA_BUCKET}/models/{MODEL_VERSION}/model.keras` |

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
2. Nome: `challenge-4-deeplearning-ia`
3. **Não** habilite acesso ao console AWS
4. Em _Permissions_: **Attach policies directly** → `AdministratorAccess`
5. Clique em **Create user**

### B.2 — Criar chaves de acesso

1. Abra o usuário recém-criado → aba **Security credentials**
2. **Create access key** → _Command Line Interface (CLI)_
3. Anote: `Access key ID` e `Secret access key`  
   ⚠️ Você só verá a secret key uma vez — copie agora.

### B.3 — Configurar o AWS CLI localmente

```bash
aws configure --profile challenge-4-deeplearning-ia
# AWS Access Key ID:     <Access key ID copiado>
# AWS Secret Access Key: <Secret access key copiado>
# Default region name:   us-east-1
# Default output format: json

# Testar
aws sts get-caller-identity --profile challenge-4-deeplearning-ia
# Deve retornar: { "Account": "...", "Arn": "arn:aws:iam::...:user/challenge-4-deeplearning-ia" }
```

Exporte o perfil para a sessão atual:

```bash
# Linux/macOS
export AWS_PROFILE=challenge-4-deeplearning-ia

# Windows PowerShell
$env:AWS_PROFILE = "challenge-4-deeplearning-ia"
```

---

## C — Bucket de estado do Terraform

O Terraform precisa de um bucket S3 para armazenar o estado. Crie-o **antes** do `terraform apply`:

```bash
TF_STATE_BUCKET="challenge-4-deeplearning-ia-tfstate-$(aws sts get-caller-identity --query Account --output text --profile challenge-4-deeplearning-ia)"

aws s3api create-bucket \
  --bucket "$TF_STATE_BUCKET" \
  --region us-east-1 \
  --profile challenge-4-deeplearning-ia

aws s3api put-bucket-versioning \
  --bucket "$TF_STATE_BUCKET" \
  --versioning-configuration Status=Enabled \
  --profile challenge-4-deeplearning-ia

aws s3api put-public-access-block \
  --bucket "$TF_STATE_BUCKET" \
  --public-access-block-configuration \
    "BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true" \
  --profile challenge-4-deeplearning-ia

echo "Bucket de estado criado: $TF_STATE_BUCKET"
```

---

## D — Primeiro `terraform apply`

### D.1 — Clonar e instalar dependências

```bash
git clone https://github.com/Pos-Tech-Fiap-ML-Engineering/challenge-4-deeplearning-ia.git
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

### D.4 — Aplicar

```bash
terraform apply \
  -var="aws_region=us-east-1" \
  -var="github_org=Pos-Tech-Fiap-ML-Engineering" \
  -var="github_repo=challenge-4-deeplearning-ia" \
  -var="model_version=v1" \
  -var="alarm_email=sostenes198br@hotmail.com" \
  -auto-approve

# Aguardar ~3–5 minutos
```

### D.5 — Capturar os outputs

```bash
# Anotar os valores que serão usados nas próximas fases:
terraform output -raw alb_dns_name
terraform output -raw ecr_repository_url
terraform output -raw ecs_cluster_name
terraform output -raw ecs_service_name
terraform output -raw github_oidc_role_arn
terraform output -raw data_bucket_name
```

**Pronto da fase D:** Terraform termina sem erros, todos os outputs retornam valores.

---

## E — GitHub — Secrets, Variables e permissão extra

### E.1 — Dar ao role OIDC permissão para rodar o Terraform

```bash
OIDC_ROLE_ARN=$(terraform output -raw github_oidc_role_arn)
OIDC_ROLE_NAME=$(echo "$OIDC_ROLE_ARN" | cut -d'/' -f2)

aws iam attach-role-policy \
  --role-name "$OIDC_ROLE_NAME" \
  --policy-arn "arn:aws:iam::aws:policy/AdministratorAccess" \
  --profile challenge-4-deeplearning-ia

echo "Permissão Terraform adicionada ao role: $OIDC_ROLE_NAME"
```

### E.2 — Confirmar e-mail do SNS

Você receberá um e-mail da AWS com assunto **"AWS Notification - Subscription Confirmation"**.  
**Clique em "Confirm subscription"** para ativar os alarmes por e-mail.

### E.3 — Configurar Secrets no GitHub

Acesse: **GitHub → seu repositório → Settings → Secrets and variables → Actions → Secrets**

| Nome do Secret       | Valor                                        |
|----------------------|----------------------------------------------|
| `OIDC_ROLE_ARN`      | `terraform output -raw github_oidc_role_arn` |
| `TF_BACKEND_BUCKET`  | valor de `$TF_STATE_BUCKET` (fase C)         |
| `TF_VAR_ALARM_EMAIL` | `sostenes198br@hotmail.com`                  |

### E.4 — Configurar Variables no GitHub

Acesse: **GitHub → Settings → Secrets and variables → Actions → Variables**

| Nome da Variable     | Valor                                      |
|----------------------|--------------------------------------------|
| `AWS_REGION`         | `us-east-1`                                |
| `ECR_REPOSITORY_URL` | `terraform output -raw ecr_repository_url` |
| `ECS_CLUSTER`        | `terraform output -raw ecs_cluster_name`   |
| `ECS_SERVICE`        | `terraform output -raw ecs_service_name`   |
| `DATA_BUCKET_NAME`   | `terraform output -raw data_bucket_name`   |
| `MODEL_VERSION`      | `v1`                                       |

**Pronto da fase E:** Todos os secrets e variables preenchidos. E-mail SNS confirmado.

---

## F — Primeiro push → CI verde + imagem no ECR

### F.1 — Fazer push do código

```bash
cd ../../..   # voltar para a raiz do projeto
git add .
git commit -m "feat: projeto completo challenge-4-deeplearning-ia"
git push origin main
```

### F.2 — Acompanhar os workflows no GitHub Actions

Acesse **GitHub → Actions** e observe:

1. **`CI`** — dispara imediatamente. Deve passar em ~5–8 min:
    - lint ✅ → typecheck ✅ → test_unit ✅ → test_integration ✅ → docker build ✅

2. **`CD — App`** — dispara em seguida. Deve passar em ~3–5 min:
    - ECR login ✅ → docker build ✅ → push ✅ → ECS force deploy ✅

### F.3 — Verificar que o ECS está rodando

```bash
ECS_CLUSTER=$(terraform output -raw ecs_cluster_name)
ECS_SERVICE=$(terraform output -raw ecs_service_name)

aws ecs describe-services \
  --cluster "$ECS_CLUSTER" \
  --services "$ECS_SERVICE" \
  --query "services[0].{Status:status,Running:runningCount,Desired:desiredCount}" \
  --profile challenge-4-deeplearning-ia
# Esperado: { "Status": "ACTIVE", "Running": 1, "Desired": 1 }
```

> Nesta fase o container sobe mas o `health/model` ainda retorna 503 — o modelo ainda não foi treinado e publicado no S3.

**Pronto da fase F:** CI verde, imagem no ECR, ECS running 1/1, `/api/v1/health` retorna 200.

---

## G — Treinamento local → modelo publicado no S3

O treinamento roda **na sua máquina** (ou no GitHub Actions via workflow manual).  
O modelo é salvo em `models/v1/` localmente e depois enviado para `s3://{DATA_BUCKET}/models/v1/`.

### G.1 — Instalar dependências de ML

```bash
poetry install --with ml
```

### G.2 — Configurar credenciais AWS para upload

```bash
# Linux/macOS
export AWS_PROFILE=challenge-4-deeplearning-ia

# Windows PowerShell
$env:AWS_PROFILE = "challenge-4-deeplearning-ia"

# Confirme que funcionam:
aws sts get-caller-identity
```

### G.3 — Treinar e publicar o modelo

```bash
DATA_BUCKET=$(cd infra/terraform/aws && terraform output -raw data_bucket_name)

poetry run poe ml_local_run -- \
  --version v1 \
  --ticker PETR4.SA \
  --start 2015-01-01 \
  --end 2024-12-31 \
  --epochs 50 \
  --bucket "$DATA_BUCKET" \
  --upload
```

O script executa 3 etapas:

```
[1/3] Preprocessing — baixa dados do yfinance, cria janelas, salva .npy
[2/3] Training LSTM — treina e salva models/v1/model.keras + scaler.joblib
[3/3] Evaluating — calcula MAE, RMSE, MAPE → salva models/v1/evaluation.json
      Uploading → s3://{DATA_BUCKET}/models/v1/
```

Verifique o upload:

```bash
aws s3 ls "s3://${DATA_BUCKET}/models/v1/"
# model.keras
# scaler.joblib
# evaluation.json
```

### G.4 — Recarregar o ECS com o novo modelo

O ECS carrega o modelo do S3 na inicialização do container. Força um novo deploy:

```bash
aws ecs update-service \
  --cluster "$ECS_CLUSTER" \
  --service "$ECS_SERVICE" \
  --force-new-deployment \
  --no-cli-pager \
  --profile challenge-4-deeplearning-ia

# Aguardar estabilização (~2 min — o modelo leva ~30-60s para carregar do S3)
aws ecs wait services-stable \
  --cluster "$ECS_CLUSTER" \
  --services "$ECS_SERVICE" \
  --profile challenge-4-deeplearning-ia

echo "ECS estável — modelo carregado."
```

### G.5 — Verificar o modelo via API

```bash
ALB_DNS=$(cd infra/terraform/aws && terraform output -raw alb_dns_name)

curl -s "http://${ALB_DNS}/api/v1/health/model"
# → {"status":"Loaded"}
```

### G.6 — Retraining automatizado (GitHub Actions)

O workflow `ml-pipeline.yml` pode ser disparado manualmente em **GitHub → Actions → ML Pipeline → Run workflow**.

Inputs disponíveis:

- `version` — versão do modelo (e.g. `v2`)
- `ticker`, `start_date`, `end_date`, `epochs`

Após o treino, o workflow automaticamente:
1. Atualiza a GitHub Variable `MODEL_VERSION` para a nova versão
2. Dispara o `cd-infra.yml` que roda o Terraform e atualiza o task definition do ECS

**Pronto da fase G:** `aws s3 ls s3://{DATA_BUCKET}/models/v1/` mostra os 3 arquivos, `/api/v1/health/model` retorna `{"status":"Loaded"}`.

---

## H — Verificação final

Execute todos os testes de aceitação:

```bash
ALB_DNS=$(cd infra/terraform/aws && terraform output -raw alb_dns_name)

# 1. Liveness
curl -s "http://${ALB_DNS}/api/v1/health"
# → {"status":"ok"}

# 2. Readiness (modelo)
curl -s "http://${ALB_DNS}/api/v1/health/model"
# → {"status":"Loaded"}

# 3. Swagger UI
# Abrir no browser: http://<ALB_DNS>/docs

# 4. Previsão válida
curl -s -X POST "http://${ALB_DNS}/api/v1/predict" \
  -H "Content-Type: application/json" \
  -d '{"ticker":"PETR4.SA","start_date":"2023-01-01","end_date":"2024-01-01"}'
# → {"ticker":"PETR4.SA","predicted_close":38.74,"prediction_date":"2024-01-02","model_version":"v1"}

# 5. Erro 422 — ticker vazio
curl -s -o /dev/null -w "%{http_code}" -X POST "http://${ALB_DNS}/api/v1/predict" \
  -H "Content-Type: application/json" \
  -d '{"ticker":"  ","start_date":"2023-01-01","end_date":"2024-01-01"}'
# → 422

# 6. Erro 404 — ticker inválido
curl -s -o /dev/null -w "%{http_code}" -X POST "http://${ALB_DNS}/api/v1/predict" \
  -H "Content-Type: application/json" \
  -d '{"ticker":"INEXISTENTE999","start_date":"2023-01-01","end_date":"2024-01-01"}'
# → 404
```

**Verificar no console AWS:**

- **CloudWatch → Dashboards → challenge-4-deeplearning-ia-dev-dashboard** — widgets com dados
- **CloudWatch → Alarms** — alarmes em estado OK
- **GitHub Actions** — `CI` verde nos últimos commits

---

## I — Teardown (após o vídeo)

```bash
cd infra/terraform/aws

terraform destroy -auto-approve \
  -var="aws_region=us-east-1" \
  -var="github_org=Pos-Tech-Fiap-ML-Engineering" \
  -var="github_repo=challenge-4-deeplearning-ia" \
  -var="model_version=v1" \
  -var="alarm_email=sostenes198br@hotmail.com"

# Apagar o bucket de estado do Terraform (criado manualmente na fase C)
aws s3 rm "s3://${TF_STATE_BUCKET}" --recursive --profile challenge-4-deeplearning-ia
aws s3api delete-bucket --bucket "$TF_STATE_BUCKET" --profile challenge-4-deeplearning-ia

# Apagar credenciais locais do usuário bootstrap
aws iam delete-access-key --user-name challenge-4-deeplearning-ia --access-key-id <ACCESS_KEY_ID>
aws iam detach-user-policy --user-name challenge-4-deeplearning-ia \
  --policy-arn arn:aws:iam::aws:policy/AdministratorAccess
aws iam delete-user --user-name challenge-4-deeplearning-ia
```

> ⚠️ O ECR e os buckets S3 precisam estar **vazios** antes do destroy, ou adicionar `force_destroy = true` no Terraform.

---

## J — Roteiro de limpeza completa / Terraform destroy

> Use esta fase quando quiser **reiniciar do zero**.

### J.1 — Esvaziar buckets S3 e ECR manualmente

```bash
DATA_BUCKET=$(cd infra/terraform/aws && terraform output -raw data_bucket_name)

# Esvaziar bucket de dados (incluindo modelos)
aws s3 rm "s3://${DATA_BUCKET}" --recursive --profile challenge-4-deeplearning-ia

# Esvaziar ECR
ECR_URL=$(cd infra/terraform/aws && terraform output -raw ecr_repository_url)
ECR_REPO=$(echo "$ECR_URL" | cut -d'/' -f2-)
aws ecr list-images --repository-name "$ECR_REPO" \
  --query 'imageIds[*]' --output json | \
  xargs -I{} aws ecr batch-delete-image \
    --repository-name "$ECR_REPO" \
    --image-ids '{}' \
    --profile challenge-4-deeplearning-ia 2>/dev/null
```

### J.2 — Terraform destroy completo

```bash
cd infra/terraform/aws

terraform destroy -auto-approve \
  -var="aws_region=us-east-1" \
  -var="github_org=Pos-Tech-Fiap-ML-Engineering" \
  -var="github_repo=challenge-4-deeplearning-ia" \
  -var="model_version=v1" \
  -var="alarm_email=sostenes198br@hotmail.com"

# Apagar o bucket de estado
aws s3 rm "s3://${TF_STATE_BUCKET}" --recursive --profile challenge-4-deeplearning-ia
aws s3api delete-bucket --bucket "$TF_STATE_BUCKET" --profile challenge-4-deeplearning-ia
```

Após o destroy, siga o guia novamente a partir da fase C.

---

## Resumo: o que roda onde

| Ação                                     | Onde rodar                                     | Quando                              |
|------------------------------------------|------------------------------------------------|-------------------------------------|
| `terraform apply`                        | Local (sua máquina)                            | Primeira vez e mudanças de infra    |
| `poe ml_local_run`                       | Local ou `ml-pipeline.yml` (manual)            | Para treinar e publicar novo modelo |
| `poe test_unit` + `poe test_integration` | Local (dev) + `ci.yml` (automático)            | A cada mudança de código            |
| Build + push ECR + ECS deploy            | `cd-app.yml` (automático em push a `main`)     | A cada merge na main                |
| Atualizar `MODEL_VERSION` + redeploy     | `ml-pipeline.yml` (automático após treino)     | Após publicar novo modelo no S3     |

## Variáveis de ambiente da API

| Variável        | Padrão      | Descrição                                                     |
|-----------------|-------------|---------------------------------------------------------------|
| `MODEL_VERSION` | `v1`        | Versão do modelo a carregar                                   |
| `MODEL_BACKEND` | `local`     | `local` (dev) ou `s3` (ECS)                                   |
| `MODEL_BUCKET`  | `""`        | Nome do bucket S3 (obrigatório quando `MODEL_BACKEND=s3`)     |
| `AWS_REGION`    | `us-east-1` | Região AWS                                                    |
| `LOG_LEVEL`     | `INFO`      | Nível de log                                                  |
| `LOOKBACK`      | `60`        | Janela de lookback do LSTM (deve coincidir com o treinamento) |

Exemplo local com modelo em disco (PyCharm run configuration):

```
MODEL_VERSION=v1
MODEL_BACKEND=local
PYTHONPATH=src
```

Exemplo ECS (definido no task definition pelo Terraform):

```
MODEL_VERSION=v1
MODEL_BACKEND=s3
MODEL_BUCKET=challenge-4-deeplearning-ia-dev-data
AWS_REGION=us-east-1
```

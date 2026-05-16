#!/usr/bin/env bash

set -Eeuo pipefail

############################################
# Config & helpers
############################################

if [[ -t 2 && -z "${NO_COLOR:-}" ]]; then
  RED=$'\033[31m'
  YELLOW=$'\033[33m'
  RESET=$'\033[0m'
else
  RED='' ; YELLOW='' ; RESET=''
fi

epoch_ts() {
  date -u +%s 2>/dev/null || python3 - <<'PY'
import time; print(int(time.time()))
PY
}

log()       { printf "%s - %s\n" "$(date '+%F %T')" "$*"; }
log_warn()  { printf "${YELLOW}%s - %s${RESET}\n" "$(date '+%F %T')" "$*" >&2; }
log_error() { printf "${RED}%s - %s${RESET}\n"   "$(date '+%F %T')" "$*" >&2; }

die() {
  local code=1
  [[ "${1-}" =~ ^[0-9]+$ ]] && { code="$1"; shift; }
  log_error "ERROR: $*"
  exit "$code"
}

ROOT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null 2>&1 && pwd)"
cd "$ROOT_DIR" || exit

############################################
# Configs
############################################

load_default_configs(){
  export AWS_REGION="us-east-1"
  export ENVIRONMENT="dev"
  export PROJECT_NAME="challenge-4-deeplearning-ia"
  export TF_DIR="${ROOT_DIR}/infra/terraform/aws"
  export TF_VARS=(
    "-var=region=${AWS_REGION}"
    "-var=project_name=${PROJECT_NAME}"
    "-var=environment=${ENVIRONMENT}"
  )
  export DOCKER_DIR="${ROOT_DIR}/infra/dockerfile"
  export GIT_SHA="$(git rev-parse --short=12 HEAD 2>/dev/null || echo 'local')"
  export IMAGE_TAG="$(epoch_ts)"
}

load_infra_outputs(){
  log "Lendo outputs do Terraform..."
  export ECR_REPOSITORY_URL
  ECR_REPOSITORY_URL="$(infra_get_output "ecr_repository_url")" || die "Falha ao ler output 'ecr_repository_url' do Terraform"
  export ECR_REPOSITORY_NAME
  ECR_REPOSITORY_NAME="$(basename "$ECR_REPOSITORY_URL")"
  export ECS_CLUSTER
  ECS_CLUSTER="$(infra_get_output "ecs_cluster_name")" || die "Falha ao ler output 'ecs_cluster_name' do Terraform"
  export ECS_SERVICE
  ECS_SERVICE="$(infra_get_output "ecs_service_name")" || die "Falha ao ler output 'ecs_service_name' do Terraform"
  export SAGEMAKER_ENDPOINT_NAME
  SAGEMAKER_ENDPOINT_NAME="$(infra_get_output "sagemaker_endpoint_name")" || die "Falha ao ler output 'sagemaker_endpoint_name' do Terraform"
  export DOCKER_IMAGE_NAME="${ECR_REPOSITORY_URL}:${IMAGE_TAG}"
  export ECS_DESIRED_ON_DEPLOY=1
}

load_aws_secrets() {
  local AWS_CREDENTIALS_FILE="${TF_DIR}/.aws_credentials"

  if [[ -f "$AWS_CREDENTIALS_FILE" ]]; then
    : "${AWS_ACCESS_KEY_ID:=}"
    : "${AWS_SECRET_ACCESS_KEY:=}"
    if [[ -n "$AWS_ACCESS_KEY_ID" && -n "$AWS_SECRET_ACCESS_KEY" ]]; then
      log "Variáveis AWS já definidas no ambiente; ignorando arquivo de credenciais."
      return 0
    fi

    while IFS='=' read -r key value || [[ -n "$key" ]]; do
      key="$(echo "${key%$'\r'}" | xargs)"
      value="$(echo "${value%$'\r'}" | xargs)"
      [[ -z "$key" || "$key" =~ ^# ]] && continue
      case "$key" in
        aws_access_key_id)     [[ -n "$value" ]] && export AWS_ACCESS_KEY_ID="$value" ;;
        aws_secret_access_key) [[ -n "$value" ]] && export AWS_SECRET_ACCESS_KEY="$value" ;;
      esac
    done < "$AWS_CREDENTIALS_FILE"

    if [[ -z "${AWS_ACCESS_KEY_ID:-}" || -z "${AWS_SECRET_ACCESS_KEY:-}" ]]; then
      log_warn "Credenciais AWS incompletas em $AWS_CREDENTIALS_FILE"
      return 1
    fi
  else
    log_warn "Arquivo de credenciais não encontrado: $AWS_CREDENTIALS_FILE (use 'aws sso login' ou variáveis de ambiente)"
    return 0
  fi
}

############################################
# Utils
############################################

utils_logs_ecs_events() {
  log "Acompanhando eventos do serviço ECS (últimos 50)..."
  aws ecs describe-services --cluster "$ECS_CLUSTER" --services "$ECS_SERVICE" --region "$AWS_REGION" \
    | jq -r '.services[0].events[] | "\(.createdAt)  \(.message)"' \
    | head -n 50
}

utils_show_details_version() {
  echo "${PROJECT_NAME}@${ENVIRONMENT} image=${DOCKER_IMAGE_NAME:-N/A}"
}

############################################
# Dependency checks
############################################

check_required_dependencies_commands() {
  local missing=()
  local required_dependencies="python poetry docker terraform aws jq"

  for cmd in $required_dependencies; do
    if ! command -v "$cmd" >/dev/null 2>&1; then
      printf "❌ %s não encontrado no PATH\n" "$cmd"
      missing+=("$cmd")
    fi
  done

  if [[ ${#missing[@]} -gt 0 ]]; then
    echo
    echo "⚠️  Os seguintes comandos estão faltando: ${missing[*]}"
    echo "Instale-os antes de continuar:"
    for m in "${missing[@]}"; do
      case "$m" in
        python|python3) echo "  • Python: winget install Python.Python.3.12" ;;
        poetry)         echo "  • Poetry: https://python-poetry.org/docs/#installation" ;;
        terraform)      echo "  • Terraform: winget install HashiCorp.Terraform" ;;
        aws)            echo "  • AWS CLI: https://aws.amazon.com/cli/" ;;
        jq)             echo "  • jq: winget install jqlang.jq" ;;
        *)              echo "  • $m: instale manualmente e garanta que esteja no PATH" ;;
      esac
    done
    exit 1
  fi
}

############################################
# Docker
############################################

docker_in_dir() (
  [[ -d "$DOCKER_DIR" ]] || die "DOCKER_DIR não encontrado: $DOCKER_DIR"
  pushd "$DOCKER_DIR" >/dev/null || return 1
  trap 'popd >/dev/null' RETURN
  "$@"
)

aws_ecr_login() {
  log "Fazendo login no ECR: ${ECR_REPOSITORY_URL}"
  aws --region "$AWS_REGION" ecr get-login-password \
    | docker login --username AWS --password-stdin "$ECR_REPOSITORY_URL"
}

############################################
# Infra (Terraform)
############################################

infra_get_output(){
  local key="$1"
  infra_in_dir terraform output --json | jq -r --arg k "$key" '.[$k].value'
}

infra_show_all_outputs(){
  infra_in_dir terraform output --json
}

infra_in_dir() (
  [[ -d "$TF_DIR" ]] || die "TF_DIR não encontrado: $TF_DIR"
  pushd "$TF_DIR" >/dev/null || return 1
  trap 'popd >/dev/null' RETURN
  "$@"
)

terraform_init_cb() {
  log "terraform init..."
  terraform init -upgrade
  log "Selecionando/criando workspace: ${ENVIRONMENT}"
  terraform workspace select "$ENVIRONMENT" 2>/dev/null || terraform workspace new "$ENVIRONMENT"
}

infra_init(){
  infra_in_dir terraform_init_cb
}

infra_plan(){
  log "terraform plan..."
  infra_in_dir terraform plan "${TF_VARS[@]}"
}

infra_apply(){
  log "terraform apply..."
  infra_in_dir terraform apply "${TF_VARS[@]}"
  infra_show_all_outputs | jq . > "infra.${ENVIRONMENT}.json"
}

infra_destroy(){
  log "terraform destroy..."
  infra_in_dir terraform destroy "${TF_VARS[@]}"
}

############################################
# CI
############################################

poe_run() {
  local task="$1"
  log "Executando task '${task}'..."
  poetry run poe "$task" || die "task $task falhou!"
}

ci_setup_env(){
  poetry sync --with dev,ml,pipeline
}

ci_audit(){
  poe_run audit
}

ci_build(){
  poe_run fmt
  poe_run lint
  poe_run typecheck
}

ci_test_unit(){
  poe_run test_unit
}

ci_test_integration(){
  poe_run test_integration
}

############################################
# CD (build / push / deploy)
############################################

cd_build(){
  load_infra_outputs
  log "Docker build: ${DOCKER_IMAGE_NAME}"
  docker_in_dir docker build -t "$DOCKER_IMAGE_NAME" -f Dockerfile ../../
}

cd_push(){
  load_infra_outputs
  aws_ecr_login
  if ! aws ecr describe-repositories --repository-names "$ECR_REPOSITORY_NAME" --region "$AWS_REGION" >/dev/null 2>&1; then
    log "Criando repositório ECR: $ECR_REPOSITORY_NAME"
    aws ecr create-repository --repository-name "$ECR_REPOSITORY_NAME" --region "$AWS_REGION" >/dev/null
  fi
  log "Fazendo push: ${DOCKER_IMAGE_NAME}"
  docker push "${DOCKER_IMAGE_NAME}"
}

cd_deploy(){
  load_infra_outputs
  aws_ecr_login
  log "Atualizando serviço ECS '${ECS_SERVICE}' no cluster '${ECS_CLUSTER}'"

  local svc_json current desired_flag=() target
  svc_json="$(aws ecs describe-services --cluster "$ECS_CLUSTER" --services "$ECS_SERVICE" --region "$AWS_REGION")"
  current="$(echo "$svc_json" | jq -r '.services[0].desiredCount // 0')"

  TD_ARN="$(echo "$svc_json" | jq -r '.services[0].taskDefinition')"
  [[ -n "$TD_ARN" && "$TD_ARN" != "null" ]] || die "Não foi possível obter a task definition do serviço."

  NEW_TD_JSON="$(aws ecs describe-task-definition --task-definition "$TD_ARN" --region "$AWS_REGION")"
  UPDATED_TD_JSON="$(
    echo "$NEW_TD_JSON" \
    | jq --arg IMG "$DOCKER_IMAGE_NAME" '
      .taskDefinition
      | .containerDefinitions[0].image = $IMG
      | del(.status, .revision, .taskDefinitionArn, .requiresAttributes, .compatibilities, .registeredAt, .registeredBy)
      | with_entries(select(.value != null))
    '
  )"

  NEW_TD_ARN="$(
    aws ecs register-task-definition \
      --region "$AWS_REGION" \
      --cli-input-json "$(jq -c '.' <<<"$UPDATED_TD_JSON")" \
      | jq -r '.taskDefinition.taskDefinitionArn'
  )"
  log "Nova TaskDefinition: $NEW_TD_ARN"

  target="${ECS_DESIRED_ON_DEPLOY:-}"
  if [[ -n "$target" ]]; then
    desired_flag=(--desired-count "$target")
    log "DesiredCount atual: $current → ${target}"
  fi

  aws ecs update-service \
    --cluster "$ECS_CLUSTER" \
    --service "$ECS_SERVICE" \
    --task-definition "$NEW_TD_ARN" \
    "${desired_flag[@]}" \
    --region "$AWS_REGION" >/dev/null

  trap 'echo "❌ Interrompido pelo usuário"; exit 130' INT
  log "Aguardando serviço estabilizar (timeout 20m)..."
  if command -v timeout >/dev/null 2>&1; then
    timeout 20m aws ecs wait services-stable \
      --cluster "$ECS_CLUSTER" --services "$ECS_SERVICE" --region "$AWS_REGION" \
      || die "Timeout: ECS não estabilizou em 20m."
  else
    aws ecs wait services-stable \
      --cluster "$ECS_CLUSTER" --services "$ECS_SERVICE" --region "$AWS_REGION"
  fi
  log "✅ Serviço estabilizado."
}

############################################
# ML
############################################

ml_pipeline_run(){
  poe_run ml_pipeline_run
}

ml_deploy_model(){
  poe_run ml_deploy_model
}

ml_baseline(){
  poe_run ml_baseline
}

############################################
# Bootstrap
############################################

check_required_dependencies_commands
load_default_configs

############################################
# Help
############################################

help() {
  cat <<'USAGE'
Uso: ./script.sh <alvo>

Utils:
  utils:logs_ecs_events        - mostra eventos recentes do ECS service
  utils:show_details_version   - exibe versão/imagem atual

Infra (Terraform):
  infra:init                   - terraform init + workspace
  infra:plan                   - terraform plan
  infra:apply                  - terraform apply
  infra:destroy                - terraform destroy
  infra:show:all:outputs       - exibe todos os outputs do Terraform

CI:
  ci:setup:env                 - poetry sync (instala todas as deps)
  ci:audit                     - auditoria de segurança (pip-audit + deptry)
  ci:build                     - fmt + lint + typecheck
  ci:test:unit                 - testes unitários com coverage (fail_under=100)
  ci:test:integration          - testes de integração
  ci:all                       - ci:setup:env + ci:audit + ci:build + ci:test:unit + ci:test:integration

CD:
  cd:build                     - docker build (requer Terraform aplicado)
  cd:push                      - login ECR + push da imagem
  cd:deploy                    - atualiza ECS service com nova TaskDefinition
  cd:build:push:deploy         - sequência completa cd:build + cd:push + cd:deploy

ML:
  ml:pipeline:run              - dispara a SageMaker Pipeline
  ml:deploy:model              - aprova pacote do Registry e atualiza o Endpoint
  ml:baseline                  - gera baseline do Model Monitor

HELP:
  help                         - este menu

Exemplos:
  ./script.sh ci:all
  ./script.sh infra:apply
  ./script.sh cd:build:push:deploy
  ./script.sh ml:pipeline:run
USAGE
}

############################################
# Dispatcher
############################################

target="${1:-help}"

case "$target" in

  utils:logs_ecs_events)
    load_infra_outputs
    utils_logs_ecs_events
    ;;

  utils:show_details_version)
    utils_show_details_version
    ;;

  infra:show:all:outputs)
    infra_show_all_outputs
    ;;

  infra:get:output)
    infra_get_output "${2:-}"
    ;;

  infra:init)
    infra_init
    ;;

  infra:plan)
    infra_plan
    ;;

  infra:apply)
    infra_apply
    ;;

  infra:destroy)
    infra_destroy
    ;;

  ci:setup:env)
    ci_setup_env
    ;;

  ci:audit)
    ci_audit
    ;;

  ci:build)
    ci_build
    ;;

  ci:test:unit)
    ci_test_unit
    ;;

  ci:test:integration)
    ci_test_integration
    ;;

  ci:all)
    ci_setup_env
    ci_audit
    ci_build
    ci_test_unit
    ci_test_integration
    ;;

  cd:build)
    cd_build
    ;;

  cd:push)
    cd_push
    ;;

  cd:deploy)
    cd_deploy
    ;;

  cd:build:push:deploy)
    cd_build
    cd_push
    cd_deploy
    ;;

  ml:pipeline:run)
    ml_pipeline_run
    ;;

  ml:deploy:model)
    ml_deploy_model
    ;;

  ml:baseline)
    ml_baseline
    ;;

  help|*)
    help
    ;;
esac

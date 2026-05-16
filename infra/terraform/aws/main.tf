terraform {
  required_version = ">= 1.6.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.63"
    }
  }

  # Backend configured via -backend-config in CI or script.sh
  # Example: terraform init -backend-config="bucket=<state-bucket>" \
  #                         -backend-config="key=challenge-4/terraform.tfstate" \
  #                         -backend-config="region=us-east-1"
  backend "s3" {}
}

module "metadata" {
  source      = "./modules/common/metadata"
  project     = var.project
  environment = var.environment
}

provider "aws" {
  region = var.aws_region

  default_tags {
    tags = module.metadata.tags
  }
}

# ── S3 (no dependencies) ──────────────────────────────────────────────────────

module "s3" {
  source = "./modules/aws/s3"
  prefix = local.prefix
}

# ── ECR (no dependencies) ─────────────────────────────────────────────────────

module "ecr" {
  source = "./modules/aws/ecr"
  prefix = local.prefix
}

# ── VPC (no dependencies) ─────────────────────────────────────────────────────

module "vpc" {
  source     = "./modules/aws/vpc"
  prefix     = local.prefix
  aws_region = var.aws_region
}

# ── IAM (depends on S3, ECR) ─────────────────────────────────────────────────

module "iam" {
  source = "./modules/aws/iam"

  prefix             = local.prefix
  aws_region         = var.aws_region
  github_org         = var.github_org
  github_repo        = var.github_repo
  s3_data_arn        = module.s3.data_bucket_arn
  s3_artifacts_arn   = module.s3.artifacts_bucket_arn
  s3_datacapture_arn = module.s3.datacapture_bucket_arn
  s3_monitor_arn     = module.s3.monitor_bucket_arn
  ecr_repository_arn = module.ecr.repository_arn
}

# ── SageMaker (depends on IAM, S3) ───────────────────────────────────────────

module "sagemaker" {
  source = "./modules/aws/sagemaker"

  prefix              = local.prefix
  sagemaker_role_arn  = module.iam.sagemaker_role_arn
  datacapture_bucket  = module.s3.datacapture_bucket_name
  model_package_group = var.model_package_group
  endpoint_name       = var.sagemaker_endpoint_name
  instance_type       = var.sagemaker_instance_type
  create_endpoint     = var.create_endpoint
  model_name          = var.model_name
}

# ── ECS (depends on VPC, ECR, IAM, SageMaker) ────────────────────────────────

module "ecs" {
  source = "./modules/aws/ecs"

  prefix                  = local.prefix
  aws_region              = var.aws_region
  vpc_id                  = module.vpc.vpc_id
  public_subnet_ids       = module.vpc.public_subnet_ids
  ecr_image_uri           = "${module.ecr.repository_url}:${var.ecr_image_tag}"
  ecs_task_role_arn       = module.iam.ecs_task_role_arn
  ecs_execution_role_arn  = module.iam.ecs_execution_role_arn
  sagemaker_endpoint_name = module.sagemaker.endpoint_name
  log_level               = var.log_level
}

# ── Monitoring (depends on ECS, SageMaker, S3, IAM) ──────────────────────────

module "monitoring" {
  source = "./modules/aws/monitoring"

  prefix                     = local.prefix
  aws_region                 = var.aws_region
  alarm_email                = var.alarm_email
  ecs_cluster_name           = module.ecs.cluster_name
  ecs_service_name           = module.ecs.service_name
  sagemaker_endpoint_name    = module.sagemaker.endpoint_name
  alb_arn_suffix             = module.ecs.alb_arn_suffix
  target_group_arn_suffix    = module.ecs.target_group_arn_suffix
  monitor_bucket_name        = module.s3.monitor_bucket_name
  datacapture_bucket_name    = module.s3.datacapture_bucket_name
  sagemaker_role_arn         = module.iam.sagemaker_role_arn
  create_monitoring_schedule  = var.create_monitoring_schedule
  monitor_schedule_expression = var.monitor_schedule_expression
}

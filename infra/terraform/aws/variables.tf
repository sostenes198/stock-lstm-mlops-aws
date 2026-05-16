variable "aws_region" {
  type        = string
  default     = "us-east-1"
  description = "AWS region for all resources."
}

variable "environment" {
  type        = string
  default     = "dev"
  description = "Deployment environment (dev, staging, prod)."
}

variable "project" {
  type        = string
  default     = "challenge-4-deeplearning-ia"
  description = "Project name used for resource naming and tagging."
}

variable "github_org" {
  type        = string
  description = "GitHub organisation name for OIDC trust policy."
}

variable "github_repo" {
  type        = string
  description = "GitHub repository name for OIDC trust policy."
}

variable "model_version" {
  type        = string
  default     = "v1"
  description = "Model version label (e.g. v1). ECS will load models/{version}/ from S3."
}

variable "model_backend" {
  type        = string
  default     = "s3"
  description = "Where the API loads the model from: 's3' (ECS) or 'local' (dev)."
}

variable "ecr_image_tag" {
  type        = string
  default     = "latest"
  description = "Docker image tag for the ECS task definition."
}

variable "alarm_email" {
  type        = string
  default     = ""
  description = "Email address for CloudWatch alarm notifications."
}

variable "log_level" {
  type        = string
  default     = "INFO"
  description = "Log level passed to the API container."
}

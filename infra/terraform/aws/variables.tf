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

variable "sagemaker_endpoint_name" {
  type        = string
  default     = "challenge-4-endpoint"
  description = "Name for the SageMaker real-time endpoint."
}

variable "sagemaker_instance_type" {
  type        = string
  default     = "ml.t2.medium"
  description = "Instance type for the SageMaker endpoint (~$40/mo)."
}

variable "model_package_group" {
  type        = string
  default     = "challenge-4-lstm-models"
  description = "Name of the SageMaker Model Package Group."
}

variable "create_endpoint" {
  type        = bool
  default     = false
  description = "Create SageMaker endpoint and endpoint config. Requires a trained model."
}

variable "model_name" {
  type        = string
  default     = ""
  description = "SageMaker model name (required when create_endpoint=true)."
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

variable "create_monitoring_schedule" {
  type        = bool
  default     = false
  description = "Create SageMaker Model Monitor schedule. Requires baseline to be generated first."
}

variable "monitor_schedule_expression" {
  type        = string
  default     = "cron(0 0 ? * * *)"
  description = "SageMaker schedule expression for the monitoring job (default: daily at midnight UTC)."
}

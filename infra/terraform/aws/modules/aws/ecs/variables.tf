variable "prefix" {
  type        = string
  description = "Resource name prefix (<project>-<environment>)."
}

variable "aws_region" {
  type        = string
  description = "AWS region."
}

variable "vpc_id" {
  type        = string
  description = "VPC ID for security groups and ALB."
}

variable "public_subnet_ids" {
  type        = list(string)
  description = "Public subnet IDs for ALB and ECS tasks."
}

variable "ecr_image_uri" {
  type        = string
  description = "Full ECR image URI including tag."
}

variable "ecs_task_role_arn" {
  type        = string
  description = "ARN of the ECS task IAM role."
}

variable "ecs_execution_role_arn" {
  type        = string
  description = "ARN of the ECS execution IAM role."
}

variable "model_version" {
  type        = string
  default     = "v1"
  description = "Model version to load (maps to models/{version}/ in S3)."
}

variable "model_backend" {
  type        = string
  default     = "s3"
  description = "Where to load the model from: 's3' or 'local'."
}

variable "model_bucket" {
  type        = string
  description = "S3 bucket name containing model artefacts."
}

variable "log_level" {
  type        = string
  default     = "INFO"
  description = "Log level for the API container."
}

variable "task_cpu" {
  type        = number
  default     = 1024
  description = "Fargate task CPU units (256, 512, 1024, 2048, 4096)."
}

variable "task_memory" {
  type        = number
  default     = 2048
  description = "Fargate task memory in MiB."
}

variable "desired_count" {
  type        = number
  default     = 1
  description = "Desired number of ECS tasks."
}

variable "container_port" {
  type        = number
  default     = 8080
  description = "Port exposed by the container."
}

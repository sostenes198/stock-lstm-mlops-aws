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

variable "sagemaker_endpoint_name" {
  type        = string
  description = "SageMaker endpoint name passed as env var to the container."
}

variable "log_level" {
  type        = string
  default     = "INFO"
  description = "Log level for the API container."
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

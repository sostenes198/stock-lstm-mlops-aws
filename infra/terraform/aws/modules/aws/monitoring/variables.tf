variable "prefix" {
  type        = string
  description = "Resource name prefix (<project>-<environment>)."
}

variable "aws_region" {
  type        = string
  description = "AWS region."
}

variable "alarm_email" {
  type        = string
  description = "Email address for CloudWatch alarm notifications."
}

variable "ecs_cluster_name" {
  type        = string
  description = "ECS cluster name for CloudWatch metrics."
}

variable "ecs_service_name" {
  type        = string
  description = "ECS service name for CloudWatch metrics."
}

variable "sagemaker_endpoint_name" {
  type        = string
  description = "SageMaker endpoint name for CloudWatch metrics."
}

variable "alb_arn_suffix" {
  type        = string
  description = "ALB ARN suffix for CloudWatch metrics."
}

variable "target_group_arn_suffix" {
  type        = string
  description = "Target group ARN suffix for CloudWatch metrics."
}

variable "monitor_bucket_name" {
  type        = string
  description = "S3 bucket name for Model Monitor output."
}

variable "datacapture_bucket_name" {
  type        = string
  description = "S3 bucket name for data capture baseline."
}

variable "sagemaker_role_arn" {
  type        = string
  description = "ARN of the SageMaker execution role for Model Monitor."
}

variable "create_monitoring_schedule" {
  type        = bool
  default     = false
  description = "Whether to create the SageMaker Model Monitor schedule (requires baseline)."
}

variable "monitor_schedule_expression" {
  type        = string
  default     = "cron(0 0 ? * * *)"
  description = "SageMaker schedule expression for the monitoring job (default: daily at midnight UTC)."
}

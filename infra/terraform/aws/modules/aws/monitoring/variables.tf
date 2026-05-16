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

variable "alb_arn_suffix" {
  type        = string
  description = "ALB ARN suffix for CloudWatch metrics."
}

variable "target_group_arn_suffix" {
  type        = string
  description = "Target group ARN suffix for CloudWatch metrics."
}

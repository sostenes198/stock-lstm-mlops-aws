variable "prefix" {
  type        = string
  description = "Resource name prefix (<project>-<environment>)."
}

variable "aws_region" {
  type        = string
  description = "AWS region."
}

variable "github_org" {
  type        = string
  description = "GitHub organisation name for OIDC trust."
}

variable "github_repo" {
  type        = string
  description = "GitHub repository name for OIDC trust."
}

variable "s3_data_arn" {
  type        = string
  description = "ARN of the data S3 bucket."
}

variable "s3_artifacts_arn" {
  type        = string
  description = "ARN of the artifacts S3 bucket."
}

variable "s3_datacapture_arn" {
  type        = string
  description = "ARN of the datacapture S3 bucket."
}

variable "s3_monitor_arn" {
  type        = string
  description = "ARN of the monitor S3 bucket."
}

variable "ecr_repository_arn" {
  type        = string
  description = "ARN of the ECR repository."
}

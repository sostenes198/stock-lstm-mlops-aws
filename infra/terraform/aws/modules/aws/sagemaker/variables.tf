variable "prefix" {
  type        = string
  description = "Resource name prefix (<project>-<environment>)."
}

variable "sagemaker_role_arn" {
  type        = string
  description = "ARN of the SageMaker execution role."
}

variable "datacapture_bucket" {
  type        = string
  description = "Name of the S3 bucket for data capture."
}

variable "model_package_group" {
  type        = string
  description = "Name of the SageMaker Model Package Group."
}

variable "endpoint_name" {
  type        = string
  description = "Name for the SageMaker endpoint."
}

variable "instance_type" {
  type        = string
  default     = "ml.t2.medium"
  description = "Instance type for the SageMaker endpoint."
}

variable "create_endpoint" {
  type        = bool
  default     = false
  description = "Whether to create the SageMaker endpoint (requires a deployed model)."
}

variable "model_name" {
  type        = string
  default     = ""
  description = "SageMaker model name for the endpoint configuration (required when create_endpoint=true)."
}

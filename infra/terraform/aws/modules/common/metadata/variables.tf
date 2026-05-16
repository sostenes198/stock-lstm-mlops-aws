variable "project" {
  type        = string
  description = "Project name used in resource naming and tags."
}

variable "environment" {
  type        = string
  description = "Deployment environment (dev, staging, prod)."
}

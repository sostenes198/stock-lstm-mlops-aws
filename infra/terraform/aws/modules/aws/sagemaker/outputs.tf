output "model_package_group_name" {
  description = "Name of the SageMaker Model Package Group."
  value       = aws_sagemaker_model_package_group.this.model_package_group_name
}

output "endpoint_name" {
  description = "Configured SageMaker endpoint name (may not exist yet if create_endpoint=false)."
  value       = var.endpoint_name
}

output "endpoint_config_name" {
  description = "Name of the endpoint configuration (empty if create_endpoint=false)."
  value       = var.create_endpoint ? aws_sagemaker_endpoint_configuration.this[0].name : ""
}

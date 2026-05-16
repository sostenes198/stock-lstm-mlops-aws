output "alb_dns_name" {
  description = "DNS name of the Application Load Balancer. Use as the API base URL."
  value       = module.ecs.alb_dns_name
}

output "ecr_repository_url" {
  description = "ECR repository URL for the API image."
  value       = module.ecr.repository_url
}

output "ecs_cluster_name" {
  description = "Name of the ECS cluster."
  value       = module.ecs.cluster_name
}

output "ecs_service_name" {
  description = "Name of the ECS service."
  value       = module.ecs.service_name
}

output "github_oidc_role_arn" {
  description = "ARN of the GitHub OIDC IAM role for CI/CD workflows."
  value       = module.iam.github_oidc_role_arn
}

output "data_bucket_name" {
  description = "Name of the S3 data bucket (also used for model artefacts)."
  value       = module.s3.data_bucket_name
}

output "artifacts_bucket_name" {
  description = "Name of the S3 artifacts bucket."
  value       = module.s3.artifacts_bucket_name
}

output "sns_topic_arn" {
  description = "ARN of the SNS topic for alarm notifications."
  value       = module.monitoring.sns_topic_arn
}

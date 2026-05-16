output "sagemaker_role_arn" {
  description = "ARN of the SageMaker execution role."
  value       = aws_iam_role.sagemaker.arn
}

output "ecs_task_role_arn" {
  description = "ARN of the ECS task role."
  value       = aws_iam_role.ecs_task.arn
}

output "ecs_execution_role_arn" {
  description = "ARN of the ECS execution role."
  value       = aws_iam_role.ecs_execution.arn
}

output "github_oidc_role_arn" {
  description = "ARN of the GitHub OIDC role for CI/CD."
  value       = aws_iam_role.github_oidc.arn
}

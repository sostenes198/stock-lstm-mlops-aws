output "tags" {
  description = "Standard tags applied to all resources via AWS provider default_tags."
  value       = local.tags
}

output "prefix" {
  description = "Resource name prefix: <project>-<environment>."
  value       = "${var.project}-${var.environment}"
}

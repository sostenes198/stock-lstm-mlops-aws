output "data_bucket_name" {
  value = aws_s3_bucket.this["data"].bucket
}

output "artifacts_bucket_name" {
  value = aws_s3_bucket.this["artifacts"].bucket
}

output "datacapture_bucket_name" {
  value = aws_s3_bucket.this["datacapture"].bucket
}

output "monitor_bucket_name" {
  value = aws_s3_bucket.this["monitor"].bucket
}

output "data_bucket_arn" {
  value = aws_s3_bucket.this["data"].arn
}

output "artifacts_bucket_arn" {
  value = aws_s3_bucket.this["artifacts"].arn
}

output "datacapture_bucket_arn" {
  value = aws_s3_bucket.this["datacapture"].arn
}

output "monitor_bucket_arn" {
  value = aws_s3_bucket.this["monitor"].arn
}

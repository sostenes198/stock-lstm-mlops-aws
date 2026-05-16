# ── SNS ───────────────────────────────────────────────────────────────────────

resource "aws_sns_topic" "alarms" {
  name = "${var.prefix}-alarms"

  tags = { Name = "${var.prefix}-alarms" }
}

resource "aws_sns_topic_subscription" "email" {
  topic_arn = aws_sns_topic.alarms.arn
  protocol  = "email"
  endpoint  = var.alarm_email
}

# ── CloudWatch alarms ─────────────────────────────────────────────────────────

resource "aws_cloudwatch_metric_alarm" "sagemaker_errors" {
  alarm_name          = "${var.prefix}-sagemaker-invocation-errors"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "Invocation5XXErrors"
  namespace           = "AWS/SageMaker"
  period              = 300
  statistic           = "Sum"
  threshold           = 5
  alarm_description   = "SageMaker endpoint 5XX errors exceeded threshold"
  alarm_actions       = [aws_sns_topic.alarms.arn]

  dimensions = {
    EndpointName = var.sagemaker_endpoint_name
    VariantName  = "primary"
  }

  tags = { Name = "${var.prefix}-sagemaker-errors" }
}

resource "aws_cloudwatch_metric_alarm" "ecs_cpu" {
  alarm_name          = "${var.prefix}-ecs-cpu-high"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "CPUUtilization"
  namespace           = "AWS/ECS"
  period              = 300
  statistic           = "Average"
  threshold           = 80
  alarm_description   = "ECS task CPU utilization exceeded 80%"
  alarm_actions       = [aws_sns_topic.alarms.arn]

  dimensions = {
    ClusterName = var.ecs_cluster_name
    ServiceName = var.ecs_service_name
  }

  tags = { Name = "${var.prefix}-ecs-cpu" }
}

resource "aws_cloudwatch_metric_alarm" "alb_5xx" {
  alarm_name          = "${var.prefix}-alb-5xx"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 1
  metric_name         = "HTTPCode_Target_5XX_Count"
  namespace           = "AWS/ApplicationELB"
  period              = 60
  statistic           = "Sum"
  threshold           = 10
  alarm_description   = "ALB target 5XX errors exceeded threshold"
  alarm_actions       = [aws_sns_topic.alarms.arn]

  dimensions = {
    LoadBalancer = var.alb_arn_suffix
    TargetGroup  = var.target_group_arn_suffix
  }

  tags = { Name = "${var.prefix}-alb-5xx" }
}

resource "aws_cloudwatch_metric_alarm" "alb_p99_latency" {
  alarm_name          = "${var.prefix}-alb-p99-latency"
  comparison_operator = "GreaterThanThreshold"
  evaluation_periods  = 2
  metric_name         = "TargetResponseTime"
  namespace           = "AWS/ApplicationELB"
  period              = 60
  extended_statistic  = "p99"
  threshold           = 5
  alarm_description   = "API p99 latency exceeded 5 seconds"
  alarm_actions       = [aws_sns_topic.alarms.arn]

  dimensions = {
    LoadBalancer = var.alb_arn_suffix
    TargetGroup  = var.target_group_arn_suffix
  }

  tags = { Name = "${var.prefix}-alb-latency" }
}

# ── CloudWatch dashboard ──────────────────────────────────────────────────────

resource "aws_cloudwatch_dashboard" "main" {
  dashboard_name = "${var.prefix}-dashboard"

  dashboard_body = jsonencode({
    widgets = [
      {
        type   = "metric"
        width  = 12
        height = 6
        properties = {
          title  = "SageMaker — Invocations & Errors"
          region = var.aws_region
          metrics = [
            ["AWS/SageMaker", "Invocations", "EndpointName", var.sagemaker_endpoint_name, "VariantName", "primary"],
            ["AWS/SageMaker", "Invocation5XXErrors", "EndpointName", var.sagemaker_endpoint_name, "VariantName", "primary"],
            ["AWS/SageMaker", "ModelLatency", "EndpointName", var.sagemaker_endpoint_name, "VariantName", "primary"],
          ]
          period = 60
          stat   = "Sum"
        }
      },
      {
        type   = "metric"
        width  = 12
        height = 6
        properties = {
          title  = "ECS — CPU & Memory"
          region = var.aws_region
          metrics = [
            ["AWS/ECS", "CPUUtilization", "ClusterName", var.ecs_cluster_name, "ServiceName", var.ecs_service_name],
            ["AWS/ECS", "MemoryUtilization", "ClusterName", var.ecs_cluster_name, "ServiceName", var.ecs_service_name],
          ]
          period = 60
          stat   = "Average"
        }
      },
      {
        type   = "metric"
        width  = 12
        height = 6
        properties = {
          title  = "ALB — Request Count & Latency"
          region = var.aws_region
          metrics = [
            ["AWS/ApplicationELB", "RequestCount", "LoadBalancer", var.alb_arn_suffix],
            ["AWS/ApplicationELB", "TargetResponseTime", "LoadBalancer", var.alb_arn_suffix, { stat = "p99" }],
            ["AWS/ApplicationELB", "HTTPCode_Target_5XX_Count", "LoadBalancer", var.alb_arn_suffix],
          ]
          period = 60
          stat   = "Sum"
        }
      },
    ]
  })
}

# ── SageMaker Model Monitor schedule ─────────────────────────────────────────

resource "aws_sagemaker_data_quality_job_definition" "this" {
  count = var.create_monitoring_schedule ? 1 : 0

  name     = "${var.prefix}-dq-job"
  role_arn = var.sagemaker_role_arn

  data_quality_baseline_config {
    constraints_resource {
      s3_uri = "s3://${var.monitor_bucket_name}/baseline/constraints.json"
    }
    statistics_resource {
      s3_uri = "s3://${var.monitor_bucket_name}/baseline/statistics.json"
    }
  }

  data_quality_app_specification {
    image_uri = "156813124566.dkr.ecr.${var.aws_region}.amazonaws.com/sagemaker-model-monitor-analyzer"
  }

  data_quality_job_input {
    endpoint_input {
      endpoint_name         = var.sagemaker_endpoint_name
      local_path            = "/opt/ml/processing/input/endpoint"
      s3_data_distribution_type = "FullyReplicated"
      s3_input_mode         = "File"
    }
  }

  data_quality_job_output_config {
    monitoring_outputs {
      s3_output {
        local_path     = "/opt/ml/processing/output"
        s3_uri         = "s3://${var.monitor_bucket_name}/monitor-output"
        s3_upload_mode = "EndOfJob"
      }
    }
  }

  job_resources {
    cluster_config {
      instance_count    = 1
      instance_type     = "ml.t3.medium"
      volume_size_in_gb = 20
    }
  }

  tags = { Name = "${var.prefix}-dq-job" }
}

resource "aws_sagemaker_monitoring_schedule" "this" {
  count = var.create_monitoring_schedule ? 1 : 0

  name = "${var.prefix}-monitor-schedule"

  monitoring_schedule_config {
    monitoring_job_definition_name = aws_sagemaker_data_quality_job_definition.this[0].name
    monitoring_type                = "DataQuality"

    schedule_config {
      schedule_expression = var.monitor_schedule_expression
    }
  }

  tags = { Name = "${var.prefix}-monitor-schedule" }
}

resource "aws_sagemaker_model_package_group" "this" {
  model_package_group_name        = var.model_package_group
  model_package_group_description = "LSTM stock price prediction models — ${var.prefix}"

  tags = { Name = var.model_package_group }
}

resource "aws_sagemaker_endpoint_configuration" "this" {
  count = var.create_endpoint ? 1 : 0

  name = "${var.prefix}-endpoint-config"

  production_variants {
    variant_name           = "primary"
    model_name             = var.model_name
    initial_instance_count = 1
    instance_type          = var.instance_type
    initial_variant_weight = 1
  }

  data_capture_config {
    enable_capture              = true
    initial_sampling_percentage = 100
    destination_s3_uri          = "s3://${var.datacapture_bucket}/captures"

    capture_options {
      capture_mode = "Input"
    }
    capture_options {
      capture_mode = "Output"
    }

    capture_content_type_header {
      json_content_types = ["application/json"]
    }
  }

  tags = { Name = "${var.prefix}-endpoint-config" }
}

resource "aws_sagemaker_endpoint" "this" {
  count = var.create_endpoint ? 1 : 0

  name                 = var.endpoint_name
  endpoint_config_name = aws_sagemaker_endpoint_configuration.this[0].name

  tags = { Name = var.endpoint_name }
}

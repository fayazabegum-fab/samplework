terraform {
  required_version = ">= 1.10.0, < 2.0.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 8.12.0"
    }
  }
}

resource "google_pubsub_subscription" "this" {
  project                    = var.project_id
  name                       = var.subscription_name
  topic                      = var.topic_id
  message_retention_duration = var.message_retention_duration
  labels                     = var.labels

  bigquery_config {
    table               = var.table
    use_topic_schema    = false
    use_table_schema    = true
    write_metadata      = var.write_metadata
    drop_unknown_fields = var.drop_unknown_fields
  }

  dynamic "dead_letter_policy" {
    for_each = var.dead_letter == null ? [] : [var.dead_letter]

    content {
      dead_letter_topic     = dead_letter_policy.value.topic
      max_delivery_attempts = dead_letter_policy.value.max_delivery_attempts
    }
  }
}

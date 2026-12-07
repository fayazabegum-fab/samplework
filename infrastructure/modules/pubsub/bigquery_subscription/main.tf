resource "google_pubsub_subscription" "this" {
  project                    = var.project_id
  name                       = var.subscription_name
  topic                      = var.topic_id
  message_retention_duration = var.message_retention_duration
  labels                     = var.labels

  bigquery_config {
    table               = var.table
    use_topic_schema    = var.schema_mode == "topic"
    use_table_schema    = var.schema_mode == "table"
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

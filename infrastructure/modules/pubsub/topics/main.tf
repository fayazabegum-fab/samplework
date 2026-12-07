resource "google_pubsub_schema" "this" {
  count = var.topic_schema == null ? 0 : 1

  project        = var.project_id
  name           = var.topic_schema.name
  type           = var.topic_schema.type
  definition     = var.topic_schema.definition
}

resource "google_pubsub_topic" "this" {
  project = var.project_id
  name    = var.topic_name
  labels  = var.labels

  dynamic "schema_settings" {
    for_each = var.topic_schema == null ? [] : [var.topic_schema]

    content {
      schema   = google_pubsub_schema.this[0].id
      encoding = schema_settings.value.encoding
    }
  }
}

resource "google_pubsub_topic" "dead_letter" {
  count = var.dead_letter_topic_name == null ? 0 : 1

  project = var.project_id
  name    = var.dead_letter_topic_name
  labels  = var.labels
}

resource "google_pubsub_topic" "this" {
  project = var.project_id
  name    = var.topic_name
  labels  = var.labels
}

resource "google_pubsub_topic" "dead_letter" {
  count = var.dead_letter_topic_name == null ? 0 : 1

  project = var.project_id
  name    = var.dead_letter_topic_name
  labels  = var.labels
}

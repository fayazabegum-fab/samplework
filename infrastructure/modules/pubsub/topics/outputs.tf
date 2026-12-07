output "topic_id" {
  description = "Fully qualified Pub/Sub topic ID."
  value       = google_pubsub_topic.this.id
}

output "topic_name" {
  description = "Pub/Sub topic name."
  value       = google_pubsub_topic.this.name
}

output "dead_letter_topic_id" {
  description = "Fully qualified dead-letter topic ID, when configured."
  value       = try(google_pubsub_topic.dead_letter[0].id, null)
}

output "dead_letter_topic_name" {
  description = "Dead-letter topic name, when configured."
  value       = try(google_pubsub_topic.dead_letter[0].name, null)
}

output "subscription_id" {
  description = "Fully qualified Pub/Sub subscription ID."
  value       = google_pubsub_subscription.this.id
}

output "subscription_name" {
  description = "Pub/Sub subscription name."
  value       = google_pubsub_subscription.this.name
}

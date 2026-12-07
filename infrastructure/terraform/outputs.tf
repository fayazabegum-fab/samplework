output "pubsub_service_agent_email" {
  description = "Google-managed Pub/Sub service agent used for BigQuery delivery."
  value       = google_project_service_identity.pubsub.email
}

output "topic_ids" {
  description = "Pub/Sub topic IDs keyed by configured pipeline."
  value = {
    for name, resources in module.pubsub_topics : name => resources.topic_id
  }
}

output "subscription_ids" {
  description = "Native BigQuery subscription IDs keyed by configured pipeline."
  value = {
    for name, resources in module.pubsub_bigquery_subscriptions : name => resources.subscription_id
  }
}

output "dataset_ids" {
  description = "BigQuery dataset IDs provisioned for this environment."
  value       = { for dataset_id, resources in module.bigquery : dataset_id => resources.dataset_id }
}

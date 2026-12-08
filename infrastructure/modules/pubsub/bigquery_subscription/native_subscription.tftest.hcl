mock_provider "google" {}

run "table_schema_subscription_writes_metadata" {
  command = plan

  variables {
    project_id        = "sample-project-123"
    subscription_name = "raw-sample-test-sub"
    topic_id          = "projects/sample-project-123/topics/raw-sample-test"
    table             = "sample-project-123.raw_test.sample_messages"
    write_metadata    = true
  }

  assert {
    condition     = google_pubsub_subscription.this.bigquery_config[0].table == "sample-project-123.raw_test.sample_messages"
    error_message = "The subscription must target the configured BigQuery table."
  }

  assert {
    condition     = google_pubsub_subscription.this.bigquery_config[0].write_metadata
    error_message = "The subscription must write Pub/Sub metadata when configured."
  }

  assert {
    condition     = !google_pubsub_subscription.this.bigquery_config[0].drop_unknown_fields
    error_message = "Phase 1 must reject unknown fields rather than drop them."
  }

  assert {
    condition     = !google_pubsub_subscription.this.bigquery_config[0].use_topic_schema && google_pubsub_subscription.this.bigquery_config[0].use_table_schema
    error_message = "Phase 1 must use native table-schema delivery."
  }
}

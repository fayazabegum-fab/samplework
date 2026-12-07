locals {
  config = yamldecode(file(var.config_file))

  pipelines = {
    for pipeline in local.config.pipelines : pipeline.name => pipeline
  }

  datasets = {
    for dataset_id in distinct([for pipeline in local.config.pipelines : pipeline.dataset]) :
    dataset_id => dataset_id
  }

  dead_letter_pipelines = {
    for name, pipeline in local.pipelines : name => pipeline
    if try(pipeline.dead_letter.topic, null) != null
  }

  monitoring_policies = {
    for policy in try(local.config.monitoring.alert_policies, []) : policy.name => policy
  }

  labels = merge(
    {
      environment = local.config.environment
      managed_by  = "terraform"
    },
    try(local.config.labels, {}),
  )
}

resource "google_project_service_identity" "pubsub" {
  project = local.config.project_id
  service = "pubsub.googleapis.com"
}

module "pubsub_topics" {
  for_each = local.pipelines
  source   = "../../modules/pubsub/topics"

  project_id             = local.config.project_id
  topic_name             = each.value.topic
  topic_schema           = try(each.value.topic_schema, null)
  dead_letter_topic_name = try(each.value.dead_letter.topic, null)
  labels                 = merge(local.labels, try(each.value.labels, {}))
}

module "bigquery" {
  for_each = local.datasets
  source   = "../../modules/bigquery"

  project_id  = local.config.project_id
  dataset_id  = each.value
  location    = local.config.region
  description = "Raw Pub/Sub landing data for ${local.config.environment}"
  labels      = local.labels
}

data "google_bigquery_table" "destination" {
  for_each = local.pipelines

  project    = local.config.project_id
  dataset_id = each.value.dataset
  table_id   = each.value.table
}

resource "google_bigquery_table_iam_member" "pubsub_service_agent" {
  for_each = local.pipelines

  project    = local.config.project_id
  dataset_id = data.google_bigquery_table.destination[each.key].dataset_id
  table_id   = data.google_bigquery_table.destination[each.key].table_id
  role       = "roles/bigquery.dataEditor"
  member     = "serviceAccount:${google_project_service_identity.pubsub.email}"
}

resource "google_pubsub_topic_iam_member" "dead_letter_publisher" {
  for_each = local.dead_letter_pipelines

  project = local.config.project_id
  topic   = module.pubsub_topics[each.key].dead_letter_topic_name
  role    = "roles/pubsub.publisher"
  member  = "serviceAccount:${google_project_service_identity.pubsub.email}"
}

module "pubsub_bigquery_subscriptions" {
  for_each = local.pipelines
  source   = "../../modules/pubsub/bigquery_subscription"

  project_id       = local.config.project_id
  subscription_name = each.value.subscription
  topic_id          = module.pubsub_topics[each.key].topic_id
  table              = join(".", [
    data.google_bigquery_table.destination[each.key].project,
    data.google_bigquery_table.destination[each.key].dataset_id,
    data.google_bigquery_table.destination[each.key].table_id,
  ])
  schema_mode         = try(each.value.schema_mode, "none")
  write_metadata      = try(each.value.write_metadata, true)
  drop_unknown_fields = try(each.value.drop_unknown_fields, false)
  dead_letter = try(each.value.dead_letter, null) == null ? null : {
    topic                 = module.pubsub_topics[each.key].dead_letter_topic_id
    max_delivery_attempts = each.value.dead_letter.max_delivery_attempts
  }
  labels = merge(local.labels, try(each.value.labels, {}))

  depends_on = [
    google_bigquery_table_iam_member.pubsub_service_agent,
    google_pubsub_topic_iam_member.dead_letter_publisher,
  ]
}

resource "google_pubsub_subscription_iam_member" "dead_letter_subscriber" {
  for_each = local.dead_letter_pipelines

  project      = local.config.project_id
  subscription = module.pubsub_bigquery_subscriptions[each.key].subscription_name
  role         = "roles/pubsub.subscriber"
  member       = "serviceAccount:${google_project_service_identity.pubsub.email}"
}

module "monitoring" {
  for_each = local.monitoring_policies
  source   = "../../modules/monitoring"

  project_id            = local.config.project_id
  display_name          = each.value.display_name
  filter                = each.value.filter
  comparison            = each.value.comparison
  threshold_value       = each.value.threshold_value
  duration              = each.value.duration
  notification_channels = each.value.notification_channels
  labels                = local.labels
}

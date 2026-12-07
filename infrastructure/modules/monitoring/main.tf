resource "google_monitoring_alert_policy" "this" {
  project               = var.project_id
  display_name          = var.display_name
  combiner              = "OR"
  notification_channels = var.notification_channels
  user_labels           = var.labels

  conditions {
    display_name = var.display_name

    condition_threshold {
      filter          = var.filter
      comparison      = var.comparison
      threshold_value = var.threshold_value
      duration        = var.duration
    }
  }
}

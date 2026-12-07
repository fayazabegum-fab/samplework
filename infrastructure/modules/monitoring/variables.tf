variable "project_id" {
  description = "Project that owns the alert policy."
  type        = string
}

variable "display_name" {
  description = "Operator-provided alert policy name."
  type        = string
}

variable "filter" {
  description = "Operator-confirmed Cloud Monitoring metric filter."
  type        = string
}

variable "comparison" {
  description = "Threshold comparison operator."
  type        = string
}

variable "threshold_value" {
  description = "Operator-confirmed alert threshold."
  type        = number
}

variable "duration" {
  description = "Duration that the threshold must be met."
  type        = string
}

variable "notification_channels" {
  description = "Existing Cloud Monitoring notification channel resource names."
  type        = list(string)
}

variable "labels" {
  description = "Labels applied to the alert policy."
  type        = map(string)
  default     = {}
}

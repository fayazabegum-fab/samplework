variable "project_id" {
  description = "Project that owns the BigQuery subscription."
  type        = string
}

variable "subscription_name" {
  description = "Native BigQuery subscription name."
  type        = string
}

variable "topic_id" {
  description = "Fully qualified Pub/Sub topic ID."
  type        = string
}

variable "table" {
  description = "Fully qualified BigQuery destination table."
  type        = string
}

variable "schema_mode" {
  description = "Native subscription schema mode: none, topic, or table."
  type        = string

  validation {
    condition     = contains(["none", "topic", "table"], var.schema_mode)
    error_message = "schema_mode must be none, topic, or table."
  }
}

variable "write_metadata" {
  description = "Write Pub/Sub metadata columns to BigQuery."
  type        = bool
}

variable "drop_unknown_fields" {
  description = "Drop message fields absent from the BigQuery table schema."
  type        = bool
  default     = false

  validation {
    condition     = !var.drop_unknown_fields || var.schema_mode != "none"
    error_message = "drop_unknown_fields requires topic or table schema mode."
  }
}

variable "message_retention_duration" {
  description = "Duration for which Pub/Sub retains unacknowledged messages."
  type        = string
  default     = "604800s"
}

variable "dead_letter" {
  description = "Optional dead-letter topic and delivery-attempt limit."
  type = object({
    topic                 = string
    max_delivery_attempts = number
  })
  default = null
}

variable "labels" {
  description = "Labels applied to the subscription."
  type        = map(string)
  default     = {}
}

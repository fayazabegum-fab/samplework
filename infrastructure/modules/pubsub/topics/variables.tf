variable "project_id" {
  description = "Project that owns the Pub/Sub topic."
  type        = string
}

variable "topic_name" {
  description = "Pub/Sub topic name."
  type        = string

  validation {
    condition     = can(regex("^[A-Za-z][A-Za-z0-9._~+%-]{2,254}$", var.topic_name))
    error_message = "topic_name must be a valid Pub/Sub identifier."
  }
}

variable "dead_letter_topic_name" {
  description = "Optional topic for messages that exceed the configured delivery attempts."
  type        = string
  default     = null

  validation {
    condition = var.dead_letter_topic_name == null || can(
      regex("^[A-Za-z][A-Za-z0-9._~+%-]{1,253}[A-Za-z0-9]$", var.dead_letter_topic_name)
    )
    error_message = "dead_letter_topic_name must be a valid Pub/Sub identifier."
  }
}

variable "labels" {
  description = "Labels applied to Pub/Sub resources."
  type        = map(string)
  default     = {}
}

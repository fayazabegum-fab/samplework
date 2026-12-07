variable "config_file" {
  description = "Path to the selected environment YAML file."
  type        = string
  default     = "../../config/dev.yaml"

  validation {
    condition = can(yamldecode(file(var.config_file)).environment) && contains(
      ["dev", "test", "prod"],
      try(yamldecode(file(var.config_file)).environment, ""),
    )
    error_message = "config_file must contain a supported environment."
  }

  validation {
    condition = can(yamldecode(file(var.config_file)).project_id) && can(
      yamldecode(file(var.config_file)).pipelines
    ) && length(try(yamldecode(file(var.config_file)).pipelines, [])) > 0
    error_message = "config_file must include project_id and at least one pipeline."
  }
}

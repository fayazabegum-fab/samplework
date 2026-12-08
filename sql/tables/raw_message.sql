CREATE TABLE IF NOT EXISTS `{{PROJECT_ID}}.{{DATASET_ID}}.{{TABLE_ID}}` (
  {{SCHEMA_COLUMNS}}{{METADATA_COLUMNS}}
)
{{CLUSTERING_CLAUSE}}
OPTIONS (
  description = "Raw Pub/Sub message fields and optional Pub/Sub metadata"
);

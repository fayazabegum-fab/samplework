CREATE TABLE IF NOT EXISTS `{{PROJECT_ID}}.{{DATASET_ID}}.{{TABLE_ID}}` (
  data BYTES NOT NULL{{METADATA_COLUMNS}}
)
{{CLUSTERING_CLAUSE}}
OPTIONS (
  description = "Unmodified Pub/Sub message bytes and optional Pub/Sub metadata"
);

"""Create a configured raw BigQuery table from its checked-in DDL template."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from google.api_core.exceptions import NotFound
from google.cloud import bigquery

from scripts.bigquery_schema import (
    load_table_schema,
    render_schema_columns,
    schema_mismatch,
    validate_metadata_fields,
)
from scripts.config_loader import AppConfig, PipelineConfig, load_config

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def select_pipeline(config: AppConfig, pipeline_name: str) -> PipelineConfig:
    """Return a configured pipeline or raise when its name is unknown."""
    for pipeline in config.pipelines:
        if pipeline.name == pipeline_name:
            return pipeline
    raise ValueError(f"Pipeline {pipeline_name!r} is not configured")


def render_ddl(config: AppConfig, pipeline: PipelineConfig) -> str:
    """Render the configured BigQuery table schema into the checked-in DDL template."""
    if pipeline.schema_mode != "table":
        raise ValueError("Phase 1 table creation requires schema_mode: table")
    template_path = REPOSITORY_ROOT / "sql/tables/raw_message.sql"
    schema_path = REPOSITORY_ROOT / pipeline.schema_ref
    statement = template_path.read_text(encoding="utf-8")
    schema = load_table_schema(schema_path)
    if pipeline.write_metadata:
        validate_metadata_fields(schema)
    schema_columns = render_schema_columns(schema)
    clustering_clause = (
        "CLUSTER BY " + ", ".join(f"`{column}`" for column in pipeline.clustering)
        if pipeline.clustering
        else ""
    )
    metadata_columns = (
        ",\n  subscription_name STRING,\n  message_id STRING,\n"
        "  publish_time TIMESTAMP,\n  attributes JSON"
        if pipeline.write_metadata
        else ""
    )
    replacements = {
        "{{PROJECT_ID}}": config.project_id,
        "{{DATASET_ID}}": pipeline.dataset,
        "{{TABLE_ID}}": pipeline.table,
        "{{SCHEMA_COLUMNS}}": schema_columns,
        "{{CLUSTERING_CLAUSE}}": clustering_clause,
        "{{METADATA_COLUMNS}}": metadata_columns,
    }
    for placeholder, value in replacements.items():
        statement = statement.replace(placeholder, value)
    if "{{" in statement or "}}" in statement:
        raise ValueError(f"DDL template contains an unsupported placeholder: {pipeline.schema_ref}")
    return statement


def validate_table(config: AppConfig, pipeline: PipelineConfig, table: bigquery.Table) -> None:
    """Reject a destination table that differs from its configured schema."""
    if pipeline.schema_mode != "table":
        raise ValueError("Phase 1 table validation requires schema_mode: table")
    expected_fields = list(
        load_table_schema(REPOSITORY_ROOT / pipeline.schema_ref)
    )
    if pipeline.write_metadata:
        expected_fields.extend(
            [
                {"name": "subscription_name", "type": "STRING", "mode": "NULLABLE", "fields": ()},
                {"name": "message_id", "type": "STRING", "mode": "NULLABLE", "fields": ()},
                {"name": "publish_time", "type": "TIMESTAMP", "mode": "NULLABLE", "fields": ()},
                {"name": "attributes", "type": "JSON", "mode": "NULLABLE", "fields": ()},
            ]
        )
    mismatch = schema_mismatch(tuple(expected_fields), list(table.schema))
    if mismatch:
        raise ValueError(f"BigQuery destination {mismatch}")
    if pipeline.clustering and list(table.clustering_fields or []) != list(pipeline.clustering):
        raise ValueError(
            "BigQuery destination clustering does not match the pipeline configuration"
        )


def main(argv: Sequence[str] | None = None) -> None:
    """Run the selected pipeline's DDL against its configured BigQuery project."""
    parser = argparse.ArgumentParser(description="Create a configured BigQuery raw table")
    parser.add_argument("--config", type=Path, default=Path("config/dev.yaml"))
    parser.add_argument("--pipeline", required=True)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args(argv)

    config = load_config(args.config)
    pipeline = select_pipeline(config, args.pipeline)
    client = bigquery.Client(project=config.project_id, location=config.region)
    try:
        if args.check_only:
            table_id = f"{config.project_id}.{pipeline.dataset}.{pipeline.table}"
            try:
                table = client.get_table(table_id)
            except NotFound as error:
                raise ValueError(f"BigQuery destination table {table_id} does not exist") from error
            validate_table(config, pipeline, table)
        else:
            client.query(render_ddl(config, pipeline)).result()
    finally:
        client.close()


if __name__ == "__main__":
    main()

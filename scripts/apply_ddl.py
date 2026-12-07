"""Create a configured raw BigQuery table from its checked-in DDL template."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from google.cloud import bigquery

from scripts.config_loader import AppConfig, PipelineConfig, load_config

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]


def select_pipeline(config: AppConfig, pipeline_name: str) -> PipelineConfig:
    """Return a configured pipeline or raise when its name is unknown."""
    for pipeline in config.pipelines:
        if pipeline.name == pipeline_name:
            return pipeline
    raise ValueError(f"Pipeline {pipeline_name!r} is not configured")


def render_ddl(config: AppConfig, pipeline: PipelineConfig) -> str:
    """Fill validated resource identifiers and clustering in the checked-in DDL."""
    if (
        pipeline.schema_mode != "none"
        and pipeline.schema_ref == "sql/tables/raw_message.sql"
    ):
        raise ValueError("The raw-message DDL only supports schema_mode: none")
    template_path = REPOSITORY_ROOT / pipeline.schema_ref
    statement = template_path.read_text(encoding="utf-8")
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
        "{{CLUSTERING_CLAUSE}}": clustering_clause,
        "{{METADATA_COLUMNS}}": metadata_columns,
    }
    for placeholder, value in replacements.items():
        statement = statement.replace(placeholder, value)
    if "{{" in statement or "}}" in statement:
        raise ValueError(f"DDL template contains an unsupported placeholder: {pipeline.schema_ref}")
    return statement


def validate_table(config: AppConfig, pipeline: PipelineConfig, table: bigquery.Table) -> None:
    """Reject a destination table that cannot accept the selected native message shape."""
    fields = {field.name: field.field_type for field in table.schema}
    if pipeline.schema_mode == "none" and fields.get("data") not in {"BYTES", "STRING", "JSON"}:
        raise ValueError("BigQuery destination must contain a data column of type BYTES, STRING, or JSON")
    if pipeline.write_metadata:
        required_metadata = {
            "subscription_name": "STRING",
            "message_id": "STRING",
            "publish_time": "TIMESTAMP",
            "attributes": "JSON",
        }
        for field_name, expected_type in required_metadata.items():
            if fields.get(field_name) != expected_type:
                raise ValueError(
                    f"BigQuery destination metadata field {field_name} must be {expected_type}"
                )
    if pipeline.clustering and list(table.clustering_fields or []) != list(pipeline.clustering):
        raise ValueError("BigQuery destination clustering does not match the pipeline configuration")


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
            table = client.get_table(f"{config.project_id}.{pipeline.dataset}.{pipeline.table}")
            validate_table(config, pipeline, table)
        else:
            client.query(render_ddl(config, pipeline)).result()
    finally:
        client.close()


if __name__ == "__main__":
    main()

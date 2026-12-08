from __future__ import annotations

import json
from pathlib import Path

import pytest

from scripts.bigquery_schema import (
    BigQuerySchemaError,
    load_table_schema,
    render_schema_columns,
    validate_table_schema,
)

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SYNTHETIC_SCHEMA = REPOSITORY_ROOT / "tests/fixtures/synthetic_bigquery_table_schema.json"


def test_loads_and_renders_synthetic_table_schema_fixture() -> None:
    schema = load_table_schema(SYNTHETIC_SCHEMA)

    assert render_schema_columns(schema) == (
        "`synthetic_event_id` STRING NOT NULL,\n"
        "  `synthetic_details` STRUCT<`synthetic_count` INT64>"
    )


def test_rejects_malformed_json(tmp_path: Path) -> None:
    schema_file = tmp_path / "schema.json"
    schema_file.write_text("[", encoding="utf-8")

    with pytest.raises(BigQuerySchemaError, match="valid JSON"):
        load_table_schema(schema_file)


@pytest.mark.parametrize(
    ("schema", "error"),
    [
        ([], "non-empty list"),
        ([{"name": "synthetic_name", "type": "UNKNOWN"}], "supported BigQuery field type"),
        ([{"name": "synthetic_name", "type": "STRING", "mode": "OPTIONAL"}], "mode must be"),
        (
            [
                {"name": "synthetic_name", "type": "STRING"},
                {"name": "SYNTHETIC_NAME", "type": "INT64"},
            ],
            "duplicates another field",
        ),
        (
            [{"name": "synthetic_record", "type": "RECORD", "fields": []}],
            "non-empty list",
        ),
        (
            [{"name": "synthetic_name", "type": "STRING", "fields": []}],
            "only valid for RECORD",
        ),
        (
            [{"name": "_TABLE_suffix", "type": "STRING"}],
            "reserved BigQuery prefix",
        ),
    ],
)
def test_rejects_invalid_table_schema(schema: object, error: str) -> None:
    with pytest.raises(BigQuerySchemaError, match=error):
        validate_table_schema(schema)


def test_rejects_unknown_field_properties() -> None:
    with pytest.raises(BigQuerySchemaError, match="unsupported properties"):
        validate_table_schema(
            [{"name": "synthetic_name", "type": "STRING", "publisher_field": True}]
        )


def test_rejects_field_descriptions_until_ddl_supports_them() -> None:
    with pytest.raises(BigQuerySchemaError, match="description is not supported"):
        validate_table_schema(
            [
                {
                    "name": "synthetic_name",
                    "type": "STRING",
                    "description": "synthetic description",
                }
            ]
        )


def test_fixture_is_json_only_for_tests() -> None:
    assert json.loads(SYNTHETIC_SCHEMA.read_text(encoding="utf-8"))[0]["name"].startswith(
        "synthetic_"
    )

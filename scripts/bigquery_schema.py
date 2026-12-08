"""Validate, normalize, and render BigQuery table-schema JSON."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_FIELD_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,299}\Z")
_FIELD_PREFIXES = (
    "_TABLE_",
    "_FILE_",
    "_PARTITION",
    "_ROW_TIMESTAMP",
    "__ROOT__",
    "_COLIDENTIFIER",
    "_CHANGE_SEQUENCE_NUMBER",
    "_CHANGE_TYPE",
    "_CHANGE_TIMESTAMP",
)
_TYPE_ALIASES = {
    "INTEGER": "INT64",
    "FLOAT": "FLOAT64",
    "BOOLEAN": "BOOL",
    "RECORD": "STRUCT",
}
_SCALAR_TYPES = {
    "BIGNUMERIC",
    "BOOL",
    "BYTES",
    "DATE",
    "DATETIME",
    "FLOAT64",
    "GEOGRAPHY",
    "INT64",
    "JSON",
    "NUMERIC",
    "STRING",
    "TIME",
    "TIMESTAMP",
}
_FIELD_KEYS = {"name", "type", "mode", "fields", "description"}
_METADATA_FIELDS = {
    "subscription_name",
    "message_id",
    "publish_time",
    "attributes",
}


class BigQuerySchemaError(ValueError):
    """Raised when a BigQuery table-schema JSON value is invalid."""


def _canonical_type(value: Any, context: str) -> str:
    if not isinstance(value, str):
        raise BigQuerySchemaError(f"{context}.type must be a string")
    field_type = value.upper()
    field_type = _TYPE_ALIASES.get(field_type, field_type)
    if field_type not in _SCALAR_TYPES | {"STRUCT"}:
        raise BigQuerySchemaError(f"{context}.type is not a supported BigQuery field type")
    return field_type


def _normalize_fields(value: Any, context: str) -> tuple[dict[str, Any], ...]:
    if not isinstance(value, list) or not value:
        raise BigQuerySchemaError(f"{context} must be a non-empty list of fields")

    fields: list[dict[str, Any]] = []
    names: set[str] = set()
    for index, field in enumerate(value):
        field_context = f"{context}[{index}]"
        if not isinstance(field, dict):
            raise BigQuerySchemaError(f"{field_context} must be an object")
        unknown = set(field) - _FIELD_KEYS
        if unknown:
            raise BigQuerySchemaError(
                f"{field_context} contains unsupported properties: {', '.join(sorted(unknown))}"
            )

        name = field.get("name")
        if not isinstance(name, str) or not _FIELD_NAME.fullmatch(name):
            raise BigQuerySchemaError(f"{field_context}.name is not a valid BigQuery column name")
        if name.upper().startswith(_FIELD_PREFIXES):
            raise BigQuerySchemaError(f"{field_context}.name uses a reserved BigQuery prefix")
        if name.casefold() in names:
            raise BigQuerySchemaError(f"{field_context}.name duplicates another field")
        names.add(name.casefold())

        field_type = _canonical_type(field.get("type"), field_context)
        mode = field.get("mode", "NULLABLE")
        if not isinstance(mode, str) or mode.upper() not in {
            "NULLABLE",
            "REQUIRED",
            "REPEATED",
        }:
            raise BigQuerySchemaError(
                f"{field_context}.mode must be NULLABLE, REQUIRED, or REPEATED"
            )
        mode = mode.upper()
        description = field.get("description")
        if description is not None and not isinstance(description, str):
            raise BigQuerySchemaError(f"{field_context}.description must be a string")

        child_fields: tuple[dict[str, Any], ...] = ()
        if field_type == "STRUCT":
            child_fields = _normalize_fields(field.get("fields"), f"{field_context}.fields")
        elif "fields" in field:
            raise BigQuerySchemaError(f"{field_context}.fields is only valid for RECORD fields")

        fields.append(
            {
                "name": name,
                "type": field_type,
                "mode": mode,
                "fields": child_fields,
            }
        )
    return tuple(fields)


def validate_table_schema(value: Any) -> tuple[dict[str, Any], ...]:
    """Validate a BigQuery TableFieldSchema array and return normalized fields."""
    return _normalize_fields(value, "schema")


def load_table_schema(path: str | Path) -> tuple[dict[str, Any], ...]:
    """Load and validate BigQuery TableFieldSchema JSON from a file."""
    schema_path = Path(path)
    try:
        value = json.loads(schema_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise BigQuerySchemaError(f"Could not read valid JSON schema from {schema_path}") from error
    return validate_table_schema(value)


def validate_metadata_fields(fields: tuple[dict[str, Any], ...]) -> None:
    """Reject publisher fields that collide with Pub/Sub metadata columns."""
    conflicts = {field["name"].casefold() for field in fields} & _METADATA_FIELDS
    if conflicts:
        raise BigQuerySchemaError(
            f"schema fields conflict with Pub/Sub metadata columns: {', '.join(sorted(conflicts))}"
        )


def _render_type(field: dict[str, Any]) -> str:
    if field["type"] == "STRUCT":
        children = ", ".join(_render_field(child) for child in field["fields"])
        rendered = f"STRUCT<{children}>"
    else:
        rendered = field["type"]
    if field["mode"] == "REPEATED":
        return f"ARRAY<{rendered}>"
    return rendered


def _render_field(field: dict[str, Any]) -> str:
    rendered = f"`{field['name']}` {_render_type(field)}"
    if field["mode"] == "REQUIRED":
        rendered += " NOT NULL"
    return rendered


def render_schema_columns(fields: tuple[dict[str, Any], ...]) -> str:
    """Render normalized table-schema fields as BigQuery column definitions."""
    return ",\n  ".join(_render_field(field) for field in fields)


def schema_mismatch(
    expected: tuple[dict[str, Any], ...],
    actual: list[Any],
    context: str = "table",
) -> str | None:
    """Return the first difference between configured and deployed table fields."""
    expected_by_name = {field["name"].casefold(): field for field in expected}
    actual_by_name = {field.name.casefold(): field for field in actual}
    if expected_by_name.keys() != actual_by_name.keys():
        return f"{context} field names do not match the configured schema"

    for name, expected_field in expected_by_name.items():
        actual_field = actual_by_name[name]
        actual_type = _canonical_type(actual_field.field_type, context)
        actual_mode = (actual_field.mode or "NULLABLE").upper()
        if actual_type != expected_field["type"]:
            return f"{context}.{expected_field['name']} has a different type"
        if actual_mode != expected_field["mode"]:
            return f"{context}.{expected_field['name']} has a different mode"
        if expected_field["type"] == "STRUCT":
            mismatch = schema_mismatch(
                expected_field["fields"],
                list(actual_field.fields),
                f"{context}.{expected_field['name']}",
            )
            if mismatch:
                return mismatch
    return None

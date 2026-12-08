"""Load and validate deployment configuration."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any

import yaml

from scripts.bigquery_schema import (
    BigQuerySchemaError,
    load_table_schema,
    validate_metadata_fields,
)

_PROJECT_ID = re.compile(r"[a-z][a-z0-9-]{4,28}[a-z0-9]\Z")
_PIPELINE_NAME = re.compile(r"[a-z][a-z0-9-]{0,62}\Z")
_PUBSUB_NAME = re.compile(r"[A-Za-z][A-Za-z0-9._~+%-]{1,253}[A-Za-z0-9]\Z")
_BIGQUERY_ID = re.compile(r"[A-Za-z0-9_]{1,1024}\Z")
_BIGQUERY_COLUMN = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,299}\Z")
_LABEL_KEY = re.compile(r"[a-z][a-z0-9_-]{0,62}\Z")
_LABEL_VALUE = re.compile(r"[a-z0-9_-]{0,63}\Z")
_MONITORING_DURATION = re.compile(r"[1-9][0-9]*s\Z")
_ENVIRONMENTS = {"dev", "test", "prod"}
_BIGQUERY_LOCATIONS = frozenset(
    {
        "africa-south1",
        "asia-east1",
        "asia-east2",
        "asia-northeast1",
        "asia-northeast2",
        "asia-northeast3",
        "asia-south1",
        "asia-south2",
        "asia-southeast1",
        "asia-southeast2",
        "asia-southeast3",
        "australia-southeast1",
        "australia-southeast2",
        "EU",
        "europe-central2",
        "europe-north1",
        "europe-north2",
        "europe-southwest1",
        "europe-west1",
        "europe-west2",
        "europe-west3",
        "europe-west4",
        "europe-west6",
        "europe-west8",
        "europe-west9",
        "europe-west10",
        "europe-west12",
        "me-central1",
        "me-central2",
        "me-west1",
        "northamerica-northeast1",
        "northamerica-northeast2",
        "northamerica-south1",
        "southamerica-east1",
        "southamerica-west1",
        "US",
        "us-central1",
        "us-central2",
        "us-east1",
        "us-east4",
        "us-east5",
        "us-south1",
        "us-west1",
        "us-west2",
        "us-west3",
        "us-west4",
    }
)


class ConfigError(ValueError):
    """Raised when an ingestion configuration is missing or invalid."""


@dataclass(frozen=True)
class PipelineConfig:
    """Configuration for one native Pub/Sub-to-BigQuery pipeline."""

    name: str
    topic: str
    subscription: str
    dataset: str
    table: str
    schema_ref: str
    schema_mode: str = "none"
    write_metadata: bool = True
    drop_unknown_fields: bool = False
    clustering: tuple[str, ...] = ()
    labels: tuple[tuple[str, str], ...] = ()
    dead_letter_topic: str | None = None
    dead_letter_max_delivery_attempts: int | None = None


@dataclass(frozen=True)
class AppConfig:
    """Validated configuration shared by the process and Terraform."""

    environment: str
    project_id: str
    region: str
    pipelines: tuple[PipelineConfig, ...]


def _mapping(value: Any, context: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ConfigError(f"{context} must be a mapping")
    return value


def _required_string(mapping: dict[str, Any], key: str, context: str) -> str:
    value = mapping.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{context}.{key} must be a non-empty string")
    return value.strip()


def _validate_keys(mapping: dict[str, Any], expected: set[str], context: str) -> None:
    unknown = set(mapping) - expected
    if unknown:
        raise ConfigError(f"{context} contains unsupported fields: {', '.join(sorted(unknown))}")


def _optional_bool(mapping: dict[str, Any], key: str, default: bool, context: str) -> bool:
    value = mapping.get(key, default)
    if not isinstance(value, bool):
        raise ConfigError(f"{context}.{key} must be a boolean")
    return value


def _labels(value: Any, context: str) -> tuple[tuple[str, str], ...]:
    if not isinstance(value, dict):
        raise ConfigError(f"{context} must be a mapping")
    labels: list[tuple[str, str]] = []
    for key, label_value in value.items():
        if (
            not isinstance(key, str)
            or not _LABEL_KEY.fullmatch(key)
            or not isinstance(label_value, str)
            or not _LABEL_VALUE.fullmatch(label_value)
        ):
            raise ConfigError(f"{context} must contain valid GCP label keys and values")
        labels.append((key, label_value))
    return tuple(sorted(labels))


def _validate_monitoring(value: Any) -> None:
    monitoring = _mapping(value, "configuration.monitoring")
    _validate_keys(monitoring, {"alert_policies"}, "configuration.monitoring")
    policies = monitoring.get("alert_policies", [])
    if not isinstance(policies, list):
        raise ConfigError("configuration.monitoring.alert_policies must be a list")
    names: set[str] = set()
    for index, value in enumerate(policies):
        context = f"configuration.monitoring.alert_policies[{index}]"
        policy = _mapping(value, context)
        _validate_keys(
            policy,
            {
                "name",
                "display_name",
                "filter",
                "comparison",
                "threshold_value",
                "duration",
                "notification_channels",
            },
            context,
        )
        name = _required_string(policy, "name", context)
        if not _PIPELINE_NAME.fullmatch(name) or name in names:
            raise ConfigError(f"{context}.name must be a unique lowercase identifier")
        names.add(name)
        for key in ("display_name", "filter"):
            _required_string(policy, key, context)
        comparison = policy.get("comparison")
        if not isinstance(comparison, str) or comparison not in {
            "COMPARISON_GT",
            "COMPARISON_GE",
            "COMPARISON_LT",
        }:
            raise ConfigError(f"{context}.comparison is not supported")
        threshold = policy.get("threshold_value")
        if (
            isinstance(threshold, bool)
            or not isinstance(threshold, (int, float))
            or threshold <= 0
        ):
            raise ConfigError(f"{context}.threshold_value must be positive")
        duration = _required_string(policy, "duration", context)
        if not _MONITORING_DURATION.fullmatch(duration):
            raise ConfigError(f"{context}.duration must be a positive number of seconds")
        channels = policy.get("notification_channels")
        if not isinstance(channels, list) or not channels or not all(
            isinstance(channel, str) and channel.strip() for channel in channels
        ):
            raise ConfigError(f"{context}.notification_channels must be a non-empty list")


def _schema_reference(value: str, schema_mode: str, context: str) -> Path:
    path = PurePosixPath(value)
    schema_directory = "schemas" if schema_mode == "table" else "sql"
    expected_suffix = ".json" if schema_mode == "table" else ".sql"
    if (
        not path.parts
        or path.is_absolute()
        or ".." in path.parts
        or path.parts[0] != schema_directory
        or path.suffix != expected_suffix
    ):
        raise ConfigError(
            f"{context}.schema_ref must be a relative {expected_suffix} path under "
            f"{schema_directory}/"
        )
    repository_root = Path(__file__).resolve().parents[1]
    schema_path = (repository_root / Path(*path.parts)).resolve()
    if not schema_path.is_relative_to(repository_root) or not schema_path.is_file():
        raise ConfigError(f"{context}.schema_ref must point to a checked-in schema file")
    return schema_path


def load_config(path: str | Path, *, allow_placeholders: bool = False) -> AppConfig:
    """Load a YAML profile and reject invalid or deployment-placeholder values."""
    config_path = Path(path)
    try:
        raw_config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ConfigError(f"Could not parse configuration file {config_path}") from error

    config = _mapping(raw_config, "configuration")
    _validate_keys(
        config,
        {"environment", "project_id", "region", "pipelines", "labels", "monitoring"},
        "configuration",
    )

    environment = _required_string(config, "environment", "configuration")
    if environment not in _ENVIRONMENTS:
        raise ConfigError("configuration.environment must be dev, test, or prod")

    project_id = _required_string(config, "project_id", "configuration")
    is_placeholder = "replace" in project_id.lower() or "placeholder" in project_id.lower()
    if is_placeholder and not allow_placeholders:
        raise ConfigError("configuration.project_id must be replaced with a GCP project ID")
    if not is_placeholder and not _PROJECT_ID.fullmatch(project_id):
        raise ConfigError("configuration.project_id must be a valid GCP project ID")

    region = _required_string(config, "region", "configuration")
    if region not in _BIGQUERY_LOCATIONS:
        raise ConfigError("configuration.region must be a supported BigQuery location")
    if "labels" in config:
        _labels(config["labels"], "configuration.labels")
    if "monitoring" in config:
        _validate_monitoring(config["monitoring"])

    raw_pipelines = config.get("pipelines")
    if not isinstance(raw_pipelines, list) or not raw_pipelines:
        raise ConfigError("configuration.pipelines must be a non-empty list")

    pipelines: list[PipelineConfig] = []
    for index, raw_pipeline in enumerate(raw_pipelines):
        context = f"configuration.pipelines[{index}]"
        pipeline = _mapping(raw_pipeline, context)
        expected = {
            "name",
            "topic",
            "subscription",
            "dataset",
            "table",
            "schema_ref",
            "schema_mode",
            "write_metadata",
            "drop_unknown_fields",
            "clustering",
            "labels",
            "dead_letter",
        }
        _validate_keys(pipeline, expected, context)

        name = _required_string(pipeline, "name", context)
        if not _PIPELINE_NAME.fullmatch(name):
            raise ConfigError(f"{context}.name must be a lowercase identifier")

        topic = _required_string(pipeline, "topic", context)
        subscription = _required_string(pipeline, "subscription", context)
        if not _PUBSUB_NAME.fullmatch(topic) or not _PUBSUB_NAME.fullmatch(subscription):
            raise ConfigError(f"{context} topic and subscription must be valid Pub/Sub identifiers")

        dataset = _required_string(pipeline, "dataset", context)
        table = _required_string(pipeline, "table", context)
        if not _BIGQUERY_ID.fullmatch(dataset) or not _BIGQUERY_ID.fullmatch(table):
            raise ConfigError(f"{context} dataset and table must be valid BigQuery identifiers")

        schema_mode = pipeline.get("schema_mode", "none")
        if not isinstance(schema_mode, str) or schema_mode not in {"none", "table"}:
            raise ConfigError(f"{context}.schema_mode must be none or table")
        schema_path = _schema_reference(
            _required_string(pipeline, "schema_ref", context),
            schema_mode,
            context,
        )
        schema_ref = _required_string(pipeline, "schema_ref", context)
        write_metadata = _optional_bool(pipeline, "write_metadata", True, context)
        drop_unknown_fields = _optional_bool(pipeline, "drop_unknown_fields", False, context)
        if drop_unknown_fields:
            raise ConfigError(f"{context}.drop_unknown_fields is disabled for Phase 1")

        raw_clustering = pipeline.get("clustering", [])
        if not isinstance(raw_clustering, list) or not all(
            isinstance(column, str) and _BIGQUERY_COLUMN.fullmatch(column)
            for column in raw_clustering
        ):
            raise ConfigError(f"{context}.clustering must be a list of BigQuery column names")
        if len(set(raw_clustering)) != len(raw_clustering):
            raise ConfigError(f"{context}.clustering must not contain duplicate columns")
        if schema_mode == "none":
            allowed_clustering = {"subscription_name", "message_id", "publish_time"}
            if not write_metadata or not set(raw_clustering) <= allowed_clustering:
                raise ConfigError(
                    f"{context}.clustering must use metadata columns enabled by write_metadata"
                )

        labels = _labels(pipeline.get("labels", {}), f"{context}.labels")
        if schema_mode == "table":
            try:
                table_schema = load_table_schema(schema_path)
                if write_metadata:
                    validate_metadata_fields(table_schema)
            except BigQuerySchemaError as error:
                raise ConfigError(f"{context}.schema_ref is invalid: {error}") from error

        dead_letter = pipeline.get("dead_letter")
        if dead_letter is None:
            dead_letter_topic = None
            dead_letter_max_delivery_attempts = None
        else:
            dead_letter_config = _mapping(dead_letter, f"{context}.dead_letter")
            _validate_keys(
                dead_letter_config,
                {"topic", "max_delivery_attempts"},
                f"{context}.dead_letter",
            )
            dead_letter_topic = _required_string(
                dead_letter_config,
                "topic",
                f"{context}.dead_letter",
            )
            if not _PUBSUB_NAME.fullmatch(dead_letter_topic):
                raise ConfigError(f"{context}.dead_letter.topic must be a valid Pub/Sub identifier")
            if dead_letter_topic == topic:
                raise ConfigError(f"{context}.dead_letter.topic must differ from the source topic")
            attempts = dead_letter_config.get("max_delivery_attempts")
            invalid_attempts = (
                isinstance(attempts, bool)
                or not isinstance(attempts, int)
                or not 5 <= attempts <= 100
            )
            if invalid_attempts:
                raise ConfigError(
                    f"{context}.dead_letter.max_delivery_attempts must be between 5 and 100"
                )
            dead_letter_max_delivery_attempts = attempts

        pipelines.append(
            PipelineConfig(
                name=name,
                topic=topic,
                subscription=subscription,
                dataset=dataset,
                table=table,
                schema_ref=schema_ref,
                schema_mode=schema_mode,
                write_metadata=write_metadata,
                drop_unknown_fields=drop_unknown_fields,
                clustering=tuple(raw_clustering),
                labels=labels,
                dead_letter_topic=dead_letter_topic,
                dead_letter_max_delivery_attempts=dead_letter_max_delivery_attempts,
            )
        )

    names = [pipeline.name for pipeline in pipelines]
    topics = [pipeline.topic for pipeline in pipelines]
    subscriptions = [pipeline.subscription for pipeline in pipelines]
    tables = [(pipeline.dataset, pipeline.table) for pipeline in pipelines]
    dead_letter_topics = [
        pipeline.dead_letter_topic
        for pipeline in pipelines
        if pipeline.dead_letter_topic is not None
    ]
    if len(set(names)) != len(names):
        raise ConfigError("configuration pipeline names must be unique")
    if len(set(topics)) != len(topics):
        raise ConfigError("configuration topic names must be unique")
    if len(set(dead_letter_topics)) != len(dead_letter_topics):
        raise ConfigError("configuration dead-letter topic names must be unique")
    if set(topics) & set(dead_letter_topics):
        raise ConfigError("configuration dead-letter topics must differ from source topics")
    if len(set(subscriptions)) != len(subscriptions):
        raise ConfigError("configuration subscription names must be unique")
    if len(set(tables)) != len(tables):
        raise ConfigError("configuration dataset and table pairs must be unique")

    return AppConfig(
        environment=environment,
        project_id=project_id,
        region=region,
        pipelines=tuple(pipelines),
    )

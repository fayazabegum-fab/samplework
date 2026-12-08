from __future__ import annotations

from pathlib import Path

import pytest
import yaml

import scripts.config_loader as config_loader
from scripts.config_loader import ConfigError, load_config

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def _write_config(path: Path, **overrides: object) -> Path:
    config: dict[str, object] = {
        "environment": "test",
        "project_id": "sample-project-123",
        "region": "us-central1",
        "pipelines": [
            {
                "name": "sample",
                "topic": "raw-sample-test",
                "subscription": "raw-sample-test-sub",
                "dataset": "raw_test",
                "table": "sample_messages",
                "schema_ref": "sql/tables/raw_message.sql",
            }
        ],
    }
    config.update(overrides)
    path.write_text(yaml.safe_dump(config), encoding="utf-8")
    return path


def test_loads_multiple_configured_pipelines(tmp_path: Path) -> None:
    config_file = _write_config(
        tmp_path / "test.yaml",
        pipelines=[
            {
                "name": "sample",
                "topic": "raw-sample-test",
                "subscription": "raw-sample-test-sub",
                "dataset": "raw_test",
                "table": "sample_messages",
                "schema_ref": "sql/tables/raw_message.sql",
            },
            {
                "name": "events",
                "topic": "raw-events-test",
                "subscription": "raw-events-test-sub",
                "dataset": "raw_test",
                "table": "event_messages",
                "schema_ref": "sql/tables/raw_message.sql",
            },
        ],
    )

    config = load_config(config_file)

    assert [pipeline.name for pipeline in config.pipelines] == ["sample", "events"]
    assert config.pipelines[1].table == "event_messages"


def test_loads_native_raw_delivery_settings(tmp_path: Path) -> None:
    config_file = _write_config(
        tmp_path / "test.yaml",
        pipelines=[
            {
                "name": "sample",
                "topic": "raw-sample-test",
                "subscription": "raw-sample-test-sub",
                "dataset": "raw_test",
                "table": "sample_messages",
                "schema_ref": "sql/tables/raw_message.sql",
                "schema_mode": "none",
                "write_metadata": True,
                "drop_unknown_fields": False,
                "clustering": ["message_id"],
                "labels": {"team": "platform"},
            }
        ],
        labels={"environment": "test"},
    )

    config = load_config(config_file)

    assert config.pipelines[0].schema_mode == "none"
    assert config.pipelines[0].write_metadata is True
    assert config.pipelines[0].drop_unknown_fields is False
    assert config.pipelines[0].clustering == ("message_id",)
    assert config.pipelines[0].labels == (("team", "platform"),)


@pytest.mark.parametrize(
    ("pipeline_overrides", "error"),
    [
        ({"schema_mode": "json"}, "schema_mode must be none or table"),
    ({"drop_unknown_fields": True}, "drop_unknown_fields is disabled for Phase 1"),
        ({"write_metadata": "yes"}, "write_metadata must be a boolean"),
        ({"clustering": ["data"]}, "clustering must use metadata columns"),
    ],
)
def test_rejects_invalid_native_subscription_settings(
    tmp_path: Path,
    pipeline_overrides: dict[str, object],
    error: str,
) -> None:
    pipeline = {
        "name": "sample",
        "topic": "raw-sample-test",
        "subscription": "raw-sample-test-sub",
        "dataset": "raw_test",
        "table": "sample_messages",
        "schema_ref": "sql/tables/raw_message.sql",
        **pipeline_overrides,
    }
    config_file = _write_config(tmp_path / "test.yaml", pipelines=[pipeline])

    with pytest.raises(ConfigError, match=error):
        load_config(config_file)


def test_rejects_deferred_topic_schema_mode(tmp_path: Path) -> None:
    config_file = _write_config(
        tmp_path / "test.yaml",
        pipelines=[
            {
                "name": "sample",
                "topic": "raw-sample-test",
                "subscription": "raw-sample-test-sub",
                "dataset": "raw_test",
                "table": "sample_messages",
                "schema_ref": "sql/tables/raw_message.sql",
                "schema_mode": "topic",
            }
        ],
    )

    with pytest.raises(ConfigError, match="schema_mode must be none or table"):
        load_config(config_file)


def test_rejects_deferred_topic_schema_configuration(tmp_path: Path) -> None:
    config_file = _write_config(
        tmp_path / "test.yaml",
        pipelines=[
            {
                "name": "sample",
                "topic": "raw-sample-test",
                "subscription": "raw-sample-test-sub",
                "dataset": "raw_test",
                "table": "sample_messages",
                "schema_ref": "sql/tables/raw_message.sql",
                "schema_mode": "topic",
                "drop_unknown_fields": True,
                "topic_schema": {
                    "name": "synthetic-schema",
                    "type": "AVRO",
                    "definition": "synthetic test-only schema",
                    "encoding": "JSON",
                },
            }
        ],
    )

    with pytest.raises(ConfigError, match="unsupported fields: topic_schema"):
        load_config(config_file)


def test_rejects_placeholder_project_id(tmp_path: Path) -> None:
    config_file = _write_config(tmp_path / "dev.yaml", project_id="replace-with-gcp-project-id")

    with pytest.raises(ConfigError, match="must be replaced"):
        load_config(config_file)


@pytest.mark.parametrize("region", ["northamerica-northeast1", "europe-west10", "US"])
def test_accepts_supported_bigquery_locations(tmp_path: Path, region: str) -> None:
    config_file = _write_config(tmp_path / "test.yaml", region=region)

    config = load_config(config_file)

    assert config.region == region


def test_rejects_unsupported_bigquery_location(tmp_path: Path) -> None:
    config_file = _write_config(tmp_path / "test.yaml", region="northamerica-northeast99")

    with pytest.raises(ConfigError, match="supported BigQuery location"):
        load_config(config_file)


def test_rejects_schema_reference_outside_allowed_directory(tmp_path: Path) -> None:
    config_file = _write_config(
        tmp_path / "test.yaml",
        pipelines=[
            {
                "name": "sample",
                "topic": "raw-sample-test",
                "subscription": "raw-sample-test-sub",
                "dataset": "raw_test",
                "table": "sample_messages",
                "schema_ref": "../secret.sql",
            }
        ],
    )

    with pytest.raises(ConfigError, match="relative .sql path under sql"):
        load_config(config_file)


def test_rejects_missing_schema_file(tmp_path: Path) -> None:
    config_file = _write_config(
        tmp_path / "test.yaml",
        pipelines=[
            {
                "name": "sample",
                "topic": "raw-sample-test",
                "subscription": "raw-sample-test-sub",
                "dataset": "raw_test",
                "table": "sample_messages",
                "schema_ref": "sql/tables/missing.sql",
            }
        ],
    )

    with pytest.raises(ConfigError, match="checked-in schema file"):
        load_config(config_file)


def test_table_mode_requires_json_schema_path_under_schemas(tmp_path: Path) -> None:
    config_file = _write_config(
        tmp_path / "test.yaml",
        pipelines=[
            {
                "name": "sample",
                "topic": "raw-sample-test",
                "subscription": "raw-sample-test-sub",
                "dataset": "raw_test",
                "table": "sample_messages",
                "schema_ref": "sql/tables/raw_message.sql",
                "schema_mode": "table",
            }
        ],
    )

    with pytest.raises(ConfigError, match="relative .json path under schemas"):
        load_config(config_file)


def test_loads_table_mode_with_a_test_only_schema_fixture(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository_root = tmp_path / "repository"
    (repository_root / "scripts").mkdir(parents=True)
    schema_file = repository_root / "schemas/synthetic.json"
    schema_file.parent.mkdir()
    schema_file.write_text(
        (REPOSITORY_ROOT / "tests/fixtures/synthetic_bigquery_table_schema.json").read_text(
            encoding="utf-8"
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        config_loader,
        "__file__",
        str(repository_root / "scripts/config_loader.py"),
    )
    config_file = _write_config(
        tmp_path / "test.yaml",
        pipelines=[
            {
                "name": "sample",
                "topic": "raw-sample-test",
                "subscription": "raw-sample-test-sub",
                "dataset": "raw_test",
                "table": "sample_messages",
                "schema_ref": "schemas/synthetic.json",
                "schema_mode": "table",
                "drop_unknown_fields": False,
            }
        ],
    )

    config = load_config(config_file)

    assert config.pipelines[0].schema_mode == "table"
    assert config.pipelines[0].schema_ref == "schemas/synthetic.json"
    assert config.pipelines[0].drop_unknown_fields is False


def test_table_mode_rejects_drop_unknown_fields_before_schema_loading(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository_root = tmp_path / "repository"
    (repository_root / "scripts").mkdir(parents=True)
    schema_file = repository_root / "schemas/synthetic.json"
    schema_file.parent.mkdir()
    schema_file.write_text(
        (REPOSITORY_ROOT / "tests/fixtures/synthetic_bigquery_table_schema.json").read_text(
            encoding="utf-8",
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        config_loader,
        "__file__",
        str(repository_root / "scripts/config_loader.py"),
    )
    config_file = _write_config(
        tmp_path / "test.yaml",
        pipelines=[
            {
                "name": "sample",
                "topic": "raw-sample-test",
                "subscription": "raw-sample-test-sub",
                "dataset": "raw_test",
                "table": "sample_messages",
                "schema_ref": "schemas/synthetic.json",
                "schema_mode": "table",
                "drop_unknown_fields": True,
            }
        ],
    )

    with pytest.raises(ConfigError, match="drop_unknown_fields is disabled for Phase 1"):
        load_config(config_file)


def test_table_mode_rejects_metadata_field_collision(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    repository_root = tmp_path / "repository"
    (repository_root / "scripts").mkdir(parents=True)
    schema_file = repository_root / "schemas/synthetic.json"
    schema_file.parent.mkdir()
    schema_file.write_text(
        '[{"name":"message_id","type":"STRING"}]',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        config_loader,
        "__file__",
        str(repository_root / "scripts/config_loader.py"),
    )
    config_file = _write_config(
        tmp_path / "test.yaml",
        pipelines=[
            {
                "name": "sample",
                "topic": "raw-sample-test",
                "subscription": "raw-sample-test-sub",
                "dataset": "raw_test",
                "table": "sample_messages",
                "schema_ref": "schemas/synthetic.json",
                "schema_mode": "table",
            }
        ],
    )

    with pytest.raises(ConfigError, match="conflict with Pub/Sub metadata"):
        load_config(config_file)


def test_rejects_duplicate_subscription_names(tmp_path: Path) -> None:
    pipeline = {
        "name": "sample",
        "topic": "raw-sample-test",
        "subscription": "raw-sample-test-sub",
        "dataset": "raw_test",
        "table": "sample_messages",
        "schema_ref": "sql/tables/raw_message.sql",
    }
    duplicate = {**pipeline, "name": "events", "topic": "raw-events-test"}
    config_file = _write_config(tmp_path / "test.yaml", pipelines=[pipeline, duplicate])

    with pytest.raises(ConfigError, match="subscription names must be unique"):
        load_config(config_file)


def test_rejects_invalid_monitoring_thresholds(tmp_path: Path) -> None:
    config_file = _write_config(
        tmp_path / "test.yaml",
        monitoring={
            "alert_policies": [
                {
                    "name": "backlog-age",
                    "display_name": "Backlog age",
                    "filter": 'resource.type = "pubsub_subscription"',
                    "comparison": "COMPARISON_GT",
                    "threshold_value": 0,
                    "duration": "60s",
                    "notification_channels": ["projects/test/notificationChannels/1"],
                }
            ]
        },
    )

    with pytest.raises(ConfigError, match="threshold_value must be positive"):
        load_config(config_file)

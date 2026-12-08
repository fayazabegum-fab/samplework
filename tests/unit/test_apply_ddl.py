from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from google.api_core.exceptions import NotFound

import scripts.apply_ddl as apply_ddl
from scripts.config_loader import AppConfig, PipelineConfig

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SYNTHETIC_SCHEMA_REF = "tests/fixtures/synthetic_bigquery_table_schema.json"


def _config() -> AppConfig:
    return AppConfig(
        environment="test",
        project_id="sample-project-123",
        region="us-central1",
        pipelines=(
            PipelineConfig(
                name="sample",
                topic="raw-sample-test",
                subscription="raw-sample-test-sub",
                dataset="raw_test",
                table="sample_messages",
                schema_ref=SYNTHETIC_SCHEMA_REF,
                schema_mode="table",
            ),
            PipelineConfig(
                name="events",
                topic="raw-events-test",
                subscription="raw-events-test-sub",
                dataset="raw_test",
                table="event_messages",
                schema_ref=SYNTHETIC_SCHEMA_REF,
                schema_mode="table",
            ),
        ),
    )


def _table() -> SimpleNamespace:
    return SimpleNamespace(
        schema=[
            SimpleNamespace(
                name="synthetic_event_id",
                field_type="STRING",
                mode="REQUIRED",
                fields=(),
            ),
            SimpleNamespace(
                name="synthetic_details",
                field_type="RECORD",
                mode="NULLABLE",
                fields=[
                    SimpleNamespace(
                        name="synthetic_count",
                        field_type="INT64",
                        mode="NULLABLE",
                        fields=(),
                    )
                ],
            ),
            SimpleNamespace(
                name="subscription_name",
                field_type="STRING",
                mode="NULLABLE",
                fields=(),
            ),
            SimpleNamespace(
                name="message_id",
                field_type="STRING",
                mode="NULLABLE",
                fields=(),
            ),
            SimpleNamespace(
                name="publish_time",
                field_type="TIMESTAMP",
                mode="NULLABLE",
                fields=(),
            ),
            SimpleNamespace(
                name="attributes",
                field_type="JSON",
                mode="NULLABLE",
                fields=(),
            ),
        ],
        clustering_fields=None,
    )


def test_render_ddl_uses_the_configured_table_and_synthetic_schema() -> None:
    config = _config()

    statement = apply_ddl.render_ddl(config, config.pipelines[1])

    assert "`sample-project-123.raw_test.event_messages`" in statement
    assert "`synthetic_event_id` STRING NOT NULL" in statement
    assert "`synthetic_details` STRUCT<`synthetic_count` INT64>" in statement
    assert "{{" not in statement


def test_render_ddl_adds_native_metadata_columns() -> None:
    config = _config()

    statement = apply_ddl.render_ddl(config, config.pipelines[0])

    assert "subscription_name STRING" in statement
    assert "attributes JSON" in statement
    assert "{{" not in statement


def test_render_ddl_adds_configured_clustering() -> None:
    config = _config()
    pipeline = PipelineConfig(
        name="sample",
        topic="raw-sample-test",
        subscription="raw-sample-test-sub",
        dataset="raw_test",
        table="sample_messages",
        schema_ref=SYNTHETIC_SCHEMA_REF,
        schema_mode="table",
        clustering=("message_id",),
    )

    statement = apply_ddl.render_ddl(config, pipeline)

    assert "CLUSTER BY `message_id`" in statement


def test_render_ddl_omits_metadata_columns_when_disabled() -> None:
    config = _config()
    pipeline = PipelineConfig(
        name="sample",
        topic="raw-sample-test",
        subscription="raw-sample-test-sub",
        dataset="raw_test",
        table="sample_messages",
        schema_ref=SYNTHETIC_SCHEMA_REF,
        schema_mode="table",
        write_metadata=False,
    )

    statement = apply_ddl.render_ddl(config, pipeline)

    assert "synthetic_event_id" in statement
    assert "subscription_name" not in statement
    assert "attributes" not in statement
    assert "{{" not in statement


def test_render_ddl_rejects_schema_free_mode() -> None:
    config = _config()
    pipeline = PipelineConfig(
        name="sample",
        topic="raw-sample-test",
        subscription="raw-sample-test-sub",
        dataset="raw_test",
        table="sample_messages",
        schema_ref="sql/tables/raw_message.sql",
        schema_mode="none",
    )

    with pytest.raises(ValueError, match="requires schema_mode: table"):
        apply_ddl.render_ddl(config, pipeline)


def test_validate_table_requires_metadata_columns_when_enabled() -> None:
    table = SimpleNamespace(schema=_table().schema[:2], clustering_fields=None)

    with pytest.raises(ValueError, match="field names do not match"):
        apply_ddl.validate_table(_config(), _config().pipelines[0], table)


def test_validate_table_checks_full_nested_schema_and_metadata() -> None:
    apply_ddl.validate_table(_config(), _config().pipelines[0], _table())


def test_main_check_only_validates_existing_table_without_running_ddl(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config_path = tmp_path / "test.yaml"
    monkeypatch.setattr(apply_ddl, "load_config", lambda _: _config())
    bigquery_client = Mock()
    bigquery_client.get_table.return_value = _table()
    monkeypatch.setattr(apply_ddl.bigquery, "Client", Mock(return_value=bigquery_client))

    apply_ddl.main(
        ["--config", str(config_path), "--pipeline", "sample", "--check-only"]
    )

    bigquery_client.get_table.assert_called_once_with(
        "sample-project-123.raw_test.sample_messages"
    )
    bigquery_client.query.assert_not_called()
    bigquery_client.close.assert_called_once_with()


def test_main_executes_ddl_for_the_selected_pipeline(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config_path = tmp_path / "test.yaml"
    monkeypatch.setattr(apply_ddl, "load_config", lambda _: _config())
    bigquery_client = Mock()
    bigquery_factory = Mock(return_value=bigquery_client)
    monkeypatch.setattr(apply_ddl.bigquery, "Client", bigquery_factory)

    apply_ddl.main(["--config", str(config_path), "--pipeline", "events"])

    statement = bigquery_client.query.call_args.args[0]
    assert "`sample-project-123.raw_test.event_messages`" in statement
    bigquery_client.query.return_value.result.assert_called_once_with()
    bigquery_client.close.assert_called_once_with()
    bigquery_factory.assert_called_once_with(project="sample-project-123", location="us-central1")


def test_main_rejects_an_unknown_pipeline_before_creating_a_client(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config_path = tmp_path / "test.yaml"
    monkeypatch.setattr(apply_ddl, "load_config", lambda _: _config())
    bigquery_factory = Mock()
    monkeypatch.setattr(apply_ddl.bigquery, "Client", bigquery_factory)

    with pytest.raises(ValueError, match="is not configured"):
        apply_ddl.main(["--config", str(config_path), "--pipeline", "unknown"])

    bigquery_factory.assert_not_called()


def test_main_closes_client_when_ddl_query_fails(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config_path = tmp_path / "test.yaml"
    monkeypatch.setattr(apply_ddl, "load_config", lambda _: _config())
    bigquery_client = Mock()
    bigquery_client.query.side_effect = RuntimeError("DDL query failed")
    monkeypatch.setattr(apply_ddl.bigquery, "Client", Mock(return_value=bigquery_client))

    with pytest.raises(RuntimeError, match="DDL query failed"):
        apply_ddl.main(["--config", str(config_path), "--pipeline", "events"])

    bigquery_client.close.assert_called_once_with()


def test_main_stops_when_destination_table_is_missing(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config_path = tmp_path / "test.yaml"
    monkeypatch.setattr(apply_ddl, "load_config", lambda _: _config())
    bigquery_client = Mock()
    bigquery_client.get_table.side_effect = NotFound("destination table is missing")
    monkeypatch.setattr(apply_ddl.bigquery, "Client", Mock(return_value=bigquery_client))

    with pytest.raises(ValueError, match="destination table .* does not exist") as error:
        apply_ddl.main(
            ["--config", str(config_path), "--pipeline", "sample", "--check-only"]
        )

    assert isinstance(error.value.__cause__, NotFound)
    bigquery_client.query.assert_not_called()
    bigquery_client.close.assert_called_once_with()

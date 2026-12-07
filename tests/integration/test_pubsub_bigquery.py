from __future__ import annotations

import os
import subprocess
import time
import uuid

import pytest
from google.cloud import bigquery

from scripts.config_loader import load_config


@pytest.mark.integration
def test_native_subscription_delivers_message_to_bigquery() -> None:
    if os.getenv("RUN_GCP_INTEGRATION_TESTS") != "1":
        pytest.skip("Set RUN_GCP_INTEGRATION_TESTS=1 to publish to the test project")

    config_path = os.getenv("PUBSUB_BQ_TEST_CONFIG")
    pipeline_name = os.getenv("PUBSUB_BQ_TEST_PIPELINE")
    approved_project_id = os.getenv("PUBSUB_BQ_TEST_PROJECT_ID")
    if not config_path or not pipeline_name or not approved_project_id:
        pytest.fail(
            "PUBSUB_BQ_TEST_CONFIG, PUBSUB_BQ_TEST_PIPELINE, and "
            "PUBSUB_BQ_TEST_PROJECT_ID must be set"
        )

    config = load_config(config_path)
    if config.environment != "test":
        pytest.fail("GCP integration tests require an environment: test configuration")
    if config.project_id != approved_project_id:
        pytest.fail("The configured project does not match the explicitly approved test project")
    pipeline = next(
        (configured for configured in config.pipelines if configured.name == pipeline_name),
        None,
    )
    if pipeline is None:
        pytest.fail(f"Pipeline {pipeline_name!r} is not configured")
    if pipeline.schema_mode != "none" or not pipeline.write_metadata:
        pytest.fail("The native-delivery integration test requires raw mode with metadata")

    run_id = uuid.uuid4().hex
    payload = f"native-pubsub-bigquery-{run_id}"
    subprocess.run(
        [
            "gcloud",
            "pubsub",
            "topics",
            "publish",
            pipeline.topic,
            f"--message={payload}",
            f"--attribute=integration_run_id={run_id}",
            f"--project={config.project_id}",
        ],
        check=True,
        capture_output=True,
        text=True,
        timeout=30,
    )

    client = bigquery.Client(project=config.project_id, location=config.region)
    query = f"""
        SELECT data
        FROM `{config.project_id}.{pipeline.dataset}.{pipeline.table}`
        WHERE JSON_VALUE(attributes, '$.integration_run_id') = @run_id
        LIMIT 1
    """
    job_config = bigquery.QueryJobConfig(
        query_parameters=[bigquery.ScalarQueryParameter("run_id", "STRING", run_id)]
    )
    deadline = time.monotonic() + 120
    try:
        while time.monotonic() < deadline:
            rows = list(client.query(query, job_config=job_config).result())
            if rows:
                assert rows[0]["data"] == payload.encode()
                return
            time.sleep(2)
        pytest.fail("The published message did not reach the BigQuery table before timeout")
    finally:
        client.close()

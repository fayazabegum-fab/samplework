from __future__ import annotations

from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
TERRAFORM_ROOT = REPOSITORY_ROOT / "infrastructure/terraform"


def test_subscription_depends_on_table_scoped_service_agent_iam() -> None:
    root = (TERRAFORM_ROOT / "main.tf").read_text(encoding="utf-8")
    subscription = root.split('module "pubsub_bigquery_subscriptions"', maxsplit=1)[1]
    destination = root.split('data "google_bigquery_table" "destination"', maxsplit=1)[1]

    assert 'resource "google_bigquery_table_iam_member" "pubsub_service_agent"' in root
    assert 'resource "google_project_service_identity" "pubsub"' in root
    assert "data.google_bigquery_table.destination[each.key].table_id" in root
    assert 'member     = "serviceAccount:${google_project_service_identity.pubsub.email}"' in root
    assert "depends_on = [module.bigquery]" in destination
    assert "google_bigquery_table_iam_member.pubsub_service_agent" in subscription
    assert "depends_on" in subscription
    assert 'role       = "roles/bigquery.dataEditor"' in root
    assert 'module "pubsub_topics"' in root
    assert 'module "bigquery"' in root


def test_native_subscription_module_configures_table_schema_delivery() -> None:
    module = (
        REPOSITORY_ROOT
        / "infrastructure/modules/pubsub/bigquery_subscription/main.tf"
    ).read_text(encoding="utf-8")

    assert 'resource "google_pubsub_subscription" "this"' in module
    assert "bigquery_config" in module
    assert "use_topic_schema    = false" in module
    assert "use_table_schema    = true" in module
    assert "write_metadata" in module
    assert "drop_unknown_fields" in module
    assert "dead_letter_policy" in module
    topics = (
        REPOSITORY_ROOT / "infrastructure/modules/pubsub/topics/main.tf"
    ).read_text(encoding="utf-8")
    assert "google_pubsub_schema" not in topics
    assert "schema_settings" not in topics


def test_subscription_module_has_a_mocked_native_configuration_test() -> None:
    test_file = (
        REPOSITORY_ROOT
        / "infrastructure/modules/pubsub/bigquery_subscription/native_subscription.tftest.hcl"
    )
    test = test_file.read_text(encoding="utf-8")

    assert "mock_provider" in test
    assert "command = plan" in test
    assert "table_schema_subscription_writes_metadata" in test

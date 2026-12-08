# Pub/Sub-to-BigQuery Native Subscription Accelerator

This repository provisions Google-managed Pub/Sub BigQuery subscriptions that deliver raw messages to BigQuery. It contains no consumer process, Cloud Run service, Dataflow job, transformation, enrichment, or deduplication.

## Architecture

```text
Publisher -> Pub/Sub topic -> Native BigQuery subscription (use_table_schema) -> BigQuery raw table
```

Phase 1 uses JSON messages and an approved BigQuery table-schema JSON file. The current environment profiles still use schema-free mode because the publisher contract and representative sample are missing. They are not deployable through the Phase 1 deployment path. Do not create a publisher schema from assumptions. Delivery is at least once, so duplicate rows are possible. See [the architecture guide](docs/architecture.md).

## Repository structure

```text
config/                 Environment YAML configuration
infrastructure/         Terraform root and reusable modules
sql/tables/             Version-controlled BigQuery DDL
scripts/                Configuration, DDL, and deployment commands
tests/                  Unit, CI-structure, and opt-in GCP integration tests
docs/                   Architecture, configuration, deployment, and troubleshooting
cloudbuild.yaml         Primary Cloud Build validation and deployment
```

## Requirements

- Python 3.12 and `uv`
- Terraform 1.10 or later
- Google Cloud CLI and Application Default Credentials for local GCP access
- Approved project IDs, resource names, regions, state bucket, and Cloud Build identity

The environment files retain placeholder project IDs. Replace them only with approved values before planning or deploying. The publisher-approved JSON contract and representative message are not present. Avro and Protobuf are deferred.

## Validate and test

Install the locked Python dependencies:

```bash
uv sync --frozen
```

Run Python linting and unit tests locally:

```bash
uv run ruff check .
uv run pytest
```

Cloud Build also runs Terraform formatting and validation, then initializes and tests the native-subscription module. Terraform checks require Terraform to be installed. Plans and applies require the selected environment's approved GCS state bucket and credentials. Terraform and GCP checks have not been verified in this environment.

## Deploy

The deployment script supports `validate`, `plan`, and guarded `deploy` phases. Cloud Build is the Phase 1 deployment mechanism. It applies the infrastructure in this order:

1. Create topics and BigQuery datasets.
2. Create the BigQuery table from the approved table-schema JSON.
3. Check table existence and schema compatibility.
4. Grant table-scoped Pub/Sub service-agent IAM.
5. Create and verify the native BigQuery subscription.

Run a plan with the approved backend:

```bash
TF_STATE_BUCKET=<approved-state-bucket> \
  bash scripts/deploy_infrastructure.sh dev plan
```

For an approved non-production deployment, the script's guard requires:

```bash
TF_STATE_BUCKET=<approved-state-bucket> TF_APPLY_APPROVED=1 \
  bash scripts/deploy_infrastructure.sh dev deploy
```

`TF_APPLY_APPROVED=1` is a script guard, not evidence of human approval. The Cloud Build deploy step sets it statically. Production deployments must use a trigger configured to require approval, with trigger invocation and direct build creation restricted to approved identities. The actual trigger approval and invoker permissions are external to this repository and remain **UNVERIFIED**. See [deployment](docs/deployment.md).

## Deployment scope

Cloud Build is the primary Phase 1 mechanism. GitHub Actions deployment is deferred; checked-in workflow files are not part of the Phase 1 deployment path. The target architecture has no custom StreamingPull consumer, Cloud Run worker, or Dataflow job.

## Native delivery integration test

The existing opt-in integration test still targets schema-free delivery and does not verify the Phase 1 table-schema contract. Update it only after the publisher contract and representative sample are approved. The schema helper also supports only a subset of BigQuery table-schema JSON; validate the approved schema against that subset before using it. No GCP integration result is claimed.

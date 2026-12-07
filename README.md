# Pub/Sub-to-BigQuery Native Subscription Accelerator

This repository provisions Google-managed Pub/Sub BigQuery subscriptions that deliver raw messages to BigQuery. It contains no consumer process, Cloud Run service, Dataflow job, transformation, enrichment, or deduplication.

## Architecture

```text
Publisher -> Pub/Sub topic -> BigQuery subscription -> BigQuery raw table
```

The default schema-free profile stores the message bytes in `data BYTES` and Pub/Sub metadata in separate columns. Delivery is at least once, so duplicate rows are possible. See [the architecture guide](docs/architecture.md).

## Repository structure

```text
config/                 Environment YAML configuration
infrastructure/         Terraform root and reusable modules
sql/tables/             Version-controlled BigQuery DDL
scripts/                Configuration, DDL, and deployment commands
tests/                  Unit, CI-structure, and opt-in GCP integration tests
docs/                   Architecture, configuration, deployment, and troubleshooting
.github/workflows/      GitHub Actions validation and deployment
cloudbuild.yaml         Cloud Build validation and deployment
```

## Requirements

- Python 3.12 and `uv`
- Terraform 1.10 or later
- Google Cloud CLI and Application Default Credentials for local GCP access
- Approved project IDs, resource names, regions, state bucket, and CI identities

The environment files retain placeholder project IDs. Replace them only with approved values before planning or deploying. The repository does not supply JSON, Avro, or Protobuf schemas because the publisher contract has not been provided.

## Validate and test

Install the locked Python dependencies:

```bash
uv sync --frozen
```

Run configuration, Terraform-format, Terraform-validation, workflow, and unit checks:

```bash
bash scripts/deploy_infrastructure.sh dev validate
uv run pytest
```

`terraform validate` requires Terraform to be installed. Terraform plan and apply also require the selected environment's approved GCS state bucket and credentials.

## Deploy

The deployment script supports `validate`, `plan`, and approval-gated `deploy` phases. It applies the infrastructure in this order:

1. Create topics and BigQuery datasets.
2. Execute the checked-in table DDL.
3. Check that the destination table matches the selected raw-message settings.
4. Grant table-scoped Pub/Sub service-agent IAM and create the native subscription.

Run a plan with the approved backend:

```bash
TF_STATE_BUCKET=<approved-state-bucket> \
  bash scripts/deploy_infrastructure.sh dev plan
```

Run deployment only after approval:

```bash
TF_STATE_BUCKET=<approved-state-bucket> TF_APPLY_APPROVED=1 \
  bash scripts/deploy_infrastructure.sh dev deploy
```

The deploy command changes GCP resources and executes DDL. It must run only after an authorized reviewer approves the deployment. See [deployment](docs/deployment.md).

## CI/CD

Cloud Build and GitHub Actions call the same validation and deployment script. Cloud Build production approval is configured on the build trigger. GitHub Actions uses Workload Identity Federation and a protected deployment environment. See [deployment](docs/deployment.md) for the required external identity and approval settings.

## Native delivery integration test

The opt-in integration test publishes a uniquely identified message to the configured test topic and waits for the native subscription to write it to BigQuery. It requires `gcloud`, an approved non-production test project, and explicit opt-in:

```bash
RUN_GCP_INTEGRATION_TESTS=1 \
PUBSUB_BQ_TEST_CONFIG=config/test.yaml \
PUBSUB_BQ_TEST_PIPELINE=sample \
PUBSUB_BQ_TEST_PROJECT_ID=<approved-non-production-project-id> \
uv run pytest tests/integration/test_pubsub_bigquery.py
```

No GCP integration result is claimed unless this test is run against an approved project.

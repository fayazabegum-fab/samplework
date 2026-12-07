# Deployment

## Prerequisites

Confirm the environment project ID, BigQuery location, GCS Terraform state bucket, Pub/Sub API and BigQuery API access, and CI identity with the project owner. Enable required Google Cloud APIs before running Terraform. Use Application Default Credentials locally and Workload Identity Federation in GitHub Actions.

Configuration profiles contain placeholder project IDs. Replace them with approved values before a plan. Do not commit credentials, local state, or Terraform plan files.

## Local validation and plan

Run configuration validation, Terraform formatting, initialization without a backend, and Terraform validation:

```bash
bash scripts/deploy_infrastructure.sh dev validate
```

Create a plan against the environment-specific remote state:

```bash
TF_STATE_BUCKET=<approved-state-bucket> \
  bash scripts/deploy_infrastructure.sh dev plan
```

The plan phase does not apply Terraform or execute DDL.

## Approval-gated deployment

After an authorized reviewer approves the deployment, run:

```bash
TF_STATE_BUCKET=<approved-state-bucket> TF_APPLY_APPROVED=1 \
  bash scripts/deploy_infrastructure.sh dev deploy
```

The script applies the stages in order:

1. Plan and apply only `module.pubsub_topics` and `module.bigquery`.
2. Execute the SQL DDL for every configured pipeline.
3. Check that each destination table exists and matches the raw schema and metadata settings.
4. Plan and apply table-scoped Pub/Sub service-agent IAM and native BigQuery subscriptions. Terraform enforces IAM-before-subscription dependencies.

This process uses Terraform targeting only for the documented foundation stage. Terraform provisioners do not execute SQL. A single Terraform apply would require Terraform-managed BigQuery tables rather than SQL DDL.

## Cloud Build

`cloudbuild.yaml` runs locked dependency installation, automated tests, configuration and Terraform validation, a Terraform plan, and the shared deployment script. Configure a Cloud Build trigger with the selected environment and state bucket. Configure **approval required** on the production trigger; that setting belongs to the trigger, not `cloudbuild.yaml`. Grant its service account only the permissions required to plan and deploy the approved resources.

## GitHub Actions

`.github/workflows/terraform-ci.yml` runs tests, validation, and plans on pull requests. `.github/workflows/deploy.yml` runs from `workflow_dispatch`, authenticates through Workload Identity Federation, and invokes the same deployment script. Configure the `prod` GitHub environment with required reviewers and supply `GCP_WIF_PROVIDER`, `GCP_TERRAFORM_SERVICE_ACCOUNT`, and `TF_STATE_BUCKET` as repository or environment settings. The workflow does not contain project IDs or credentials.

The CI and deployment workflows must have `id-token: write` permission for federation. Configure the WIF provider to trust only the intended repository and branch or environment claims.

## Verification

The default test suite runs locally without GCP. The optional native-delivery integration test publishes to the configured test topic and verifies the row in BigQuery; run it only against an approved non-production project. No GCP result is inferred from Terraform validation or mocked tests.

## Rollback

Review a separate Terraform plan before disabling or removing a subscription. Keep topics and datasets by default. Resource deletion requires explicit approval.

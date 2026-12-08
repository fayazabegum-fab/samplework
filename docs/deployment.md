# Deployment

## Prerequisites

Confirm the publisher-approved JSON contract and representative message, environment project ID, BigQuery location, GCS Terraform state bucket, required API enablement, and Cloud Build service account permissions before deployment. Use Application Default Credentials for approved local validation and the configured Cloud Build identity for Phase 1 deployment. GitHub Actions deployment is deferred.

Configuration profiles contain placeholder project IDs and still select schema-free mode. Do not replace these values or create a schema until the required inputs are approved. The current profiles are blocked from Phase 1 deployment. Do not commit credentials, local state, or Terraform plan files.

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

The plan phase does not apply Terraform or execute DDL. Cloud Build also initializes, validates, and runs `terraform test` from the native-subscription module directory. Terraform tests use a mocked provider and do not deploy resources.

## Production approval and deployment

`TF_APPLY_APPROVED=1` is a script guard, not an approval record. `cloudbuild.yaml` sets it statically for the deploy step, so the variable alone does not establish that a production build was approved.

Production deployment must run through a Cloud Build trigger configured with **approval required**. Restrict permission to invoke that trigger and permission to create or submit builds that can select `prod` to approved deployment identities. Grant the Cloud Build service account only the permissions needed for the approved resources and Terraform state.

Trigger approval and invoker IAM are external GCP settings. They are **UNVERIFIED** from this repository and must be checked in the target project before any production deployment.

After approval and schema availability, the shared script applies the stages in order:

1. Plan and apply only `module.pubsub_topics` and `module.bigquery`.
2. Create each BigQuery table from the approved table-schema JSON.
3. Check table existence and compatibility with the configured schema.
4. Provision the Pub/Sub service-agent permissions at the destination table.
5. Create the native BigQuery subscription and verify its table-schema and metadata settings.

This process uses Terraform targeting only for the foundation stage. Terraform provisioners do not execute DDL. The deploy script rejects schema-free profiles before initializing Terraform.

## Cloud Build

`cloudbuild.yaml` runs locked dependency installation, Ruff and Python tests, configuration validation, Terraform formatting and validation, and the native-subscription module's Terraform tests. The Terraform test command runs from `infrastructure/modules/pubsub/bigquery_subscription`, where its `.tftest.hcl` file is located.

GitHub Actions deployment is deferred and is not a Phase 1 deployment path.

## Verification

The Python and mocked Terraform tests run without GCP. The existing integration test still targets schema-free delivery; it does not verify Phase 1. Update and run it only after the publisher contract and representative sample are approved, using an approved non-production project. No GCP result is inferred from local validation or mocked tests.

## Rollback

Review a separate Terraform plan before disabling or removing a subscription. Keep topics and datasets by default. Resource deletion requires explicit approval.

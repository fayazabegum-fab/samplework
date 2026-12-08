# Plan: Phase 1 Pub/Sub-to-BigQuery JSON Ingestion

**Slug:** `pubsub-bigquery-migration` • **Created:** 2026-12-07
**Updated:** 2026-12-08
**Source revision:** `437bc1ad1f8fca5a44425f3c71af4a5186374c7b`

## Rationale

- **Problem:** The current implementation selects schema-free delivery to a `data BYTES` column, but Phase 1 requires JSON messages mapped through a BigQuery table schema.
- **Approaches considered:** Keep schema-free bytes; use the native subscription's table-schema mode with a publisher-approved BigQuery schema JSON file; or change the publisher contract or add a custom processing service.
- **Recommendation:** Preserve the publisher contract and use native Pub/Sub BigQuery delivery with `use_table_schema = true`. Keep the existing SQL DDL runner, but generate the table fields from an external BigQuery table-schema JSON file. Do not add publisher fields until the actual contract is supplied.
- **Key tradeoff:** Table-schema mode maps JSON message fields into typed BigQuery columns and fits the approved architecture. It requires the existing publisher to emit JSON matching the approved schema; a non-JSON publisher contract cannot be adapted without a separately approved contract change.
- **Open questions:** The repository contains no publisher schema or sample payload. Confirm the publisher's JSON format and fields, whether “JSON schema” means BigQuery table-schema JSON or a different JSON Schema dialect, the approved environment values, and the Cloud Build service account and trigger settings.

## Objective

Deliver a configuration-driven Phase 1 accelerator that provisions a Pub/Sub topic, BigQuery dataset, JSON-schema-driven raw table, and native Pub/Sub BigQuery subscription through Terraform and Cloud Build. Preserve the publisher contract, require table-schema mode, and make the deployment sequence and verification testable without a custom consumer, transformations, or deduplication.

## Context

- **Observed repository state:** `config/dev.yaml`, `config/test.yaml`, and `config/prod.yaml` define one sample pipeline each and currently set `schema_mode: none`, `write_metadata: true`, and `schema_ref` to `sql/tables/raw_message.sql`. Terraform already has reusable topic, dataset, native-subscription, service-identity, and table-scoped IAM resources. The BigQuery module creates a dataset, not a table; `scripts/apply_ddl.py` executes the SQL template. `cloudbuild.yaml`, unit/CI tests, an opt-in integration test, README, four docs, and two architecture diagrams exist.
- **Observed contract gap:** No `src/` publisher implementation, publisher contract, sample JSON message, or JSON schema file is tracked. The only tracked JSON files are repository tooling metadata. The integration test publishes a text payload and asserts schema-free `data BYTES`; it is not evidence of the Phase 1 publisher format.
- **Observed deployment sequence:** Cloud Build invokes `scripts/deploy_infrastructure.sh`. Its deploy phase applies a foundation plan for the Pub/Sub topics and BigQuery dataset, executes the configured DDL and table check, then plans and applies the table IAM and native subscription. The delivery plan runs only after the external table exists.
- **Observed deferred implementations:** `.github/workflows/terraform-ci.yml` remains as a CI workflow. The GitHub Actions deployment workflow has been removed, and CI asserts that it remains absent. GitHub Actions deployment and the Pub/Sub topic module's Avro and Protobuf schema options are outside the Phase 1 deployment path.
- **Google Cloud constraints:** Pub/Sub table-schema mode requires JSON messages and maps their fields to the existing BigQuery table schema. The table must exist before subscription creation. With `write_metadata`, the destination must include `subscription_name STRING`, `message_id STRING`, `publish_time TIMESTAMP`, and `attributes STRING` or `JSON`. The `data` column is required in schema-free mode, not when table-schema mode is selected. Topic-schema and table-schema modes are mutually exclusive. Unknown-field dropping is available only in a schema mode. Delivery is at least once; duplicate rows are possible.
- **User-provided decisions:** Use the native Pub/Sub BigQuery subscription; keep Terraform as infrastructure provisioning and Cloud Build as the deployment orchestrator; make JSON the Phase 1 schema format; preserve the publisher contract; do not add a Cloud Run worker, custom StreamingPull consumer, transformations, or deduplication. Avro, Protobuf, GitHub Actions, Dataflow, advanced data quality, enrichment, and other processing are deferred.
- **Observed validation:** The latest local `uv run ruff check .` passed, and `uv run pytest` passed all 56 tests. Terraform formatting, validation, and tests remain UNVERIFIED. No GCP deployment or integration test has been performed.
- **Outstanding blockers:** A publisher-approved JSON contract and representative non-sensitive sample are needed before creating a schema file, migrating the environment profiles, or claiming end-to-end compatibility. Project IDs, state bucket, Cloud Build identity and minimum permissions, API enablement, and production approval-required trigger configuration are also not present in the repository.
- **GCP prerequisites:** Enable or verify the Cloud Build, Pub/Sub, BigQuery, and Service Usage APIs before deployment. Document and validate the Cloud Build identity's minimum permissions for its GCS state bucket, topic/subscription and dataset/table operations, service identity discovery, and table IAM policy changes. The Cloud Build identity that runs DDL needs BigQuery job creation and destination table creation/update access. Do not grant project-wide Owner or Editor as a shortcut. The Pub/Sub service agent receives only table-scoped `roles/bigquery.dataEditor`.

## Approach

**Chosen:** Use the BigQuery table-schema JSON representation under a new `schemas/` directory. `schema_ref` points to the approved file; the existing DDL runner validates it and renders the table definition from it, adding only the documented Pub/Sub metadata columns enabled by configuration. Set Phase 1 subscriptions to table-schema mode. Keep SQL DDL as the table-creation mechanism because the repository already has a DDL runner and the deployment must create the dataset before the table and subscription. Terraform creates topics and datasets, resolves the Pub/Sub service identity, grants table-scoped `roles/bigquery.dataEditor`, and creates the native subscription only after the external table check and IAM grant. Cloud Build invokes the shared deployment script for the staged sequence.

The schema file must contain only fields and types verified against the publisher contract. Do not create a placeholder schema or change publisher behavior. If the publisher contract is unavailable, implement and test the schema loader and DDL path with clearly synthetic unit-test data, but leave profile migration and GCP deployment BLOCKED. Treat that synthetic data as test input, never as a publisher schema or deployable configuration. The current DDL renderer rejects field descriptions rather than silently dropping them.

**Alternative considered:** Put the table schema in a Terraform `google_bigquery_table` resource. The meeting permits Terraform or SQL DDL, but SQL DDL is selected to retain the working DDL runner and the already-defined dataset-first stage. A schema-free `data BYTES` table is rejected because it conflicts with the mandatory JSON table-schema mode. A topic schema is rejected because Phase 1 is JSON table-schema mode and Avro/Protobuf are deferred.

**Reasoning:** Pub/Sub's `use_table_schema` option accepts JSON messages and maps message fields to the existing BigQuery table schema. Keeping the approved publisher schema outside application code gives the DDL and subscription one field contract without creating a custom data-processing runtime. The staged deployment avoids relying on Terraform to order an external DDL operation.

**Left unbuilt:** Avro and Protobuf topic schemas, GitHub Actions deployment, Cloud Run, StreamingPull consumers, Dataflow, transformations, enrichment, deduplication, and advanced data-quality processing. Do not configure dead-letter topics, monitoring thresholds, or notification channels without approved values; retain existing optional support only where it does not broaden the Phase 1 deployment path.

**Repository mapping:**

| Action | Paths and current evidence |
|---|---|
| Retain and adapt | `config/dev.yaml`, `config/test.yaml`, `config/prod.yaml`; `infrastructure/terraform/`; reusable topic, BigQuery, and native-subscription modules; `scripts/config_loader.py`, `scripts/apply_ddl.py`, `scripts/deploy_infrastructure.sh`, `scripts/validate_config.sh`; `sql/tables/raw_message.sql`; `cloudbuild.yaml`; current documentation, diagrams, and test suites. |
| Create | `schemas/<approved-schema>.json`, only after the publisher contract is supplied. Do not commit a fabricated schema or message fixture. |
| Modify | Environment YAML; Terraform root and subscription/topic modules; JSON configuration and schema validation; DDL generation and table preflight; Cloud Build deployment sequence; unit, CI-structure, Terraform, and gated integration tests; README, docs, and both diagram formats. |
| Remove from the Phase 1 deployment path | `.github/workflows/deploy.yml` is removed; `tests/ci/test_workflows.py` asserts it remains absent. Retain `.github/workflows/terraform-ci.yml` and its CI checks. Keep Avro/Protobuf topic-schema configuration out of the Phase 1 deployment path. |
| Not present | `src/` worker files, a Pub/Sub client dependency, JSON schema files, and a publisher payload contract. Do not schedule deletion for absent files or dependencies. |
| Retain without Phase 1 configuration | The existing optional monitoring module and dead-letter support; do not add thresholds, notification channels, or dead-letter resource values without approval. |

**Functional ownership:**

- **Pipeline configuration and schema management:** supply and validate the publisher-approved JSON contract and non-sensitive sample; maintain environment references.
- **Infrastructure and Terraform implementation:** maintain reusable resources, service identity, IAM scope, and dependency ordering.
- **Cloud Build deployment:** maintain shared deployment orchestration, build identity permissions, and trigger approval settings.
- **Architecture and documentation:** update the architecture, runbooks, and diagrams.
- **Testing and validation:** maintain local, Terraform, Cloud Build configuration, and gated GCP integration checks.

## Steps

1. **Milestone 1: Finalize architecture and configuration — in-progress.** `[config/dev.yaml:1-16]`, `[config/test.yaml:1-16]`, `[config/prod.yaml:1-16]`, `[scripts/config_loader.py:1-427]`, `[infrastructure/terraform/variables.tf:1-20]` Require table-schema mode, define `schema_ref` as a path under `schemas/`, keep existing environment profiles and resource placeholders, and reject schema-free/topic-schema Phase 1 settings. Do not populate a schema path or publisher fields until the approved contract is available. Add configuration tests; if the contract is still absent, report profile migration as blocked rather than creating a placeholder schema.
2. **Milestone 2: Implement Terraform infrastructure — in-progress.** `[infrastructure/terraform/main.tf:1-133]`, `[infrastructure/modules/pubsub/topics/main.tf:1-31]`, `[infrastructure/modules/bigquery/main.tf:1-8]`, `[infrastructure/terraform/versions.tf:1-12]` Retain reusable topic and dataset modules, Pub/Sub service identity discovery, outputs, and the existing table-scoped IAM pattern; remove topic-schema resources from the Phase 1 path. Keep table creation in SQL DDL, the approved alternative to a Terraform table resource. Validate provider/API prerequisites and module settings; do not invent project-specific values.
3. **Milestone 3: Implement JSON schema-driven BigQuery table creation — blocked on publisher contract.** `[new file: schemas/<approved-schema>.json]`, `[scripts/config_loader.py:1-427]`, `[scripts/apply_ddl.py:1-105]`, `[sql/tables/raw_message.sql:1-7]`, `[tests/unit/test_config_loader.py:1-279]`, `[tests/unit/test_apply_ddl.py:1-238]` Implement validation for BigQuery table-schema JSON under `schemas/`, render SQL column definitions from that single schema source, append only configured Pub/Sub metadata columns, and make the table preflight compare names, types, modes, and nested fields. Do not add `data BYTES` unless the actual publisher schema requires it. Use neutral test-only schema fixtures; create the deployable schema file only from the actual publisher contract.
4. **Milestone 4: Implement native BigQuery subscription and IAM dependencies — in-progress.** `[infrastructure/terraform/main.tf:1-133]`, `[infrastructure/modules/pubsub/bigquery_subscription/main.tf:1-24]`, `[infrastructure/modules/pubsub/bigquery_subscription/variables.tf:1-66]`, `[infrastructure/modules/pubsub/bigquery_subscription/native_subscription.tftest.hcl:1-29]`, `[tests/unit/test_terraform_contract.py:1-44]` Require `use_table_schema = true`, keep metadata settings aligned with the generated table, and keep `drop_unknown_fields` false unless approved. Ensure the table exists and the Pub/Sub service agent has table-scoped `roles/bigquery.dataEditor` before Terraform creates the subscription; test the table target, schema mode, IAM scope, and dependency edge.
5. **Milestone 5: Implement Cloud Build deployment — in-progress.** `[cloudbuild.yaml:1-56]`, `[scripts/deploy_infrastructure.sh:1-94]`, `[scripts/validate_config.sh:1-11]`, `[tests/unit/test_deploy_script.py:1-81]`, `[tests/ci/test_workflows.py:1-42]` Cloud Build invokes the shared deployment script. The deploy phase validates configuration, initializes and validates Terraform, applies a foundation plan for topics and dataset, executes schema-driven DDL, verifies table existence and compatibility, then creates and applies the delivery plan for IAM and the subscription. A Cloud SDK step verifies the deployed subscription with `gcloud pubsub subscriptions describe`. Production approval and invoker restrictions are external trigger controls and remain unverified until the configured trigger is inspected.
6. **Milestone 6: Complete local tests and infrastructure validation — in-progress.** `[tests/unit/test_config_loader.py:1-279]`, `[tests/unit/test_apply_ddl.py:1-238]`, `[tests/unit/test_deploy_script.py:1-81]`, `[tests/unit/test_terraform_contract.py:1-44]`, `[tests/ci/test_workflows.py:1-42]`, `[infrastructure/modules/pubsub/bigquery_subscription/native_subscription.tftest.hcl:1-29]`, `[infrastructure/terraform/versions.tf:1-12]` Cover JSON parsing and invalid schema cases, YAML profiles, deterministic DDL and table compatibility, Terraform resources/IAM/order, Cloud Build stages, approval guards, and YAML structure. Run `uv run ruff check .`, `uv run pytest`, `terraform fmt -check -recursive infrastructure`, `terraform init -backend=false`, `terraform validate`, and `terraform test` when Terraform is available. A plan requires approved non-production credentials and state; record unavailable checks as UNVERIFIED.
7. **Milestone 7: Deploy and verify the prototype in an approved GCP environment — blocked.** `[cloudbuild.yaml:1-56]`, `[scripts/deploy_infrastructure.sh:1-94]`, `[docs/deployment.md:1-60]` After project IDs, resource names, APIs, state bucket, Cloud Build identity, minimum IAM grants, and approval-required trigger are approved, execute the Cloud Build deployment only in the approved prototype environment. Capture the build result, Terraform outputs, and subscription configuration; do not deploy to production as part of this milestone.
8. **Milestone 8: Perform end-to-end sample message testing — blocked.** `[tests/integration/test_pubsub_bigquery.py:1-81]`, `[config/test.yaml:1-16]` Update the gated integration test to require `PUBSUB_BQ_TEST_MESSAGE_FILE` for an approved, non-sensitive JSON sample, attach a unique Pub/Sub attribute for lookup, and verify that the expected row and metadata arrive through the native subscription. Do not embed invented publisher fields; require the approved sample and test project before running. Report the result as UNVERIFIED until executed.
9. **Milestone 9: Update architecture diagrams and technical documentation — in-progress.** `[README.md:1-93]`, `[docs/architecture.md:1-44]`, `[docs/configuration.md:1-55]`, `[docs/deployment.md:1-60]`, `[docs/troubleshooting.md:1-29]`, `[.axis/diagrams/pubsub-bigquery-ingestion.mmd:1-30]`, `[.axis/diagrams/pubsub-bigquery-ingestion.drawio:1-73]`, `[.github/workflows/terraform-ci.yml:1-40]`, `[tests/ci/test_workflows.py:1-60]` Document JSON table-schema mode, the publisher-contract gate, DDL and IAM ordering, Cloud Build prerequisites, approval configuration, failure behavior, and verification. Update both diagrams to include Cloud Build and the dataset-first/table-before-IAM/subscription sequence. Keep GitHub Actions deployment and schema-free claims out of Phase 1 guidance; retain no personal names or ownership references.
10. **Milestone 10: Prepare the Phase 1 prototype for demonstration — pending.** `[README.md:1-93]`, `[docs/deployment.md:1-60]`, `[docs/troubleshooting.md:1-29]`, `[tests/integration/test_pubsub_bigquery.py:1-81]` Assemble the approved non-production deployment evidence, tested sample-message result, clean validation record, and operator runbook. Do not mark the prototype ready while the publisher schema, Cloud Build approval configuration, or GCP integration evidence remains blocked or unverified.

## Milestone status evidence

| Milestone | Status | Evidence |
|---|---|---|
| Finalize architecture and configuration | in-progress | Native delivery exists, but all three profiles remain schema-free and no publisher JSON schema is tracked. |
| Implement Terraform infrastructure | in-progress | Topic, dataset, service identity, table IAM, and native subscription resources exist; Terraform CLI validation is unavailable. |
| Implement JSON schema-driven BigQuery table creation | blocked | No publisher contract or JSON schema is present. |
| Implement native BigQuery subscription and IAM dependencies | in-progress | The native resource and table-IAM dependency exist, but profiles currently select `schema_mode: none`. |
| Implement Cloud Build deployment | in-progress | Cloud Build calls the shared deployment script, which provisions the foundation before DDL and the delivery plan. Production trigger approval and invoker restrictions are external and unverified. |
| Complete local tests and infrastructure validation | in-progress | `uv run ruff check .` passed and `uv run pytest` passed 56 tests. Terraform formatting, validation, and tests remain UNVERIFIED. |
| Deploy and verify the prototype in an approved GCP environment | blocked | Project values, Cloud Build identity, state bucket, trigger approval, and deployment authorization are not present. |
| Perform end-to-end sample message testing | blocked | The publisher JSON contract and approved sample message are absent; no GCP integration has run. |
| Update architecture diagrams and technical documentation | in-progress | README and deployment documentation describe Cloud Build and deferred GitHub Actions deployment; diagram completion remains in progress. |
| Prepare the Phase 1 prototype for demonstration | pending | Depends on schema approval, deployment, sample-message verification, and documentation updates. |

## Acceptance criteria

- [ ] Each environment profile selects table-schema mode and references an approved BigQuery table-schema JSON file; no schema-free fallback or invented publisher fields remain in the Phase 1 path.
- [ ] JSON schema validation rejects malformed files, unsupported BigQuery types/modes, invalid or duplicate field names, path traversal, and metadata-field conflicts before any deployment command runs.
- [ ] SQL DDL is generated from the JSON schema as the sole publisher-field definition; the destination table and configured metadata fields match the native subscription settings.
- [ ] Terraform provisions configured Pub/Sub topics, BigQuery datasets, Pub/Sub service identity, table-scoped BigQuery IAM, and native BigQuery subscriptions without a Python consumer, Cloud Run, Dataflow, or continuously running compute.
- [ ] The table exists and passes schema compatibility checks before the delivery plan; the Pub/Sub service-agent grant precedes subscription creation. No Terraform provisioner executes SQL.
- [ ] Cloud Build runs validation, tests, Terraform initialization/format/validation, staged plans and applies, DDL, table checks, and subscription verification through shared scripts. The production trigger requires explicit approval.
- [x] The GitHub Actions deployment workflow is removed, CI asserts it remains absent, and the Terraform CI workflow is retained; Avro and Protobuf remain deferred.
- [ ] Unit, configuration, Terraform, Cloud Build, deployment-order, and gated integration tests cover the selected path. GCP integration is marked VERIFIED only when run against the approved non-production environment.
- [ ] README, architecture/configuration/deployment/troubleshooting docs, and both diagrams describe the JSON-schema native delivery path and its prerequisites.
- [ ] No custom StreamingPull consumer, Cloud Run ingestion worker, transformation, enrichment, or deduplication remains in the target architecture.

## Definition of Done

Phase 1 is complete only when all acceptance criteria pass and an approved non-production Cloud Build deployment has:

- Created the topic, dataset, schema-driven raw table, required service identity and IAM, and native BigQuery subscription.
- Verified the deployed subscription settings and table schema.
- Delivered an approved sample JSON message to the raw table and recorded the actual integration result.
- Passed local Python, Terraform, Cloud Build configuration, and GCP integration checks.
- Updated the architecture and operator documentation without describing deferred GitHub Actions or worker components as part of the target design.

## Risks & rollback

- **Risk:** The publisher emits a non-JSON body or a JSON shape that differs from the approved table schema. → **Mitigation:** Inspect the existing contract and a representative approved message before creating the schema file or subscription. Preserve the publisher contract; stop if JSON table-schema delivery is incompatible.
- **Risk:** Required or optional field modes, nested fields, or data types cannot be represented by the selected DDL renderer. → **Mitigation:** Implement and test only the types present in the approved contract; reject unsupported schema forms before deployment.
- **Risk:** Pub/Sub metadata fields conflict with publisher fields or are missing from the table. → **Mitigation:** Validate metadata-column names and types against the schema and the `write_metadata` setting before creating the subscription.
- **Risk:** Invalid messages or schema mismatches cause subscription backlog growth. → **Mitigation:** Keep `drop_unknown_fields` disabled unless approved, validate the contract before deployment, and document dead-letter support as inactive until its policy is approved.
- **Risk:** The Pub/Sub service agent or Cloud Build identity lacks required access. → **Mitigation:** Grant the Pub/Sub service agent table-scoped `roles/bigquery.dataEditor`; document and review the minimum Cloud Build permissions before configuring the trigger.
- **Risk:** The delivery Terraform plan runs before the externally created table exists. → **Mitigation:** Apply the foundation first, create and verify the table, then produce the delivery plan. Do not rely on Terraform graph ordering for external DDL.
- **Risk:** Production approval exists only in external trigger configuration, while the build file sets the script's approval guard. → **Mitigation:** Configure the production Cloud Build trigger as approval-required, restrict who can invoke it, and verify that setting before deployment.
- **Risk:** Environment IDs, state bucket, service identity, and publisher schema are unconfirmed. → **Mitigation:** Keep GCP deployment and prototype milestones blocked until approved values and contract evidence are supplied.
- **Rollback:** Review and approve a separate Terraform plan before removing a subscription or changing IAM. Keep topics and datasets by default. Revert source, Cloud Build, and documentation changes as a reviewed change; do not delete resources or state as an automatic rollback.

## Out of scope

- Avro or Protobuf schemas and topic-schema subscriptions.
- GitHub Actions deployment. Retain the existing Terraform CI workflow; it is not a Phase 1 deployment path.
- Dataflow, Cloud Run, custom consumers, transformations, enrichment, deduplication, and advanced data-quality processing.
- Publisher contract changes or any publisher fields not confirmed by the actual contract.
- Project-specific resource values, Cloud Build identities, notification channels, dead-letter settings, and production deployment without approval.

## References

- `AGENTS.md` — repository test command and project conventions.
- `.axis/context/INDEX.md` — available repository context; no Pub/Sub-specific context note is listed.
- [Pub/Sub BigQuery subscriptions](https://cloud.google.com/pubsub/docs/bigquery) — native delivery, schema compatibility, and at-least-once behavior.
- [Create a BigQuery subscription](https://cloud.google.com/pubsub/docs/create-bigquery-subscription) — table-schema mode, JSON message requirements, metadata columns, IAM, and subscription settings.
- [BigQuery table schemas](https://cloud.google.com/bigquery/docs/schemas) — supported table schema fields and types.
- [Terraform `google_pubsub_subscription`](https://registry.terraform.io/providers/hashicorp/google/latest/docs/resources/pubsub_subscription) — provider resource configuration.
- [Cloud Build triggers](https://cloud.google.com/build/docs/automating-builds/create-manage-triggers) — trigger configuration and approval prerequisites.

---

## Execution log — 2026-12-07 06:44 UTC

**Blocked at step 8:** Ruff reports four E501 line-length errors in `scripts/apply_ddl.py` and `scripts/config_loader.py`.
**State on exit:** Implementation changes remain unstaged; the required `uv run pytest` command has not run.
**Suggested next:** Fix the four lint errors, then run `uv run pytest` and stage the reviewed implementation paths.

---

## Execution log — 2026-12-08 07:23 UTC

**Blocked at step 8:** `uv run pytest` fails in `test_validate_phase_never_runs_terraform_apply` because `scripts/validate_config.sh` has line endings that make Bash reject `set -o pipefail`.
**State on exit:** The four Ruff errors are fixed; implementation changes remain unstaged. The test suite reports 36 passed and 1 failed. Terraform is not installed.
**Suggested next:** Normalize the line endings in `scripts/validate_config.sh`, then rerun `uv run pytest`.

---

## Execution log — 2026-12-08 07:26 UTC

**Blocked at step 8:** `git diff --cached --check` reports CRLF line endings as trailing whitespace in staged migration files.
**State on exit:** `uv run pytest` passes all 37 tests. Migration files and plan updates are staged; unrelated worktree changes remain unstaged. Terraform is not installed.
**Suggested next:** Normalize line endings in the staged migration files, rerun the whitespace check and test suite, then review the staged diff.

---

## Execution log — 2026-12-08 08:00 UTC

**Blocked at step 1:** No publisher-approved JSON contract or sample is available, so the environment profiles cannot safely select a deployable schema. Required AXIS references are also missing; sync was not authorized because its preview would overwrite existing edits.
**State on exit:** No implementation files changed. Existing staged and unstaged work remains; this plan note is unstaged. Tests, Terraform checks, and GCP validation were not run.
**Suggested next:** Provide the approved publisher contract and non-sensitive JSON sample, and reconcile the existing AXIS edits before restoring the missing references.

---

## Execution log — 2026-12-08 08:13 UTC

**Blocked at step 6:** `uv run ruff check .` reports B020 in `scripts/bigquery_schema.py` and I001 in `tests/unit/test_apply_ddl.py`; `uv run pytest` did not run.
**State on exit:** Schema-independent implementation changes remain unstaged. Existing staged, unstaged, and untracked work remains. Terraform and GCP checks were not run.
**Suggested next:** Fix the lint findings, rerun `uv run ruff check .` and `uv run pytest`, then continue validation without staging.

---

## Execution log — 2026-12-08 09:18 UTC

**State:** Removed the GitHub Actions deployment workflow, retained Terraform CI, and added a CI assertion that the deployment workflow remains absent. The schema loader rejects field descriptions because the DDL renderer does not preserve them. Updated the deployment sequence and validation record.
**Validation:** `uv run ruff check .` passed. `uv run pytest` passed all 56 tests. Terraform formatting, validation, and tests remain UNVERIFIED. No GCP deployment or integration test has been performed.
**Blockers:** The approved publisher JSON contract and representative sample remain missing. Production Cloud Build trigger approval and invoker restrictions remain unverified.

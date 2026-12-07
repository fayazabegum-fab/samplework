# Plan: Native Pub/Sub-to-BigQuery Migration

**Slug:** `pubsub-bigquery-migration` • **Created:** 2026-12-07
**Source revision:** `e1f7b3d45413fd47c1f1a7cacd9a91a4c7a8a1dc`

## Rationale

- **Problem:** Replace the existing Python StreamingPull and custom BigQuery writer with Google-managed Pub/Sub BigQuery delivery.
- **Approaches considered:** Use a schema-free native subscription that stores each message as bytes; map a confirmed publisher schema into matching BigQuery columns; or change the publisher contract to fit BigQuery.
- **Recommendation:** Preserve the publisher contract and begin with native schema-free delivery to a BigQuery `data` BYTES column. Keep SQL DDL authoritative. Add schema-based delivery only when a real publisher contract requires it; do not create speculative templates.
- **Key tradeoff:** The native path removes custom runtime operations and preserves opaque payloads, but cannot transform incompatible data or provide the worker-generated `ingested_at` field.
- **Open questions:** Whether to write Pub/Sub metadata, which metadata types to use, whether structured schema mapping is needed, dead-letter policy, monitoring thresholds and notification targets, and approved environment values.

## Objective

Replace the custom worker with a configuration-driven Terraform deployment of native Pub/Sub BigQuery subscriptions. Keep environment YAML and SQL DDL, document the staged deployment, and provide tests and CI/CD workflows without creating a runtime, transformation, deduplication, or unverified message schema.

## Context

- **Observed repository state:** `src/main.py`, `src/pubsub/`, and `src/bigquery/` implement the worker; `infrastructure/modules/pubsub/main.tf` creates a pull subscription; the Terraform root creates a worker service account and worker IAM. `config/dev.yaml`, `config/test.yaml`, and `config/prod.yaml` are present. There is no `pipeline.yaml`, `config/templates/`, JSON/Avro/Protobuf schema template, monitoring module, `cloudbuild.yaml`, or GitHub Actions workflow.
- **Observed incompatibility:** The current DDL defines `payload`, message metadata, and `ingested_at`. A schema-free BigQuery subscription writes message bytes to a `data` column; with `write_metadata`, it writes documented Pub/Sub metadata columns. The DDL must match the selected subscription settings. Pub/Sub does not supply the worker's `ingested_at`.
- **Google Cloud constraints:** A BigQuery subscription requires an existing destination table and compatible schema. Without topic/table schema mode, the table needs `data` with type `BYTES`, `STRING`, or `JSON`. Topic-schema and table-schema modes are mutually exclusive. `drop_unknown_fields` applies only with a schema mode. BigQuery subscriptions provide at-least-once delivery, so duplicates remain possible.
- **User-provided constraints:** Keep the existing publisher contract; use SQL DDL as the authoritative table definition; preserve dev/test/prod YAML where useful; do not invent project IDs, resource names, message schemas, or JSON/Avro/Protobuf templates. Do not apply Terraform or deploy without explicit approval.
- **Dependencies and evidence gaps:** The publisher's actual format and schema, environment project IDs and locations, metadata requirements, dead-letter policy, alert thresholds, and CI identity settings are unconfirmed. These block schema-mode configuration and real GCP integration claims, not a schema-free raw-bytes design. `.axis/playbooks/` and `.axis/context/refs/prose-style.md` are absent; `axis sync` was not run because AXIS-managed files are already modified and planning is restricted to `.axis/plans/`.

## Approach

**Chosen:** Keep `config/dev.yaml`, `config/test.yaml`, and `config/prod.yaml` as the environment inputs and continue loading them in Terraform with `yamldecode(file(...))`. Use schema-free delivery to a BigQuery `data` BYTES column as the recommended baseline, pending confirmation. Make metadata, schema selection, field dropping, clustering, labels, optional dead-letter settings, and monitoring thresholds explicit configuration only where their values and table shape are confirmed. Split reusable Pub/Sub topic and subscription module instances so the foundation stage can create topics and datasets before SQL DDL runs. A later full Terraform apply grants the Pub/Sub service agent table-scoped BigQuery access and creates the subscription after a table-existence check, with an explicit IAM dependency. The BigQuery module owns datasets; Terraform grants the required service-agent IAM.

**Alternative considered:** Use topic schema or table schema to map message fields into columns. This is appropriate only if the publisher's real format and schema are supplied and the DDL is proven compatible. Changing the publisher contract is rejected because the user asked to preserve it. Terraform-managed tables could support a single Terraform apply, but SQL DDL remains authoritative.

**Reasoning:** Google documents schema-free BigQuery delivery as writing message bytes to `data`, which fits raw ingestion without assuming the publisher format. It also documents required metadata columns and schema compatibility rules, so configuration and DDL can be checked against the selected native settings. Explicitly separating table creation from subscription creation prevents Terraform from creating a subscription before the DDL table and IAM are ready.

**Left unbuilt:** `pipeline.yaml`, format-specific templates, publisher schema resources, producer changes, custom processing, dead-letter resources unless approved, and any default monitoring thresholds or notification destinations. Add schema-specific configuration only when the actual publisher contract establishes a need.

**Repository mapping:**

```text
config/
  dev.yaml
  test.yaml
  prod.yaml
  # No templates until a real format/schema is confirmed.
infrastructure/
  terraform/
  modules/
    pubsub/
      topics/
      bigquery_subscription/
    bigquery/
    monitoring/
sql/
  tables/
  # No schema fixtures until a real schema is confirmed.
scripts/
tests/
docs/
.github/
  workflows/
cloudbuild.yaml
```

- **Modify:** Existing environment YAML, Terraform root and Pub/Sub/BigQuery modules, DDL and DDL runner, shared validation/deployment scripts, README, architecture diagram and architecture documentation, and tests.
- **Create:** Pub/Sub topic/subscription submodules; monitoring module; `scripts/config_loader.py` for the DDL and validation commands; Cloud Build and GitHub workflow files; configuration, deployment, and troubleshooting documentation; focused tests for native subscription configuration, Terraform dependencies, schema/DDL compatibility, and workflow validation.
- **Remove after reference checks:** The worker entry point, Pub/Sub consumer, BigQuery writer, worker-only tests and integration test, obsolete worker IAM, worker launch documentation, and Pub/Sub client dependency. Keep the DDL runner, SQL, environment configuration, useful validation scripts, and agent/tooling files.

## Steps

1. `[config/dev.yaml:1-10]`, `[config/test.yaml:1-10]`, `[config/prod.yaml:1-10]`, `[infrastructure/terraform/variables.tf:1-13]`, `[infrastructure/terraform/main.tf:1-76]` Update configuration validation and Terraform's YAML mapping for the native subscription. Retain the current environment files; validate resource identifiers and native schema-mode combinations; do not add `config/templates/` or format-specific examples. Add tests for valid raw mode, missing/invalid values, unsupported settings, and conflicting schema modes.
2. `[infrastructure/modules/pubsub/main.tf:1-14]`, `[infrastructure/modules/pubsub/variables.tf:1-30]`, `[infrastructure/modules/pubsub/outputs.tf:1-19]`, `[infrastructure/modules/bigquery/main.tf:1-8]`, `[infrastructure/terraform/main.tf:1-76]`, `[new file: infrastructure/modules/pubsub/topics/main.tf]`, `[new file: infrastructure/modules/pubsub/bigquery_subscription/main.tf]` Split the topic and native-subscription module instances into `module.pubsub_topics` and `module.pubsub_bigquery_subscriptions` so the foundation stage can target topics and datasets without creating the subscription. Replace the pull subscription with `bigquery_config`, expose topic/subscription outputs, and support confirmed native options such as metadata, schema selection, unknown-field handling, labels, and optional dead-letter policy. Remove worker service-account and subscriber grants. Add Pub/Sub service-agent identity discovery and least-privilege BigQuery IAM scoped to the destination table where supported; make the subscription depend on the IAM grant. Create `infrastructure/modules/monitoring/` with required metric, threshold, and notification inputs; keep environment values unset until confirmed.
3. `[sql/tables/raw_message.sql:1-11]`, `[scripts/apply_ddl.py:1-57]`, `[tests/unit/test_apply_ddl.py:1-127]` Retain SQL as the table-definition source and update its fields to match the selected native subscription mode. For schema-free mode, use the documented `data` field and include metadata fields only when `write_metadata` is enabled; remove worker-derived ingestion time unless the publisher contract supplies it. Test rendered DDL and field/type compatibility without inventing publisher fields.
4. `[scripts/deploy_infrastructure.sh:1-30]`, `[scripts/validate_config.sh:1-11]`, `[tests/unit/test_deploy_script.py:1-34]` Implement the reviewed deployment order: a foundation apply targets `module.pubsub_topics` and `module.bigquery`; the DDL runner creates the destination table; a table-existence preflight runs; then a full Terraform apply creates the service-agent IAM and `module.pubsub_bigquery_subscriptions`, with the subscription depending on IAM. Use targeting only for this documented foundation stage, keep Terraform provisioners out of the design, make apply explicitly approval-gated, and test that shared scripts execute these stages in order without an implicit production apply.
5. `[new file: cloudbuild.yaml]`, `[new file: .github/workflows/terraform-ci.yml]`, `[new file: .github/workflows/deploy.yml]` Add Cloud Build validation/plan/deploy and GitHub PR-plan/manual-deploy workflows. Both call the same validation and deployment scripts; GitHub uses Workload Identity Federation and a protected production environment. Configure Cloud Build production approval on its trigger, since approval is a trigger setting. Validate both workflow formats and assert they invoke the shared scripts rather than duplicate infrastructure logic.
6. `[src/main.py:1-80]`, `[src/pubsub/pubsub_consumer.py:1-35]`, `[src/bigquery/bigquery_writer.py:1-60]`, `[src/utils/config_loader.py:1-201]`, `[tests/unit/test_config_loader.py:1-116]`, `[tests/unit/test_ingestion.py:1-122]`, `[tests/unit/test_main.py:1-145]`, `[tests/integration/test_pubsub_bigquery.py:1-91]`, `[pyproject.toml:1-33]` Replace worker-behavior tests with native configuration, schema/DDL, Terraform dependency/IAM/subscription, staged deployment, and CI workflow tests. Move the shared configuration loader to `scripts/config_loader.py` and update DDL/test imports. Add a gated native Pub/Sub-to-BigQuery integration test for an approved non-production project. Search all repository references before removing the worker modules, `src/`, worker tests, and the Pub/Sub client dependency; update or remove obsolete commands and files only after their callers are handled. Preserve dependencies needed by the DDL runner and test suite.
7. `[README.md:1-97]`, `[docs/architecture.md:1-45]`, `[docs/deployment_guide.md:1-81]`, `[docs/setup_guide.md:1-54]`, `[.axis/diagrams/pubsub-bigquery-ingestion.mmd:1]`, `[.axis/diagrams/pubsub-bigquery-ingestion.drawio:1]` Document the managed delivery path, supported configuration modes, IAM, DDL ownership, monitoring, failure behavior, CI/CD, and staged deployment. Update both diagram formats to remove the worker and show the topic, native BigQuery subscription, raw table, DDL, Terraform, and IAM ordering. Add `docs/configuration.md` and `docs/troubleshooting.md`; rename or replace the deployment guide as `docs/deployment.md`, and remove setup/worker instructions after checking links.
8. `[new file: infrastructure/terraform/tests/native_subscription.tftest.hcl]`, `[new file: tests/ci/test_workflows.py]`, `[infrastructure/terraform/versions.tf:1-12]` Run `uv run pytest`, Terraform fmt/validate and a plan where tooling, credentials, and state are available. Add Terraform mocked tests for resource settings and IAM/dependency edges; validate YAML and CI workflow structure. Report GCP integration as UNVERIFIED unless actually run in an approved non-production project.

## Acceptance criteria

- [ ] Terraform creates configured Pub/Sub topics, BigQuery datasets, native BigQuery subscriptions, and required service-agent IAM without a Python consumer, Cloud Run, Dataflow, or continuously running compute.
- [ ] Terraform continues to load environment YAML with `yamldecode()` and validates required settings and identifiers without hardcoded project-specific values.
- [ ] The DDL-created table matches the selected native subscription settings. Schema-free raw mode writes bytes to `data`; metadata fields and schema-specific options are enabled only with a matching table definition.
- [ ] The deployment procedure creates the topic and dataset, runs DDL, verifies the table and IAM, then creates the subscription. No Terraform provisioner executes SQL.
- [ ] Existing publisher contracts are preserved. No missing format templates, publisher schemas, transformations, or deduplication are assumed or introduced.
- [ ] Cloud Build and GitHub Actions both validate and deploy through the same scripts; production deployment requires explicit approval, and GitHub authentication uses Workload Identity Federation.
- [ ] Tests cover configuration, native resource settings and dependencies, IAM scope, DDL/schema compatibility, deployment ordering, and workflow validation. GCP results are reported only if actually executed in an approved project.
- [ ] README, architecture diagram, architecture/configuration/deployment/troubleshooting docs, and repository structure describe the native subscription design.
- [ ] All existing tests still pass after obsolete worker tests and references are removed or replaced.

## Risks & rollback

- **Risk:** A schema-mode mismatch or invalid message can cause delivery failures and backlog growth. → **Mitigation:** Start with schema-free raw bytes; validate any later schema mode against the actual publisher contract and DDL before creating the subscription. Configure a dead-letter topic only after retry and ownership decisions are approved.
- **Risk:** Native subscriptions are at-least-once and can write duplicates. → **Mitigation:** Document duplicate delivery; deduplication remains out of scope.
- **Risk:** Metadata columns or `drop_unknown_fields` do not match the selected schema mode. → **Mitigation:** Validate option combinations and table fields; reject `drop_unknown_fields` when no schema mode is selected.
- **Risk:** The Pub/Sub service agent is missing or lacks BigQuery access when the subscription is created. → **Mitigation:** Provision/resolve the service identity, grant the narrowest supported table-level role, and enforce IAM-before-subscription dependencies.
- **Risk:** SQL DDL and Terraform-managed IAM span deployment stages. → **Mitigation:** Make the sequence explicit in the shared deployment script, check table existence before subscription creation, and keep production apply approval-gated.
- **Risk:** Monitoring thresholds, notification destinations, project IDs, and WIF bindings are unknown. → **Mitigation:** Keep them as required owner inputs; do not substitute sample values or report unrun integration checks as successful.
- **Rollback:** Disable or remove the native subscription only through a separately reviewed Terraform plan. Keep topics and datasets by default; any resource deletion requires explicit approval. Roll back workflow and documentation changes as a reviewed source change.

## Out of scope

- Python ingestion runtime, Cloud Run, Dataflow, continuous compute, payload transformation, enrichment, and deduplication.
- Producer contract changes or unverified JSON, Avro, or Protobuf schemas/templates.
- Terraform-managed BigQuery tables as the default; SQL DDL remains authoritative.
- Real GCP apply, production deployment, merge, or claims of integration success without approved execution.

## References

- `AGENTS.md` — repository test command and project conventions.
- `.axis/context/INDEX.md` — available repository context; playbooks and prose-style reference were not present in this checkout.
- [Pub/Sub BigQuery subscriptions](https://cloud.google.com/pubsub/docs/bigquery) — delivery, schema compatibility, and at-least-once behavior.
- [Create a BigQuery subscription](https://cloud.google.com/pubsub/docs/create-bigquery-subscription) — table requirements, metadata fields, IAM, and subscription options.
- [Terraform `google_pubsub_subscription`](https://registry.terraform.io/providers/hashicorp/google/latest/docs/resources/pubsub_subscription) — provider resource configuration.

---

## Execution log — 2026-12-07 06:44 UTC

**Blocked at step 8:** Ruff reports four E501 line-length errors in `scripts/apply_ddl.py` and `scripts/config_loader.py`.
**State on exit:** Implementation changes remain unstaged; the required `uv run pytest` command has not run.
**Suggested next:** Fix the four lint errors, then run `uv run pytest` and stage the reviewed implementation paths.

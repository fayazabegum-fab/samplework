# Troubleshooting

## Configuration validation fails

Check required project, environment, region, pipeline, schema reference, and resource identifiers. Schema paths must resolve to checked-in SQL under `sql/`. The repository profiles use project-ID placeholders; local deployment validation rejects them until replaced.

`drop_unknown_fields` requires `schema_mode: topic` or `schema_mode: table`. The raw-message DDL only supports schema-free mode. For schema-based delivery, confirm the publisher schema and matching destination DDL before creating the subscription.

## Terraform cannot find the destination table

The first deployment stage creates topics and datasets. The DDL runner must create the table before the full Terraform plan reads it. Confirm the selected config, project, dataset, table, and BigQuery location. The deploy script runs a table preflight before subscription creation.

## Subscription creation reports permission errors

Confirm Pub/Sub and BigQuery APIs are enabled and the Pub/Sub service identity exists. Terraform grants the service agent `roles/bigquery.dataEditor` on the destination table before creating the subscription. For dead-letter delivery, check publisher access to the dead-letter topic and the configured delivery-attempt limit.

Do not grant broad project-level roles to work around a table-scoped IAM error. Review the principal and resource in the Terraform plan.

## Messages are not appearing in BigQuery

Check the native subscription state and backlog in Google Cloud Monitoring. Confirm that the table exists, its schema matches the selected mode, metadata columns match `write_metadata`, and the Pub/Sub service agent has the required access. Schema incompatibility and permission failures can prevent delivery and grow backlog.

Delivery is at least once. Redelivered messages can create duplicate rows; this design does not deduplicate.

## Plans fail or deployment is blocked

`validate` does not use a remote backend. `plan` and `deploy` require `TF_STATE_BUCKET` and authenticated Google Cloud access. `deploy` also requires `TF_APPLY_APPROVED=1`; use it only after an authorized approval. Cloud Build production approval is configured on its trigger. GitHub production approval is configured on its protected environment.

If Terraform is unavailable locally, install the version required by the repository before validating the modules. A Python test pass does not establish that a Terraform plan or GCP deployment succeeded.

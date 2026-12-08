# Architecture

## Managed data path

```mermaid
flowchart LR
    P[Publisher] --> T[Pub/Sub topic]
    T --> S[Native BigQuery subscription]
    S --> B[BigQuery raw table]
    C[Environment YAML] --> TF[Terraform]
    J[Approved BigQuery table-schema JSON] --> D[SQL DDL renderer]
    TF --> T
    TF --> DS[BigQuery dataset]
    DS --> B
    D --> B
    IAM[Pub/Sub service agent] -. table-scoped BigQuery access .-> B
    IAM -. authorized before subscription .-> S
```

Phase 1 delivers JSON messages directly through a native Pub/Sub BigQuery subscription using `use_table_schema`. Terraform provisions the topic, dataset, subscription, service identity, and IAM. Cloud Build orchestrates deployment. The architecture has no custom StreamingPull consumer, Cloud Run service, Dataflow job, continuously running compute, transformation, enrichment, or deduplication.

## Raw table contract

The approved BigQuery table-schema JSON is the source for publisher fields. The SQL DDL renderer creates the table from that schema and appends the configured Pub/Sub metadata columns: `subscription_name STRING`, `message_id STRING`, `publish_time TIMESTAMP`, and `attributes JSON`.

The current profiles still select schema-free mode because the publisher contract and representative JSON sample are missing. This is a blocked configuration state, not the Phase 1 target, and the deploy script rejects it. Do not add a schema file or publisher fields before approval. The existing integration test also remains schema-free and does not verify this architecture.

`scripts/apply_ddl.py` renders the configured resource names and clustering fields, applies the DDL, and checks that the existing table matches the configured schema before subscription creation. The schema helper supports a subset of BigQuery table-schema JSON; compatibility with the actual publisher contract remains pending.

## Delivery and failure behavior

Delivery is at least once. Pub/Sub can redeliver messages, so duplicates are possible. The configuration supports an optional dead-letter topic and delivery-attempt limit. Schema incompatibility, missing permissions, or an unavailable destination can cause delivery failures and backlog growth.

Native delivery does not transform or inspect payloads. Pub/Sub validates JSON messages against the existing table schema. There is no custom acknowledgment loop or deduplication.

## Infrastructure and IAM

Terraform creates Pub/Sub topics, optional dead-letter topics, BigQuery datasets, native BigQuery subscriptions, monitoring policies, and the Pub/Sub service identity. SQL DDL creates destination tables between the foundation and subscription stages.

Terraform grants `roles/bigquery.dataEditor` to the Pub/Sub service agent on each destination table, not the whole dataset. The subscription has an explicit dependency on the table IAM grant. Dead-letter configuration also grants the service agent publisher access to the dead-letter topic.

## Deployment ordering

Cloud Build invokes the shared deployment script to create topics and datasets, create the table from JSON schema, verify its existence and compatibility, grant IAM, create the native subscription, and verify its settings. Terraform provisioners do not run SQL. Production approval and trigger-invoker restrictions are configured outside the build file and must be verified before deployment.

See [configuration](configuration.md), [deployment](deployment.md), and [troubleshooting](troubleshooting.md).

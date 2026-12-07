# Architecture

## Managed data path

```mermaid
flowchart LR
    P[Publisher] --> T[Pub/Sub topic]
    T --> S[Native BigQuery subscription]
    S --> B[BigQuery raw table]
    C[Environment YAML] --> TF[Terraform]
    C --> D[SQL DDL runner]
    TF --> T
    TF --> DS[BigQuery dataset]
    DS --> B
    D --> B
    IAM[Pub/Sub service agent] -. table-scoped BigQuery access .-> B
    IAM -. authorized before subscription .-> S
```

Pub/Sub delivers directly to BigQuery through its managed BigQuery subscription. The repository does not provision a consumer, Cloud Run service, Dataflow job, continuously running compute, transformation, enrichment, or deduplication.

## Raw table contract

The checked-in SQL creates a schema-free table with `data BYTES`. When `write_metadata` is enabled, it also creates `subscription_name STRING`, `message_id STRING`, `publish_time TIMESTAMP`, and `attributes JSON`. It does not create worker-generated ingestion timestamps or partition on fields Pub/Sub does not provide.

The table definition is authoritative in `sql/tables/raw_message.sql`. `scripts/apply_ddl.py` renders the configured resource names and clustering fields, applies the DDL, and can check the existing table before subscription creation. Topic-schema and table-schema modes require a matching publisher contract and table DDL; the raw-message DDL rejects schema modes.

## Delivery and failure behavior

Delivery is at least once. Pub/Sub can redeliver messages, so duplicates are possible. The configuration supports an optional dead-letter topic and delivery-attempt limit. Schema incompatibility, missing permissions, or an unavailable destination can cause delivery failures and backlog growth.

Native delivery does not transform or inspect payloads. In schema-free mode, the payload is stored as bytes. There is no custom acknowledgment loop or deduplication.

## Infrastructure and IAM

Terraform creates Pub/Sub topics, optional topic schemas and dead-letter topics, BigQuery datasets, native BigQuery subscriptions, monitoring policies, and the Pub/Sub service identity. SQL DDL creates destination tables between the foundation and subscription stages.

Terraform grants `roles/bigquery.dataEditor` to the Pub/Sub service agent on each destination table, not the whole dataset. The subscription has an explicit dependency on the table IAM grant. Dead-letter configuration also grants the service agent publisher access to the dead-letter topic.

## Deployment ordering

The shared deployment script runs a foundation apply for topics and datasets, executes each pipeline's DDL, checks the destination table, and then plans and applies IAM and native subscriptions. Terraform provisioners do not run SQL. A single-apply design would require Terraform-managed BigQuery tables instead of the selected SQL-authoritative approach.

See [configuration](configuration.md), [deployment](deployment.md), and [troubleshooting](troubleshooting.md).

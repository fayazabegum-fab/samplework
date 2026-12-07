# Configuration

`config/dev.yaml`, `config/test.yaml`, and `config/prod.yaml` define the project, environment, BigQuery location, pipeline resources, and optional monitoring policies. Terraform reads the selected file with `yamldecode(file(...))`. `scripts/config_loader.py` validates configuration before DDL and deployment commands run.

## Pipeline fields

Each pipeline defines:

| Field | Purpose |
|---|---|
| `name` | Unique pipeline key |
| `topic` | Pub/Sub topic name |
| `subscription` | Native BigQuery subscription name |
| `dataset`, `table` | BigQuery destination |
| `schema_ref` | SQL DDL file under `sql/` |
| `schema_mode` | `none`, `topic`, or `table`; defaults to `none` |
| `write_metadata` | Include Pub/Sub metadata columns; defaults to `true` |
| `drop_unknown_fields` | Drop fields not in the destination schema; requires a schema mode |
| `clustering` | BigQuery clustering columns |
| `labels` | Resource labels |
| `topic_schema` | Publisher-owned Avro or Protobuf schema settings for topic-schema mode |
| `dead_letter` | Optional dead-letter topic and delivery-attempt limit |

Schema-free mode requires a `data` column of type `BYTES`, `STRING`, or `JSON`. If metadata writing is enabled, the table must also contain the matching metadata columns and types. The checked-in raw DDL currently defines `data BYTES` and metadata columns; it omits them when `write_metadata` is false.

Topic-schema mode supports Pub/Sub Avro and Protocol Buffer schemas. Table-schema mode uses the destination table schema. Do not select either mode until the publisher's format and schema are confirmed and the referenced DDL matches. The checked-in raw-message DDL is only valid for schema-free mode. Pub/Sub validates compatibility when it creates the subscription; no publisher schema or format template is included in this repository.

## Validation and identifiers

Validation checks required fields, supported environments and BigQuery locations, project and resource identifiers, unique pipeline resource names, schema references under `sql/`, schema-mode combinations, clustering columns, labels, dead-letter settings, and monitoring thresholds. Environment project IDs remain placeholders until supplied by the project owner.

Monitoring policies are optional. A policy requires a metric filter, comparison, positive threshold, duration, and notification-channel resource names. No threshold or notification destination is assumed in the checked-in environment profiles.

## Example structure

```yaml
environment: dev
project_id: replace-with-gcp-project-id
region: us-central1
pipelines:
  - name: sample
    topic: raw-sample-dev
    subscription: raw-sample-dev-sub
    dataset: raw_dev
    table: sample_messages
    schema_ref: sql/tables/raw_message.sql
    schema_mode: none
    write_metadata: true
    drop_unknown_fields: false
    clustering: []
    labels: {}
labels: {}
```

The example preserves the repository's existing placeholder convention. Replace project IDs and confirm resource names before planning or deployment.

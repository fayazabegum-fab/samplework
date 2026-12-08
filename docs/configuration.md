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
| `schema_ref` | Approved BigQuery table-schema JSON file under `schemas/` |
| `schema_mode` | `table` for the Phase 1 native subscription |
| `write_metadata` | Include Pub/Sub metadata columns; defaults to `true` |
| `drop_unknown_fields` | Must be `false`; `true` is rejected for Phase 1 |
| `clustering` | BigQuery clustering columns |
| `labels` | Resource labels |
| `dead_letter` | Optional dead-letter topic and delivery-attempt limit |

Phase 1 uses JSON messages with native table-schema delivery. The approved JSON table schema is the source for publisher fields; DDL adds the configured Pub/Sub metadata columns. The schema path must refer to an existing JSON file under `schemas/`.

The current environment profiles remain in schema-free mode because the publisher contract and representative message are not available. The deployment script blocks those profiles; they are not valid Phase 1 deployment configurations. Do not add guessed fields or a schema file. Avro, Protobuf, and topic-schema delivery are deferred.

## Validation and identifiers

Validation checks required fields, supported environments and BigQuery locations, project and resource identifiers, unique pipeline resource names, schema references, schema-mode combinations, clustering columns, labels, dead-letter settings, and monitoring thresholds. `drop_unknown_fields: true` is rejected during configuration loading because the Terraform subscription module disables it; this prevents a later delivery-stage plan failure after foundation resources have been created. Environment project IDs remain placeholders until approved values are supplied.

The schema helper accepts a defined subset of BigQuery table-schema JSON and rejects unsupported types or properties. Confirm the approved publisher schema against that subset before deployment. The current integration test still asserts schema-free `data BYTES` behavior; update it only after the publisher contract and a representative sample are approved.

Monitoring policies are optional. A policy requires a metric filter, comparison, positive threshold, duration, and notification-channel resource names. No threshold or notification destination is assumed in the checked-in environment profiles.

Do not use the existing schema-free profiles as examples for a Phase 1 deployment. Set `schema_mode: table` and reference the approved JSON file only after the publisher contract has been reviewed and the file exists. The loader rejects missing schema files.

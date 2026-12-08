#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
terraform_root="$repo_root/infrastructure/terraform"
environment="${1:-dev}"
phase="${2:-validate}"
config_file="$repo_root/config/${environment}.yaml"
cd "$repo_root"

case "$environment" in
  dev|test|prod) ;;
  *)
    printf 'Environment must be dev, test, or prod.\n' >&2
    exit 2
    ;;
esac

case "$phase" in
  validate|plan|deploy) ;;
  *)
    printf 'Phase must be validate, plan, or deploy.\n' >&2
    exit 2
    ;;
esac

if [[ "$phase" == "deploy" && "${TF_APPLY_APPROVED:-0}" != "1" ]]; then
  printf 'Set TF_APPLY_APPROVED=1 only after the deployment has been approved.\n' >&2
  exit 2
fi

terraform_init() {
  : "${TF_STATE_BUCKET:?Set TF_STATE_BUCKET to the approved GCS state bucket}"
  terraform -chdir="$terraform_root" init \
    -backend-config="bucket=${TF_STATE_BUCKET}" \
    -backend-config="prefix=pubsub-bigquery/${environment}" \
    -input=false
}

if [[ "$phase" == "validate" ]]; then
  bash "$repo_root/scripts/validate_config.sh"
  terraform fmt -check -recursive "$repo_root/infrastructure"
  terraform -chdir="$terraform_root" init -backend=false -input=false
  terraform -chdir="$terraform_root" validate
  exit 0
fi

if [[ "$phase" == "deploy" ]]; then
  uv run python - "$config_file" <<'PY'
import sys

from scripts.config_loader import load_config

config = load_config(sys.argv[1], allow_placeholders=True)
invalid = [pipeline.name for pipeline in config.pipelines if pipeline.schema_mode != "table"]
if invalid:
    raise SystemExit(
        "Phase 1 deployment requires table-schema mode for pipelines: "
        + ", ".join(invalid)
    )
PY
fi

uv run python -c \
  'import sys; from scripts.config_loader import load_config; load_config(sys.argv[1])' \
  "$config_file"

terraform fmt -check -recursive "$repo_root/infrastructure"
terraform_init
terraform -chdir="$terraform_root" validate

if [[ "$phase" == "plan" ]]; then
  terraform -chdir="$terraform_root" plan \
    -input=false \
    -target=module.pubsub_topics \
    -target=module.bigquery \
    -var="config_file=../../config/${environment}.yaml"
  exit 0
fi

foundation_plan="$(mktemp "${TMPDIR:-/tmp}/pubsub-bigquery-foundation-${environment}.XXXXXX")"
delivery_plan="$(mktemp "${TMPDIR:-/tmp}/pubsub-bigquery-delivery-${environment}.XXXXXX")"
trap 'rm -f "$foundation_plan" "$delivery_plan"' EXIT

terraform -chdir="$terraform_root" plan \
  -input=false \
  -target=module.pubsub_topics \
  -target=module.bigquery \
  -var="config_file=../../config/${environment}.yaml" \
  -out="$foundation_plan"
terraform -chdir="$terraform_root" apply -input=false "$foundation_plan"

pipeline_names="$(
  uv run python -c \
    'import sys; from scripts.config_loader import load_config; print("\n".join(p.name for p in load_config(sys.argv[1]).pipelines))' \
    "$config_file"
)"
while IFS= read -r pipeline_name; do
  [[ -n "$pipeline_name" ]] || continue
  uv run python -m scripts.apply_ddl \
    --config "$config_file" \
    --pipeline "$pipeline_name"
  uv run python -m scripts.apply_ddl \
    --config "$config_file" \
    --pipeline "$pipeline_name" \
    --check-only
done <<< "$pipeline_names"

terraform -chdir="$terraform_root" plan \
  -input=false \
  -var="config_file=../../config/${environment}.yaml" \
  -out="$delivery_plan"
terraform -chdir="$terraform_root" apply -input=false "$delivery_plan"

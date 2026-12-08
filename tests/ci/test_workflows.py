from __future__ import annotations

from pathlib import Path

import yaml

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SHARED_DEPLOY_COMMAND = "scripts/deploy_infrastructure.sh"


def _load_yaml(path: Path) -> dict[str, object]:
    return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader)


def test_cloud_build_uses_shared_validation_and_deployment_script() -> None:
    build = _load_yaml(REPOSITORY_ROOT / "cloudbuild.yaml")
    steps = build["steps"]
    assert isinstance(steps, list)
    script_steps = [step for step in steps if isinstance(step, dict)]
    commands = [str(argument) for step in script_steps for argument in step["args"]]

    assert any(SHARED_DEPLOY_COMMAND in command and "validate" in command for command in commands)
    assert any(SHARED_DEPLOY_COMMAND in command and "deploy" in command for command in commands)
    validate_step = next(step for step in script_steps if step.get("id") == "validate")
    validate_command = str(validate_step["args"])
    module_root = "infrastructure/modules/pubsub/bigquery_subscription"
    assert f"terraform -chdir={module_root} init" in validate_command
    assert f"terraform -chdir={module_root} validate" in validate_command
    assert f"terraform -chdir={module_root} test" in validate_command
    module_init = validate_command.index(f"terraform -chdir={module_root} init")
    module_validate = validate_command.index(f"terraform -chdir={module_root} validate")
    module_test = validate_command.index(f"terraform -chdir={module_root} test")
    assert module_init < module_validate < module_test
    assert "set -euo pipefail" in validate_command
    deploy_step = next(step for step in script_steps if step.get("id") == "approved-deploy")
    assert "TF_APPLY_APPROVED=1" in deploy_step["env"]
    verify_step = next(step for step in script_steps if step.get("id") == "verify-subscriptions")
    assert "google-cloud-cli" in verify_step["name"]
    assert "gcloud pubsub subscriptions describe" in str(verify_step["args"])
    assert "subscriptions.tsv" in str(deploy_step["args"])
    step_ids = [str(step.get("id")) for step in script_steps]
    assert step_ids.index("unit-tests") < step_ids.index("validate")
    assert step_ids.index("validate") < step_ids.index("approved-deploy")
    assert step_ids.index("approved-deploy") < step_ids.index("verify-subscriptions")


def test_github_workflows_share_scripts_and_use_workload_identity() -> None:
    ci = _load_yaml(REPOSITORY_ROOT / ".github/workflows/terraform-ci.yml")
    deploy = _load_yaml(REPOSITORY_ROOT / ".github/workflows/deploy.yml")
    ci_text = str(ci)
    deploy_text = str(deploy)

    assert SHARED_DEPLOY_COMMAND in ci_text
    assert "google-github-actions/auth@v2" in ci_text
    assert "workload_identity_provider" in ci_text
    assert SHARED_DEPLOY_COMMAND in deploy_text
    assert "google-github-actions/auth@v2" in deploy_text
    assert "workload_identity_provider" in deploy_text
    assert "${{ inputs.environment }}" in deploy_text
    assert "TF_APPLY_APPROVED" in deploy_text

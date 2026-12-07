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
    assert any(SHARED_DEPLOY_COMMAND in command and "plan" in command for command in commands)
    assert any(SHARED_DEPLOY_COMMAND in command and "deploy" in command for command in commands)
    deploy_step = next(step for step in script_steps if step.get("id") == "approved-deploy")
    assert "TF_APPLY_APPROVED=1" in deploy_step["env"]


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

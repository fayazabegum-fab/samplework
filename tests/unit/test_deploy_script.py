from __future__ import annotations

import os
import subprocess
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def _terraform_stub(tmp_path: Path) -> tuple[Path, Path]:
    terraform_calls = tmp_path / "terraform-calls.txt"
    terraform_executable = tmp_path / "terraform"
    terraform_executable.write_text(
        "#!/bin/sh\n"
        'printf "%s\\n" "$*" >> "$TERRAFORM_CALLS"\n',
        encoding="utf-8",
    )
    terraform_executable.chmod(0o755)
    return terraform_executable, terraform_calls


def test_validate_phase_never_runs_terraform_apply(tmp_path: Path) -> None:
    _, terraform_calls = _terraform_stub(tmp_path)
    environment = {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "TERRAFORM_CALLS": str(terraform_calls),
    }

    subprocess.run(
        [
            "bash",
            str(REPOSITORY_ROOT / "scripts/deploy_infrastructure.sh"),
            "dev",
            "validate",
        ],
        check=True,
        env=environment,
        capture_output=True,
        text=True,
    )

    assert all("apply" not in call.split() for call in terraform_calls.read_text().splitlines())


def test_deploy_phase_requires_approval_before_terraform_runs(tmp_path: Path) -> None:
    _, terraform_calls = _terraform_stub(tmp_path)
    environment = {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "TERRAFORM_CALLS": str(terraform_calls),
    }

    result = subprocess.run(
        [
            "bash",
            str(REPOSITORY_ROOT / "scripts/deploy_infrastructure.sh"),
            "dev",
            "deploy",
        ],
        check=False,
        env=environment,
        capture_output=True,
        text=True,
    )

    assert result.returncode == 2
    assert "only after the deployment has been approved" in result.stderr
    assert not terraform_calls.exists()


def test_deploy_phase_rejects_schema_free_profiles_before_terraform(
    tmp_path: Path,
) -> None:
    _, terraform_calls = _terraform_stub(tmp_path)
    environment = {
        **os.environ,
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "TERRAFORM_CALLS": str(terraform_calls),
        "TF_APPLY_APPROVED": "1",
    }

    result = subprocess.run(
        [
            "bash",
            str(REPOSITORY_ROOT / "scripts/deploy_infrastructure.sh"),
            "dev",
            "deploy",
        ],
        check=False,
        env=environment,
        capture_output=True,
        text=True,
    )

    assert result.returncode != 0
    assert "requires table-schema mode" in result.stderr
    assert not terraform_calls.exists()


def test_deploy_script_keeps_the_native_delivery_stages_in_order() -> None:
    script = (REPOSITORY_ROOT / "scripts/deploy_infrastructure.sh").read_text(
        encoding="utf-8"
    )
    foundation_apply = script.index("-target=module.pubsub_topics")
    ddl_apply = script.index("-m scripts.apply_ddl")
    table_check = script.index("--check-only")
    delivery_plan = script.rindex("terraform -chdir=")

    assert foundation_apply < ddl_apply < table_check < delivery_plan


def test_plan_phase_only_plans_the_foundation() -> None:
    script = (REPOSITORY_ROOT / "scripts/deploy_infrastructure.sh").read_text(
        encoding="utf-8"
    )
    plan_branch = script.split('if [[ "$phase" == "plan" ]]', maxsplit=1)[1].split(
        "fi",
        maxsplit=1,
    )[0]

    assert "-target=module.pubsub_topics" in plan_branch
    assert "-target=module.bigquery" in plan_branch
    assert "scripts.apply_ddl" not in plan_branch

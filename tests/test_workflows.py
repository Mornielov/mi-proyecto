"""
Los workflows de GitHub Actions: que sean YAML válido y que el de
Cloudflare no falle mientras no haya token (un fallo en cada fusión
asustaría sin que haya nada roto).

    python -m pytest tests/test_workflows.py
"""

from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

WORKFLOWS = Path(__file__).resolve().parent.parent / ".github" / "workflows"


@pytest.mark.parametrize("path", sorted(WORKFLOWS.glob("*.yml")), ids=str)
def test_every_workflow_is_valid_yaml_with_jobs(path):
    data = yaml.safe_load(path.read_text(encoding="utf-8"))

    assert data["jobs"]


def test_cloudflare_is_skipped_until_it_is_configured():
    data = yaml.safe_load(
        (WORKFLOWS / "web-cloudflare.yml").read_text(encoding="utf-8")
    )
    steps = data["jobs"]["deploy"]["steps"]

    # Los secretos no se pueden usar en un "if": se pasan por una
    # variable de entorno. Y todo lo que toca Cloudflare depende de ella.
    assert all("secrets." not in str(step.get("if", "")) for step in steps)

    for step in steps:
        if "cloudflare/wrangler-action" in step.get("uses", ""):
            assert step["if"] == "env.HAS_CLOUDFLARE == 'true'"

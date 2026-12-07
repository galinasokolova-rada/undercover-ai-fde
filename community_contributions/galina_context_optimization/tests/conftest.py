"""Fixtures that stage only the intended development inputs."""

import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
INPUT_FILES = (
    "claims.json",
    "policies.json",
    "plans.json",
    "policy_wording.md",
    "policy_wording_short.md",
)


@pytest.fixture
def staged(tmp_path: Path) -> Path:
    path = tmp_path / "inputs"
    path.mkdir()
    for name in INPUT_FILES:
        shutil.copyfile(REPO / "data" / name, path / name)
    return path

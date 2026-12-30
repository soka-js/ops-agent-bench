"""The agent is frozen before the held-out questions and the exam (ADR 0020, T3)."""
import hashlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FROZEN = {
    "prompts/agent_v2.md": "fc01a3090ae81708003803ae03c383a5bd2f1ebb6e7a19286845900a51b268b5",
    "prompts/house_rules.md": "696895ffeeb15ad47a7de51ce1f3ed6db4b9a5e29d910945f288d6361d9a5529",
    "prompts/format_retry.md": "e24d395a6b2fb8b25d5f9a9400af4710d293a84d4ed1c7969e1e28bbf1ecfd8e",
    "scripts/agent.py": "92edd0a1f1708a13fcc1bc4474b0c15efabe423d0788dc4a3d04522ac1738fad",
    "scripts/local_model.py": "73582c9375f4575ef6cbf28d381c69a1bd5c9a6645124dccd371c4810ce333aa",
    "scripts/models.py": "275119091b670e5fd9a1ee6c7e413c406634d38d160d6ac75e2392e67a036ff4",
    "scripts/tools.py": "2985e6e1d201d93dee6ea48e91efada8e93af7767dbcb84aada7859d708ba5c9",
    "scripts/grade.py": "a09832e8ae6bd64f6a142db058ae98715ff5c2bef051b503ce2128e381aa6913",
}


@pytest.mark.parametrize("name", FROZEN)
def test_the_agent_does_not_change(name: str) -> None:
    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == FROZEN[name]

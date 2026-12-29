"""The adjusted baseline is frozen before the exam (ADR 0017, A5)."""
import hashlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
FROZEN = {
    "scripts/lexical_v2.py": "ec5590e6ea86cabd703792d4fdf216e922bc73d2d18ec26bb98bb16e20eaa3bf",
    "config/lexical_v2.toml": "7e4c0151191ab2588b1bfe8fad91f0ea89eae43d766546b5ba7e5f7c6fdc0330",
}


@pytest.mark.parametrize("name", FROZEN)
def test_the_adjusted_baseline_does_not_change(name: str) -> None:
    assert hashlib.sha256((ROOT / name).read_bytes()).hexdigest() == FROZEN[name]

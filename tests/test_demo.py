"""The live demo must keep working: it is run on stage."""

import subprocess
import sys
from pathlib import Path

DEMO = Path(__file__).resolve().parents[1] / "demo" / "handmade.py"


def test_handmade_demo_disassembles_and_runs_its_code_object() -> None:
    process = subprocess.run([sys.executable, str(DEMO)], capture_output=True, text=True, timeout=30, check=False)

    assert process.returncode == 0, process.stderr
    assert "JUMP_BACKWARD" in process.stdout
    assert "gcd(48, 18) = 6" in process.stdout
    assert "gcd(1071, 462) = 21" in process.stdout

"""Runs the JavaScript tests of the web page (tests/js) with node. Skipped when node is not installed."""

import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_page_scripts_pass_their_node_tests():
    result = subprocess.run(["node", "--test", *map(str, sorted((ROOT / "tests" / "js").glob("*.test.mjs")))],
                            capture_output=True, text=True, cwd=ROOT)
    assert result.returncode == 0, result.stdout[-3000:] + result.stderr[-1000:]

"""Check the runtime requirement before loading Gateway implementation modules."""

import subprocess
import sys
from pathlib import Path

import pytest

TOOLS_DIR = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize("entrypoint", ["esp_iris.py", "system_update_bundle.py"])
def test_entrypoint_rejects_unsupported_python(entrypoint):
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import runpy, sys; sys.version_info = (3, 9, 0); "
                "runpy.run_path(sys.argv[1], run_name='__main__')"
            ),
            str(TOOLS_DIR / entrypoint),
        ],
        cwd=TOOLS_DIR,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode != 0
    assert "Python 3.10 or newer" in result.stderr
    assert "Traceback" not in result.stderr

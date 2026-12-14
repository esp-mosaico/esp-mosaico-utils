"""IDF must not restart its interpreter and discard a worker's USB lock FDs."""
import json
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from mosaico_cli import host


@pytest.mark.skipif(os.name == "nt", reason="IDF locale re-exec is POSIX-only")
@pytest.mark.parametrize("inherited_locale", ["C", "issue59_missing.UTF-8"])
def test_idf_locale_is_usable_without_interpreter_restart(inherited_locale):
    inherited = dict(os.environ, LC_ALL=inherited_locale, PYTHONCOERCECLOCALE="0", PYTHONUTF8="0")
    original = inherited.copy()
    prepared = host.idf_locale_environment(Path(sys.executable), inherited)
    assert inherited == original
    assert prepared["LC_ALL"] != inherited_locale
    # Mirror IDF's startup check in a fresh process, including locale precedence.
    result = subprocess.run([sys.executable, "-c", """
import codecs, json, locale
language, encoding = locale.getlocale()
print(json.dumps([language, codecs.lookup(encoding).name]))
"""], env=prepared, capture_output=True, text=True, check=True)
    language, encoding = json.loads(result.stdout)
    assert language and not language.lower().startswith(("tr", "az", "lt", "kk"))
    assert encoding.startswith("utf")
    # Keep an already compatible locale and the caller's other settings intact.
    assert host.idf_locale_environment(Path(sys.executable), prepared) == prepared


def test_windows_does_not_probe_or_change_posix_locale():
    inherited = {"LC_ALL": "C", "PATH": "original"}
    with patch.object(host, "host_platform", return_value="windows"), \
         patch.object(host.subprocess, "run") as run:
        assert host.idf_locale_environment(Path(sys.executable), inherited) == inherited
    run.assert_not_called()


@pytest.mark.parametrize("outcome", [
    subprocess.CompletedProcess([], 1, "", "no compatible locale"),
    subprocess.CompletedProcess([], 0, '[]', ""),
    subprocess.TimeoutExpired("locale probe", 10),
])
def test_locale_probe_failure_is_an_environment_error(outcome):
    with patch.object(host, "host_platform", return_value="macos"), \
         patch.object(host.subprocess, "run") as run:
        if isinstance(outcome, Exception):
            run.side_effect = outcome
        else:
            run.return_value = outcome
        with pytest.raises(host.HostEnvironmentError, match="Unicode locale"):
            host.idf_locale_environment(Path(sys.executable), {})

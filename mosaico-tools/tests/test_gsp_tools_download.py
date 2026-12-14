"""Application GSP version policy delegates to shared acquisition."""
import importlib.util
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("gsp_tools_download", ROOT / "tools/gsp-sim/fetch_gspc.py")
fetch = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(fetch)


def test_upgrade_bootstrap_ignores_old_managed_component():
    # Reconfigure resolves GSPC before the component manager installs the new
    # runtime. The upgrade command must not select that old runtime's compiler.
    for simulator, version in ((False, fetch.PINNED_GSPC_VERSION),
                               (True, fetch.PINNED_GSP_VERSION)):
        argv = ['fetch_gspc.py', '--pinned'] + (['--sim'] if simulator else [])
        with patch.object(fetch.sys, 'argv', argv), \
                patch.object(fetch, 'resolve_release', return_value=Path('/tmp/tool')) as release, \
                patch.object(fetch, 'resolve_gsp_root', side_effect=AssertionError('stale component consulted')):
            assert fetch.main() == 0
        assert release.call_args.kwargs['version'] == version
        assert release.call_args.kwargs['product'] == ('sim' if simulator else 'gspc')


def test_explicit_tool_pin_overrides_application_and_managed_component():
    for simulator, version in ((False, '0.5.0'), (True, '1.4.0')):
        argv = ['fetch_gspc.py', '--tool-version', version] + (['--sim'] if simulator else [])
        with patch.object(fetch.sys, 'argv', argv), \
                patch.object(fetch, 'resolve_release', return_value=Path('/tmp/tool')) as release, \
                patch.object(fetch, 'resolve_gsp_root', side_effect=AssertionError('component consulted')):
            assert fetch.main() == 0
        assert release.call_args.kwargs['version'] == version
        assert release.call_args.kwargs['product'] == ('sim' if simulator else 'gspc')


def test_project_gspc_marker_overrides_component(tmp_path):
    component = tmp_path / 'managed_components' / 'espressif__esp-gsp'
    component.mkdir(parents=True)
    (component / '.gspc_version').write_text('0.1\n')
    (tmp_path / '.gspc_version').write_text('0.2\n')
    assert fetch.gspc_version(component, tmp_path) == '0.2'
    (tmp_path / '.gspc_version').write_text('   \n')
    assert fetch.gspc_version(component, tmp_path) == '0.1'
    (tmp_path / '.gspc_version').unlink()
    assert fetch.gspc_version(component, tmp_path) == '0.1'


def test_cmake_selects_project_then_matching_component_marker(tmp_path):
    import shutil
    import subprocess
    import pytest

    if not shutil.which('cmake'):
        pytest.skip('CMake unavailable')
    component = tmp_path / 'managed_components/espressif__esp-gsp'
    component.mkdir(parents=True)
    (component / 'idf_component.yml').write_text(f'version: "{fetch.PINNED_GSP_VERSION}"\n')
    (component / '.gspc_version').write_text('0.3\n')
    module = ROOT / 'cmake/gsp_compiler.cmake'
    (tmp_path / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.16)
project(test NONE)
set(GSPC_EXECUTABLE "{Path('/tmp/compiler').as_posix()}")
include("{module.as_posix()}")
file(WRITE "${{CMAKE_BINARY_DIR}}/pin" "${{MOSAICO_GSPC_VERSION}}")
''')
    build = tmp_path / 'build'
    def configure(*extra):
        result = subprocess.run(['cmake', '-S', str(tmp_path), '-B', str(build), *extra],
                                capture_output=True, text=True)
        assert result.returncode == 0, result.stderr
        return (build / 'pin').read_text()
    assert configure() == '0.3'
    (tmp_path / '.gspc_version').write_text('0.4\n')
    assert configure() == '0.4'
    (tmp_path / '.gspc_version').write_text('\n')
    assert configure() == '0.3'
    (tmp_path / '.gspc_version').unlink()
    # Dots in the expected version must match literally, not as regex wildcards.
    (component / 'idf_component.yml').write_text(f'version: "{fetch.PINNED_GSP_VERSION.replace(".", "x")}"\n')
    assert configure() == fetch.PINNED_GSPC_VERSION
    (component / 'idf_component.yml').write_text('version: "0.1"\n')
    assert configure() == fetch.PINNED_GSPC_VERSION
    assert configure('-DMOSAICO_GSPC_VERSION=0.9') == '0.9'

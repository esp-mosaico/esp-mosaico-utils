"""Host behavior of the actual ESP-IDF components with local SDK fixtures."""
from pathlib import Path
import shutil
import subprocess

import pytest

WEB = Path(__file__).resolve().parents[1] / "components/esp_mosaico_settings_web"
FIXTURES = Path(__file__).parent / "fixtures/settings_web"


def _cxx():
    compiler = shutil.which("c++") or shutil.which("g++") or shutil.which("clang++")
    if not compiler:
        pytest.skip("C++ compiler required")
    return compiler


def _build(tmp_path, source, *components):
    source = FIXTURES / source
    exe = tmp_path / f"{source.stem}.exe"
    subprocess.run([_cxx(), "-std=c++17", "-Wall", "-Wextra", "-Werror",
                    "-I", tmp_path, "-I", source.parent, "-I", WEB / "include",
                    source, *components, "-o", exe], check=True, timeout=45)
    return exe


def test_session_window_and_portal_dns(tmp_path):
    subprocess.run([_build(tmp_path, "session_dns.cpp")], check=True, timeout=10)


@pytest.fixture(scope="module")
def softap(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("hotspot")
    for hdr in ("esp_log.h", "esp_mac.h", "esp_netif.h", "esp_random.h",
                "esp_wifi.h", "lwip/sockets.h", "mbedtls/platform_util.h"):
        path = tmp_path / hdr
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('#include "sdk.hpp"\n')
    return _build(tmp_path, "softap.cpp", WEB / "SoftAp.cpp")


@pytest.mark.parametrize("scenario", [
    "normal", "read_ps", "stop_ap", "mode_sta", "start_sta", "restore_ps",
    "invalid_ap_ip", "startup_rollback", "dns_bind",
])
def test_softap_lifecycle_and_restore_idempotency(softap, scenario):
    subprocess.run([softap, scenario], check=True, timeout=10)


def test_portal_and_lankey_end_to_end_with_browser_bundle(tmp_path):
    node = shutil.which("node")
    if not node:
        pytest.skip("Node.js required")
    probe = subprocess.run(
        [_cxx(), "-x", "c++", "-", "-lcrypto", "-o", tmp_path / "evp_probe"],
        input=b"#include <openssl/evp.h>\nint main(){return EVP_aes_128_gcm()==0;}\n",
        capture_output=True, timeout=15,
    )
    if probe.returncode:
        pytest.skip("OpenSSL libcrypto headers required")
    exe = _build(tmp_path, "portal/main.cpp", WEB / "LanKey.cpp", WEB / "Portal.cpp", "-lcrypto")
    subprocess.run([node, FIXTURES / "portal/submit.cjs", WEB / "vendor/lan.min.js", exe],
                   check=True, timeout=20)


@pytest.mark.parametrize("worker", [False, True])
def test_device_enrollment_confirmation_and_private_storage(tmp_path, worker):
    example = WEB.parents[1] / "examples/phone_setup"
    for name, text in {
        "esp_timer.h": "#include <cstdint>\nint64_t esp_timer_get_time();",
        "esp_random.h": "#include <cstddef>\nvoid esp_fill_random(void *, size_t);",
        "esp_err.h": '#include "esp_http_server.h"',
        "nvs.h": """
using nvs_handle_t = int;
enum { NVS_READONLY, NVS_READWRITE, ESP_ERR_NVS_NOT_FOUND };
esp_err_t nvs_open(const char *, int, int *);
void nvs_close(int);
esp_err_t nvs_get_str(int, const char *, char *, size_t *);
esp_err_t nvs_set_str(int, const char *, const char *);
esp_err_t nvs_erase_key(int, const char *);
esp_err_t nvs_commit(int);
""",
        "mbedtls/platform_util.h": "inline void mbedtls_platform_zeroize(void *p, size_t n) { memset(p,0,n); }",
    }.items():
        path = tmp_path / name
        path.parent.mkdir(exist_ok=True)
        path.write_text(text + "\n")
    extra = []
    if worker:
        for name in ("esp_event.h", "esp_netif.h", "esp_wifi.h", "freertos/FreeRTOS.h",
                     "freertos/task.h", "src/libs/qrcode/qrcodegen.h"):
            header = tmp_path / name
            header.parent.mkdir(parents=True, exist_ok=True)
            header.write_text('#include "worker_sdk.hpp"\n')
        extra = ["-DWORKER_TEST", "-I", example / "starter", "-I", WEB.parent / "esp_mosaico_app_recovery/include",
                 FIXTURES / "worker.cpp", example / "starter/app_phone.cpp"]
    exe = _build(tmp_path, "enrollment.cpp", *extra, "-I", example, "-I", FIXTURES / "portal",
                 "-I", WEB.parent / "esp_mosaico_battery_guard/include")
    subprocess.run([exe], check=True, timeout=10)


def test_phone_demo_offline():
    import sys
    if not sys.platform.startswith("linux") or not all(shutil.which(t) for t in ("node", "cmake", "c++")):
        pytest.skip("The loopback rehearsal requires Linux, Node, CMake and C++")
    pytest.importorskip("cryptography")
    subprocess.run([sys.executable, WEB.parents[1] / "examples/phone_setup/demo.py", "--self-test"],
                   check=True, timeout=30)


def test_restricted_phone_rehearsal(tmp_path, monkeypatch, capsys):
    import runpy
    import sys
    if not sys.platform.startswith("linux") or not all(shutil.which(t) for t in ("node", "cmake", "c++")):
        pytest.skip("Requires Linux, Node, CMake and C++")
    pytest.importorskip("cryptography")
    demo = runpy.run_path(str(WEB.parents[1] / "examples/phone_setup/demo.py"))

    def denied(*args):
        raise PermissionError

    monkeypatch.setitem(demo["serve"].__globals__, "HTTPServer", denied)
    demo["serve"](tmp_path, "127.0.0.1", True)
    assert "HTTP unverified" in capsys.readouterr().out
    with pytest.raises(PermissionError):
        demo["serve"](tmp_path, "127.0.0.1", False)

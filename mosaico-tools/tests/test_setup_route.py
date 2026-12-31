from pathlib import Path
import shutil
import subprocess
import pytest


def test_phone_route(tmp_path):
    compiler = shutil.which("c++") or shutil.which("g++")
    if not compiler:
        pytest.skip("C++ compiler required")
    include = Path(__file__).resolve().parents[1] / "components/esp_mosaico_settings_web/include"
    src = tmp_path / "routes.cpp"
    src.write_text("""
#include "mosaico_setup_route.hpp"
using namespace mosaico_web;
static_assert(choose_route(Mode::Auto, true) == Route::Lan);
static_assert(choose_route(Mode::Auto, false) == Route::Hotspot);
static_assert(choose_route(Mode::Auto, true, true) == Route::Hotspot);
static_assert(choose_route(Mode::LanOnly, false) == Route::Unavailable);
static_assert(choose_route(Mode::LanOnly, true, true) == Route::Unavailable);
static_assert(choose_route(Mode::HotspotOnly, true) == Route::Hotspot);
""")
    subprocess.run([compiler, "-std=c++17", "-I", include, "-fsyntax-only", src], check=True)

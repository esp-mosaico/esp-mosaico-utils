"""Design recommendations only. No UI, network or device actions."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mosaico_cli.cli import build_parser
from mosaico_cli.errors import SelectionError
from mosaico_cli.settings_plan import settings_plan


def recommend(app_type, *options, workspace=None):
    args = build_parser().parse_args(["project", "settings-plan", "--app-type", app_type, *options])
    return settings_plan(args, SimpleNamespace(workspace=workspace))


@pytest.mark.parametrize("kind,entry,alternative", [
    ("utility", "top-right-gear", "swipe-down"),
    ("clock", "swipe-down", "tap-to-reveal-gear"),
    ("fullscreen", "swipe-down", "long-press-empty-area"),
    ("game", "pause-menu", "main-menu"),
    ("camera", "toolbar-gear", "swipe-down"),
    ("minimal", "compact-button", "swipe-down"),
])
def test_entry_by_type_and_preservation(kind, entry, alternative):
    plan = recommend(kind, "--has-settings")
    assert plan["entry"] == entry and plan["alternative"] == alternative
    assert plan["surface"] == ("compact-sheet" if kind == "minimal" else "settings")
    assert plan["language"] == "settings/app-language"
    assert not plan["phone_setup"]
    assert any("Back" in x for x in plan["checks"])
    preserved = recommend(kind, "--existing-entry", "--locale", "es", "--locale", "fr")
    assert preserved["entry"] == preserved["language"] == "preserve"
    assert preserved["surface"] == "existing" and preserved["alternative"] is None


def test_language_only_no_empty_menu_or_extra_portal():
    sheet = recommend("minimal", "--locale", "es", "--locale", "en")
    assert sheet["surface"] == "language-sheet" and not sheet["phone_setup"]
    empty = recommend("game", "--text-free")
    assert empty["entry"] == "none" and empty["checks"] == [] and not empty["language"]
    assert recommend("utility", "--locale", "ES", "--locale", "es")["entry"] == "none"
    assert recommend("game", "--text-free", "--has-settings")["entry"] == "pause-menu"
    phone = recommend("utility", "--locale", "en", "--phone-setup")
    assert phone["phone_setup"] == "settings/scan-to-configure" and not phone["language"]
    assert phone["surface"] == "settings"
    with pytest.raises(SelectionError):
        recommend("utility", "--locale", "../en")
    with pytest.raises(SystemExit):
        recommend("clock", "--locale", "es", "--text-free")


def test_no_gesture_over_existing_content():
    for kind in ("clock", "fullscreen", "game", "camera", "utility", "minimal"):
        result = recommend(kind, "--gesture-conflict")
        assert result["entry"] in ("visible-gear", "top-right-gear", "pause-menu", "toolbar-gear", "compact-button")
        assert result["alternative"] in (None, "main-menu")
    assert recommend("clock", "--existing-entry", "--gesture-conflict")["entry"] == "preserve"


def test_existing_project_is_read_only_and_does_not_guess_locales(tmp_path):
    workspace = SimpleNamespace(root=tmp_path, recovery_project=tmp_path / "recovery")
    (tmp_path / "CMakeLists.txt").write_text("project(aforo)")
    args = ("--project", str(tmp_path))
    unknown = recommend("utility", *args, workspace=workspace)
    assert unknown["entry"] == "inspect" and unknown["review"]
    assert not (tmp_path / "mosaico-locales.json").exists()
    raw = json.dumps(dict(app_locales=["es"], design_locale="es", default_locale="es",
                          fallback_locale="es", publication_locale="en", media_locale="es"))
    config = tmp_path / "mosaico-locales.json"
    config.write_text(raw)
    result = recommend("utility", *args, workspace=workspace)
    assert result["entry"] == "none" and result["app_locales"] == ["es"]
    assert config.read_text() == raw
    assert len(list(tmp_path.iterdir())) == 2

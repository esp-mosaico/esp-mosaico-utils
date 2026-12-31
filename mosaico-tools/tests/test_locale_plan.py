"""Project-local agreements must not expand the release/1 device contract."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mosaico_cli.errors import SelectionError
from mosaico_cli.ideas_listing import project_listing_init, audit_text
from mosaico_cli.locale_plan import PLAN, EVIDENCE, acceptance, check_media, load_plan, publication, tag


def plan(root):
    obj = dict(design_locale="es", app_locales=["es", "en"], default_locale="es",
               fallback_locale="en", publication_locale="en", media_locale="es")
    (root / PLAN).write_text(json.dumps(obj))
    return obj


@pytest.mark.parametrize("bad", ["../es", "es/FR", "en_US", "es--419", " ", "en\n", None, 1])
def test_invalid_tags(bad):
    with pytest.raises(SelectionError):
        tag(bad)


def test_agreement(tmp_path):
    assert tag("ZH-hant-tw") == "zh-Hant-TW"
    assert tag("es-419") == "es-419"
    assert publication(tmp_path) == (None, "zh-CN")
    obj = plan(tmp_path)
    assert publication(tmp_path) == (obj, "en")
    with pytest.raises(SelectionError, match="conflicts"):
        publication(tmp_path, "zh-CN")
    for values in (["es", "ES"], ["fr", "en"], ["es"]):
        (tmp_path / PLAN).write_text(json.dumps(dict(obj, app_locales=values)))
        with pytest.raises(SelectionError):
            load_plan(tmp_path)


@pytest.mark.parametrize("lang,heading", [(None, "Español"), ("fr", "Français"), ("es-MX", "es-MX")])
def test_fallback_does_not_append_native_section(tmp_path, lang, heading):
    if lang is None:
        plan(tmp_path)
    (tmp_path / "CMakeLists.txt").write_text("project(aforo)")
    res = project_listing_init(SimpleNamespace(language=lang, project=str(tmp_path)), SimpleNamespace(workspace=SimpleNamespace(root=tmp_path, recovery_project=tmp_path / "recovery")))
    assert res["publication_locale"] == res["template_locale"] == "en"
    assert res["media_locale"] == (lang or "es")
    text = (tmp_path / "website/README.md").read_text()
    assert "## Compatibility and versions" in text and f"## {heading}" not in text
    assert text.count("\n## ") == 8
    device = json.loads((tmp_path / "mosaico-ideas.json").read_bytes())["device"]
    assert device["default_locale"] == "en" and set(device["presentations"]) == {"zh-CN", "en"}
    assert "English standard" in audit_text("# Aforo\n\n## Novedades\nHola", "Notas")[0]


def test_capture_font_and_media_evidence(tmp_path):
    obj = plan(tmp_path)
    for i in range(3):
        Image.new("RGB", (480, 480), (i, 12, 34)).save(tmp_path / f"{i}.png")
    font = ROOT / "templates/hello_world/components/app_hello/ui/fonts/DejaVuSans.ttf"
    (tmp_path / "ui.ttf").write_bytes(font.read_bytes())
    es = dict(source="simulator", screens=["0.png", "1.png"], layout_ok=True,
              fonts={"ui.ttf": "¡Aforo! áéíóúñ¿ 0123456789"})
    Image.new("RGB", (480, 480), (99, 88, 77)).save(tmp_path / "neutral.png")
    evidence = dict(languages={"ES": es}, media_locales={"0.png": "en", "neutral.png": "und", "demo.mp4": "fr"})
    def check():
        (tmp_path / EVIDENCE).write_text(json.dumps(evidence))
        return acceptance(tmp_path, obj)
    assert any("en:" in x for x in check()["blockers"])
    evidence["languages"]["en"] = dict(es, screens=["1.png", "2.png"])
    result = check()
    assert not result["blockers"]
    check_media(tmp_path, dict(covers=["0.png", "neutral.png"], resources=["2.png"]), result)
    assert any("0.png: declared en, expected media language es" in x for x in result["review"])
    assert not any("0.png: screenshot evidence" in x for x in result["review"])
    assert any("demo.mp4" in x for x in result["review"])
    assert any("2.png" in x for x in result["review"])
    assert not any("neutral.png" in x for x in result["review"])
    evidence["languages"]["es"] = es
    with pytest.raises(SelectionError, match="Duplicate"):
        check()
    evidence["languages"].pop("es")
    es["fonts"]["ui.ttf"] = "中"
    assert any("U+4E2D" in x for x in check()["blockers"])
    es["fonts"] = {"../outside.ttf": "abc"}
    assert any("relative" in x for x in check()["blockers"])
    es.update(fonts={"ui.ttf": "ABC"}, layout_ok=False)
    assert any("layout" in x for x in check()["blockers"])
    es.update(layout_ok=True, screens=["0.png", "0.png"])
    assert check()["blockers"]


def test_cli_locale_check_and_stale_screens(tmp_path):
    from mosaico_cli.cli import build_parser
    from mosaico_cli.locale_plan import project_locale_check
    (tmp_path / "CMakeLists.txt").write_text("project(aforo)")
    args = build_parser().parse_args(["project", "locale-check", "--project", str(tmp_path)])
    plan(tmp_path)
    for i in range(2):
        Image.new("RGB", (480, 480), (0, i, 42)).save(tmp_path / f"{i}.png")
    item = dict(source="device", screens=["0.png", "1.png"], text_free=True, layout_ok=True)
    (tmp_path / EVIDENCE).write_text(json.dumps(dict(languages={"es": item, "en": item})))
    ctx = SimpleNamespace(workspace=SimpleNamespace(root=tmp_path, recovery_project=tmp_path / "recovery"))
    result = project_locale_check(args, ctx)
    assert result["ok"] and any("identical" in w for w in result["review"])
    Image.new("RGB", (320, 200)).save(tmp_path / "1.png")
    result = project_locale_check(args, ctx)
    assert not result["ok"] and any("480x480" in b for b in result["blockers"])


def test_literal_gsp_glyphs_checked_even_if_omitted_from_evidence(tmp_path):
    obj = plan(tmp_path)
    ui = tmp_path / "components/app/ui"
    ui.mkdir(parents=True)
    font = ROOT / "templates/hello_world/components/app_hello/ui/fonts/DejaVuSans.ttf"
    (ui / "base.ttf").write_bytes(font.read_bytes())
    (ui / "main.json").write_text(json.dumps({"font": "base.ttf", "objects": [
        {"text": "Hello", "font_charset": "中"}]}))
    (tmp_path / EVIDENCE).write_text('{"languages": {}}')
    result = acceptance(tmp_path, obj)
    assert any("U+4E2D" in b for b in result["blockers"])

def test_legacy_plan_preserves_requested_media_and_file(tmp_path):
    obj = plan(tmp_path)
    del obj["media_locale"]
    for language, expected in [("es", "en"), ("fr-CA", "en"), ("zh-CN", "zh-CN"), ("en", "en")]:
        obj["publication_locale"] = language
        raw = json.dumps(obj)
        (tmp_path / PLAN).write_text(raw)
        result, selected = publication(tmp_path, language)
        assert result["publication_locale"] == selected == expected
        assert result["media_locale"] == language
        assert (tmp_path / PLAN).read_text() == raw
    obj["media_locale"] = "../es"
    (tmp_path / PLAN).write_text(json.dumps(obj))
    with pytest.raises(SelectionError):
        load_plan(tmp_path)


def test_media_may_be_different_from_copy(tmp_path):
    obj = plan(tmp_path)
    (tmp_path / EVIDENCE).write_text(json.dumps({"media_locales": {
        "cover.png": "ES", "movie.mp4": "es", "home.png": "es"}}))
    Image.new("RGB", (1280, 720)).save(tmp_path / "cover.png")
    im = Image.new("RGB", (480, 480))
    im.save(tmp_path / "home.png")
    from hashlib import sha256
    digest = sha256(im.convert("RGBA").tobytes()).hexdigest()
    result = dict(plan=obj, screens={"es": {"original": digest}}, review=[])
    check_media(tmp_path, dict(covers=["cover.png"], resources=["home.png"]), result)
    assert not result["review"]
    obj["media_locale"] = "en"
    check_media(tmp_path, dict(covers=["cover.png"], resources=["home.png"]), result)
    assert any("expected en" in w for w in result["review"])
    assert any("movie.mp4" in w for w in result["review"])

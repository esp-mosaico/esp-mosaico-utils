"""Exercise listing policy independently of the protocol's ZIP validity."""
from pathlib import Path
import re
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tests/fixtures"))
from listing import complete, valid_listing
from mosaico_cli.errors import SelectionError
from mosaico_cli.ideas_listing import template, audit_text, listing_audit, project_listing_init
from mosaico_cli.ideas_listing_preview import project_listing_preview
from mosaico_cli.ideas_release import validate_release
from mosaico_cli.platform_upload import project_upload


@pytest.mark.parametrize("lang", ["en", "zh-CN"])
def test_template_rules(lang):
    text = complete(lang)
    assert not audit_text(text, "Update", "1.0.0")
    assert audit_text(template(lang), "Update", "1.0.0")
    assert audit_text(text, "", "1.0.0")
    assert audit_text(text, "Update", "2.0.0")
    assert audit_text(text.replace("Example", "", 1), "Update")
    assert audit_text(text.replace("| Example |", "| |"), "Update")
    assert audit_text("~~~\n" + text + "\n~~~", "Update")
    assert audit_text(re.sub(r"^\|.*$", "", text, flags=re.M), "Update")
    assert audit_text(re.sub(r"^## .*?$", "", text, count=1, flags=re.M), "Update")


def test_init_preserves_author_work(tmp_path, monkeypatch):
    monkeypatch.setattr("mosaico_cli.project.resolve_project", lambda *args: tmp_path)
    args = SimpleNamespace(project=str(tmp_path), language="zh-CN")
    ctx = SimpleNamespace(workspace=None)
    project_listing_init(args, ctx)
    page = tmp_path / "website/README.md"
    assert page.read_text(encoding="utf-8") == template(args.language)
    page.write_text("my work")
    with pytest.raises(SelectionError):
        project_listing_init(args, ctx)
    assert page.read_text() == "my work"


def test_preview_uses_only_zip_and_cannot_overwrite(tmp_path):
    package = tmp_path / "test.zip"
    package.write_bytes(valid_listing())
    release = validate_release(package)
    args = SimpleNamespace(package=package, output=tmp_path / "index.html")
    result = project_listing_preview(args, None)
    html = args.output.read_text(encoding="utf-8")
    assert result["sha256"] == release.archive_sha256 and not result["listing"]["blockers"]
    assert html.count("<table>") == 3 and "First release" in html and "data:image/png;base64," in html
    assert 'src="home.png"' not in html and "<script>" not in html and "default-src 'none'" in html
    assert "测试" in html and "Test" in html and result["sha256"] in html
    with pytest.raises(SelectionError):
        project_listing_preview(args, None)
    assert args.output.read_text(encoding="utf-8") == html
    package.write_bytes(b"invalid")
    with pytest.raises(SelectionError):
        project_listing_preview(SimpleNamespace(package=package, output=tmp_path / "bad.html"), None)
    assert not (tmp_path / "bad.html").exists()


def test_duplicate_shots_stop_upload_before_account(tmp_path, monkeypatch):
    raw = valid_listing(duplicate=True)
    result = listing_audit(validate_release(raw))
    assert result["unique_screenshots"] == 1 and result["blockers"]
    package = tmp_path / "release.zip"
    package.write_bytes(raw)
    monkeypatch.setattr("mosaico_cli.platform_upload.credential", lambda *a: pytest.fail("account access"))
    with pytest.raises(SelectionError, match="480x480"):
        project_upload(SimpleNamespace(create=True, update=None, yes=True, package=package), None)


@pytest.mark.parametrize("version", ["1.0.0", "v1.0.0", "V1.0.0"])
def test_release_prefix_is_display_only(version):
    from ideas_release import upload
    from mosaico_cli.ideas_listing_preview import render

    text = complete("en")
    for cell in ("1.0.0", "v1.0.0", "V1.0.0"):
        assert not audit_text(text.replace("1.0.0", cell), "Update", version)
    for cell in ("vv1.0.0", "1.0.1", "1.0.0 notes"):
        assert audit_text(text.replace("1.0.0", cell), "Update", version)
    release = validate_release(upload(version)[2])
    assert "<dd>v1.0.0</dd>" in render(release, listing_audit(release))
    assert release.firmware["release"] == version
    assert audit_text(text.replace("1.0.0", "ersion"), "Update", "version")


@pytest.mark.parametrize("locale", ["en", "zh-CN"])
@pytest.mark.parametrize("existing", [False, True])
def test_listing_language_seeds_only_new_device_defaults(tmp_path, monkeypatch, locale, existing):
    import json
    monkeypatch.setattr("mosaico_cli.project.resolve_project", lambda *args: tmp_path)
    config = tmp_path / "mosaico-ideas.json"
    original = "en" if locale == "zh-CN" else "zh-CN"
    if existing:
        raw = json.dumps({"website": {"readme": "website/README.md"}, "device": {"default_locale": original}})
        config.write_text(raw)
    project_listing_init(SimpleNamespace(project=str(tmp_path), language=locale), SimpleNamespace(workspace=None))
    assert json.loads(config.read_bytes())["device"]["default_locale"] == (original if existing else locale)
    if existing:
        assert config.read_text() == raw
    assert (tmp_path / "website/README.md").read_text(encoding="utf-8") == template(locale)


@pytest.mark.parametrize("example", [
    "# Todo\n\nA Todo List for today.", "Use `{{CODE}}` or ``{{token}}``.",
    "<!-- TODO: internal {{DRAFT}} -->", "~~~\n{{EXAMPLE}}\n~~~", "    {{CODE}}",
])
def test_prose_ignores_examples_comments_and_todo_names(example):
    text = complete("en").replace("# Example", "# Todo", 1)
    assert not audit_text(text + "\n\nUsage examples\n\n" + example.replace("# Todo", "Todo"), "Update\n\n" + example)


@pytest.mark.parametrize("marker", ["{{name}}", "待填写", "TODO", "TBD", "FIXME: complete"])
def test_unfilled_prose_blocks_both_documents(marker):
    text = complete("en")
    assert audit_text(text + "\n\n" + marker, "Release")
    assert audit_text(text, "Release\n\n" + marker)


@pytest.mark.parametrize("lang,title", [("en", "Credits"), ("zh-CN", "原作与致谢")])
def test_visible_headings_and_duplicate_detection(lang, title):
    styled = complete(lang).replace("## " + title, "## **" + title + "**")
    assert not audit_text(styled, "Update")
    assert audit_text(styled + "\n## " + title + "\nMore", "Update")


@pytest.mark.parametrize("lang,label", [
    ("en", "Return to Vibe Mode:"), ("zh-CN", "**返回 Vibe Mode**："),
])
def test_return_instructions_must_have_visible_content(lang, label):
    text = complete(lang)
    for blank in ("", " — ", " <!-- later -->", " ..."):
        empty = re.sub(re.escape(label) + r".*", label + blank, text)
        assert empty != text
        assert any("return to Vibe Mode" in err for err in audit_text(empty, "Update"))
    assert not audit_text(text, "Update")

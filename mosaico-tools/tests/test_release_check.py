"""Offline pipeline failure contracts. No accounts or devices."""
import json
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mosaico_cli import release_check as rc
from mosaico_cli.cli import build_parser
from mosaico_cli.errors import SelectionError


@pytest.fixture
def local(tmp_path, monkeypatch):
    # Bind lazy command imports before substituting this test's project resolver.
    parser = build_parser()
    project = tmp_path / "sample"
    project.mkdir()
    monkeypatch.setattr(rc, "resolve_project", lambda *a: project)
    monkeypatch.setattr("mosaico_cli.project.resolve_project", lambda *a: project)
    tool = tmp_path / "root/a/b/c/d/tool.py"
    tool.parent.mkdir(parents=True)
    tool.touch()
    args = parser.parse_args(["project", "release-check", "--project", str(project),
                              "--output", str(tmp_path / "dist")])
    return project, tool, args


def test_no_transfer_options(local):
    for opt in ("--yes", "--check-urls", "--reviewed-sha256"):
        with pytest.raises(SystemExit):
            build_parser().parse_args(["project", "release-check", "--project", "app", "--output", "dist", opt])
    with pytest.raises(SelectionError, match="Vibe"):
        rc.release_check(local[2], None, None)


def test_create_once_and_preserve_failed_runs(local, monkeypatch):
    project, tool, args = local
    args.language = "en"
    first = rc.release_check(args, None, tool)
    assert not first["ok"] and first["blockers"][0]["stage"] == "materials"
    page = project / "website/README.md"
    assert "## Getting started and controls" in page.read_text(encoding="utf-8")
    page.write_text("Author edits")
    monkeypatch.setattr(rc, "_invoke", lambda *a: {"ok": False, "errors": ["missing field"]})
    second = rc.release_check(args, None, tool)
    assert first["report"] != second["report"] and Path(first["report"]).is_file()
    assert second["blockers"][0]["message"] == "missing field"
    assert page.read_text() == "Author edits"
    assert not second["artifacts"]


def test_frozen_hash_stops_before_packaging(local, monkeypatch):
    project, tool, args = local
    (project / "mosaico-ideas.json").write_text('{"firmware":"app.irisfw"}')
    (project / "app.irisfw").write_bytes(b"fixture")
    args.expect_sha256 = "a" * 64
    calls = []
    def fake(tool, app, workspace, command, *params):
        calls.append(command)
        return {"ok": True, "sha256": "b" * 64, "official_validator": True}
    monkeypatch.setattr(rc, "_invoke", fake)
    result = rc.release_check(args, None, tool)
    assert calls == ["audit-repo", "inspect-fw"]
    assert not result["uploaded"] and result["blockers"][0]["action"] == "verify_input"
    assert json.loads(Path(result["report"]).read_text()) == result


def test_preserve_partial_listing_and_restore_missing_page(local):
    project, tool, args = local
    folder = project / "website"
    folder.mkdir()
    page = folder / "readme.md"
    page.write_text("original")
    result = rc.release_check(args, None, tool)
    assert result["blockers"][0]["action"] == "edit_and_rerun"
    assert list(folder.iterdir()) == [page] and page.read_text() == "original"
    page.unlink()
    cfg = project / "mosaico-ideas.json"
    cfg.write_text('{"website":{"readme":"website/README.md"}}')
    old = cfg.read_bytes()
    rc.release_check(args, None, tool)
    assert cfg.read_bytes() == old
    assert "长按电源键" in (folder / "README.md").read_text()


def test_wrong_workspace_before_output(local):
    project, tool, args = local
    with pytest.raises(SelectionError, match="workspace"):
        rc.release_check(args, SimpleNamespace(root=project), tool)
    assert not Path(args.output).exists()


def test_bundle_and_inspection_errors(local, monkeypatch):
    project, tool, args = local
    monkeypatch.setenv("HOME", str(project))
    monkeypatch.setenv("USERPROFILE", str(project))
    args.bundle = "~/tested.irisfw"
    (project / "mosaico-ideas.json").write_text('{"firmware":"other.irisfw"}')
    calls = []
    def run(cmd, **kwargs):
        assert cmd[cmd.index("--bundle") + 1] == str(project / "tested.irisfw")
        assert kwargs["env"]["GIT_ALLOW_PROTOCOL"] == ""
        calls.append(cmd[3])
        bad = cmd[3] == "inspect-fw"
        return SimpleNamespace(returncode=2 if bad else 0, stdout=json.dumps(
            {"ok": False, "errors": ["wrong chip", "signed"]} if bad else {"ok": True}))
    monkeypatch.setattr(rc.subprocess, "run", run)
    result = rc.release_check(args, None, tool)
    assert calls == ["audit-repo", "inspect-fw"]
    assert [b["message"] for b in result["blockers"]] == result["stages"]["inspect-fw"]["errors"]


def test_all_audit_findings(local, monkeypatch):
    project, tool, args = local
    (project / "mosaico-ideas.json").write_text("{}")
    monkeypatch.setattr(rc, "_invoke", lambda *a: dict(ok=False, errors=["links", "language"],
                        listing={"blockers": ["screenshots", "screenshots"]}))
    result = rc.release_check(args, None, tool)
    assert [b["message"] for b in result["blockers"]] == ["screenshots", "links", "language"]
    assert not result["artifacts"]


def test_starter_and_partial_update_choices(local, tmp_path, monkeypatch):
    project, tool, args = local
    first = rc.release_check(args, None, tool)
    assert first["checklist"]["ask"] == ["source", "video", "screenshots"]
    assert first["checklist"]["items"]["preview"]["status"] == "waiting"
    args.decisions = tmp_path / "owner.json"
    args.decisions.write_text(json.dumps(dict(project="sample", source="firmware-only", video="skip")))
    args.update = "draftA"
    # A failed technical check must preserve the unanswered question without
    # inferring consent from the previous run or the release kind.
    monkeypatch.setattr(rc, "_invoke", lambda *a: {"ok": False, "errors": ["incomplete listing"]})
    result = rc.release_check(args, None, tool)
    assert result["checklist"]["ask"] == ["screenshots"]
    assert result["checklist"]["items"]["source"]["status"] == "reuse"
    assert result["checklist"]["items"]["target"]["status"] == "waiting"
    assert not result["uploaded"] and not result["checklist"]["upload_authorized"]


@pytest.mark.parametrize("fields", [
    {"project": "other"}, {"public_id": "draftB"}, {"video": "maybe"},
    {"upload": True}, {"rights": True}, {"preview_id": "skip"}, {"screenshots": 1},
])
def test_invalid_decisions_never_scaffold_or_approve(local, tmp_path, fields):
    project, tool, args = local
    args.decisions = tmp_path / "preferences.json"
    args.update = "draftA"
    args.decisions.write_text(json.dumps({"project": "sample", **fields}))
    report = rc.release_check(args, None, tool)
    assert report["status"] == "blocked" and report["blockers"][0]["stage"] == "decisions"
    assert not report["checklist"]["upload_authorized"] and not report["uploaded"]
    assert not list(project.iterdir())


def test_ignore_untrusted_checkout_decisions(local):
    project, tool, args = local
    pref = project / "release-decisions.json"
    pref.write_text('{"project": ".", "source": "public-repo"}')
    assert "source" in rc.release_check(args, None, tool)["checklist"]["ask"]
    args.decisions = pref
    assert rc.release_check(args, None, tool)["blockers"][0]["stage"] == "decisions"


def test_reuse_is_not_completion_and_preview_is_current(capsys):
    from mosaico_cli.release_checklist import checklist, print_checklist
    report = dict(project="sample", status="review_required", report="report.json", blockers=[],
                  review=["Inspect font rights"], reminders=["Check privacy"], sha256="a" * 64,
                  artifacts={"html": "detail.html"}, stages={
                      "localization": {"media_locale": "es", "sources": {"es": "simulator"}},
                      "upload-preview": {"preview_id": "id", "media_summary": {"unique_native_480x480_count": 2}},
                  })
    prefs = dict(source="source-archive", video="reuse", screenshots="add-device")
    result = checklist(report, "major", "existing", prefs)
    assert not result["ask"] and len(result["actions"]) == 4
    assert result["items"]["screenshots"]["reported_source"] == "simulator"
    report["checklist"] = result
    print_checklist(report)
    text = capsys.readouterr().out
    assert "Inspect font rights" in text and "detail.html" in text and "[ask]" not in text
    report["sha256"] = "b" * 64
    report["stages"]["upload-preview"]["source_archives"] = [{"ok": True}]
    changed = checklist(report, "patch", "existing", {"source": "firmware-only"})
    assert any("conflict" in note for note in changed["actions"])
    assert changed["items"]["preview"]["sha256"] == report["sha256"]
    assert changed["items"]["preview"]["status"] == "review"

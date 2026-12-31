"""Local release pipeline. Only the trusted launcher supplies the audit adapter."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace

from .errors import MosaicoError, SelectionError
from .ideas_archive import project_validate, read_source, source_path
from .ideas_content import require, strict_json
from .ideas_listing import project_listing_init, sections, template
from .locale_plan import acceptance, check_media, publication, template_locale
from .ideas_listing_preview import project_listing_preview
from .project import resolve_project
from .release_checklist import checklist, load_decisions
from .platform_upload import public_id


def _invoke(tool, project, workspace, command, *args):
    # Select the launcher's pinned CLI explicitly. No shell, account, URL checks
    # or transfer options are accepted from the application or its manifest.
    env = dict(os.environ, UV_OFFLINE="1", GIT_ALLOW_PROTOCOL="", GIT_NO_LAZY_FETCH="1", PYTHONDONTWRITEBYTECODE="1",
               MOSAICO_RELEASE_PYTHON=sys.executable)
    proc = subprocess.run([sys.executable, "-B", str(tool), command,
                           "--project", str(project), "--workspace", str(workspace), *args],
                          cwd=workspace, env=env, capture_output=True, encoding="utf-8",
                          errors="replace", timeout=180)
    try:
        result = json.loads(proc.stdout or proc.stderr)
    except ValueError:
        raise SelectionError(f"{command} returned no JSON. Check the release Python and requirements-ideas.txt.")
    if not isinstance(result, dict):
        raise SelectionError(f"Invalid response from {command}")
    if command in ("audit-repo", "inspect-fw") and proc.returncode == 2 and result.get("errors"):
        result["ok"] = False
        return result
    if proc.returncode or result.get("ok") is False:
        issues = result.get("errors") or [result.get("error") or f"{command} failed"]
        raise SelectionError(" | ".join(map(str, issues)))
    return result


def release_check(args, workspace, tool):
    if not tool or not tool.is_file():
        raise SelectionError("Use the Vibe workspace mosaico.py launcher with the release skill installed.")
    if args.update is not None and not public_id(args.update):
        raise SelectionError("Use --update with a draft public ID, without a URL or path.")
    if len(tool.parents) < 5:
        raise SelectionError("Invalid Vibe release adapter path")
    vibe = tool.parents[4].resolve()
    if workspace is not None and workspace.root.resolve() != vibe:
        raise SelectionError("Use the release launcher from the selected Vibe workspace")
    project = resolve_project(workspace, args.project, Path.cwd()).resolve()
    output = Path(args.output).expanduser().resolve()
    if output == project or (project in output.parents and output.relative_to(project).parts[0] not in ("dist", "build")):
        raise SelectionError("Use dist/ or build/ inside the app, or a separate output directory.")
    try:
        output.mkdir(parents=True, exist_ok=True)
        run = Path(tempfile.mkdtemp(prefix=project.name + "-", dir=output))
    except OSError as exc:
        raise SelectionError(f"Cannot create release output: {exc}") from exc
    report = dict(command="project release-check", project=str(project), report=str(run / "report.json"),
                  uploaded=False, checklist={}, reminders=[], stages={}, blockers=[], review=[], warnings=[], artifacts={})
    context = SimpleNamespace(workspace=workspace)
    kind = args.release_kind or ("patch" if args.update else "new")
    archive = run / "release.zip"
    page = run / "detail.html"
    stages = report["stages"]
    stage = "materials"

    def record(name, result):
        stages[name] = result
        for key in ("review", "warnings", "reminders"):
            for message in result.get(key, []):
                if message not in report[key]:
                    report[key].append(message)
        return result

    def block(name, message, action):
        if any(item["message"] == message for item in report["blockers"]):
            return
        report["blockers"].append(dict(stage=name, message=message, action=action))

    def helper(command, *options):
        return _invoke(tool, project, vibe, command, *options)

    def pipeline():
        nonlocal stage
        plan, locale = publication(project, args.language)
        config = project / "mosaico-ideas.json"
        website = project / "website"
        existing = website.is_dir() and any(p.name.casefold() == "readme.md" for p in website.iterdir())
        if not config.exists() and existing:
            block(stage, "Create mosaico-ideas.json pointing to the existing website README. Preserve its spelling.",
                  "edit_and_rerun")
            return
        if not config.exists():
            record(stage, project_listing_init(args, context))
            block(stage, "Created listing starter files. Complete the author configuration, text and media.",
                  "edit_and_rerun")
        else:
            author = strict_json(read_source(source_path(project, config.name), 65536))
            require(isinstance(author, dict), "Expected an author configuration object")
            site = author.get("website")
            if isinstance(site, dict) and site.get("readme") == "website/README.md" and not existing:
                record(stage, project_listing_init(args, context))
                block(stage, "Complete the restored website README and check the changelog.", "edit_and_rerun")
                return
            if existing and isinstance(site, dict) and site.get("readme") == "website/README.md" and not (website / "README.md").exists():
                block(stage, "Match website.readme to the existing README filename including case.", "edit_and_rerun")
                return
            record(stage, {"config": str(config)})
            if plan or locale != template_locale(locale):
                stage = "localization"
                result = acceptance(project, plan) if plan else {"blockers": [], "review": []}
                result["publication_locale"] = template_locale(locale)
                result["media_locale"] = plan["media_locale"] if plan else locale
                if plan and isinstance(site, dict):
                    check_media(project, site, result)
                page_name = site.get("readme") if isinstance(site, dict) else None
                body = sections(read_source(source_path(project, page_name)).decode("utf-8"))
                base = template_locale(locale)
                if not (sections(template(base)).keys() & (body.keys() - {"#"})):
                    result["blockers"].append(f"Use the {base} listing template for {locale}.")
                record(stage, result)
                for message in result["blockers"]:
                    block(stage, message, "edit_and_rerun")
                if result["blockers"]:
                    return
            stage = "audit-repo"
            override = project / Path(args.bundle).expanduser() if args.bundle else None
            flags = ["--bundle", str(override)] if override else []
            audit = record(stage, helper(stage, "--release-kind", kind, *flags))
            for message in (audit.get("listing") or {}).get("blockers", []):
                block("listing", message, "edit_and_rerun")
            if audit.get("ok") is not True:
                for message in audit.get("errors") or ["Audit incomplete"]:
                    block(stage, message, "diagnose_and_rerun")
                return
            stage = "inspect-fw"
            bundle = override or source_path(project, author.get("firmware"))
            inspected = record(stage, helper(stage, "--bundle", str(bundle)))
            if inspected.get("ok") is not True:
                for message in inspected.get("errors") or ["Firmware inspection incomplete"]:
                    block(stage, message, "verify_input")
                return
            expected = inspected["sha256"]
            require(inspected.get("official_validator") is True, "No official firmware verification")
            require(not args.expect_sha256 or args.expect_sha256.lower() == expected,
                    "Firmware differs from the supplied SHA-256. Locate the tested build.")
            stage = "package"
            package = record(stage, helper(stage, "--bundle", str(bundle), "--expect-sha256", expected,
                                          "--release-kind", kind, "--in-place", "--output", str(archive)))
            require(package["firmware_sha256"] == expected, "Packaged firmware differs from inspected input")
            stage = "validate"
            options = SimpleNamespace(package=archive, output=page)
            validated = record(stage, project_validate(options, context))
            require(validated["sha256"] == package["sha256"], "ZIP changed after packaging")
            report["artifacts"]["zip"] = str(archive)
            report["sha256"] = validated["sha256"]
            report["firmware_sha256"] = expected
            stage = "listing-preview"
            preview = record(stage, project_listing_preview(options, context))
            require(preview["sha256"] == report["sha256"], "Rendered ZIP differs from validated ZIP")
            report["artifacts"]["html"] = str(page)
            stage = "upload-preview"
            target = ["--update", args.update] if args.update else ["--create"]
            preflight = record(stage, helper("upload", "--preview", "--package", str(archive),
                                             "--release-kind", kind, *target))
            require(preflight["command"] == "upload-preview" and
                    preflight["sha256"] == report["sha256"] == hashlib.sha256(archive.read_bytes()).hexdigest(),
                    "Upload preview differs from validated ZIP")
            listing = validated["listing"]["blockers"]
            for message in listing:
                block("listing", message, "edit_and_rerun")
            for message in preflight["blockers"]:
                if message not in listing:
                    block(stage, message, "supply_input")
    choices = {}
    try:
        stage = "decisions"
        choices = load_decisions(getattr(args, "decisions", None), project, args.update)
        stage = "materials"
        pipeline()
    except (KeyError, TypeError) as exc:
        block(stage, f"Invalid input or incompatible release adapter: {exc}", "verify_input")
    except (MosaicoError, OSError, ValueError, ImportError, subprocess.TimeoutExpired) as exc:
        action = {"inspect-fw": "verify_input", "localization": "edit_and_rerun"}.get(stage, "diagnose_and_rerun")
        block(stage, str(exc), action)
    report["next_steps"] = {
        "edit_and_rerun": "Correct the listed author fields using the selected template. Rerun with the same firmware.",
        "diagnose_and_rerun": "Resolve the reported failure before retrying. Do not remove checks or substitute artifacts.",
        "supply_input": "Obtain the indicated input from the owner or target service. Never invent a category.",
        "verify_input": "Confirm the original firmware and its provenance. Do not change the expected digest to pass.",
    }
    report["checklist"] = checklist(report, kind, args.update, choices)
    report["ok"] = not report["blockers"]
    # An offline run cannot confirm rights, the final preview or the active account.
    report["status"] = "review_required" if report["ok"] else "blocked"
    try:
        Path(report["report"]).write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError as exc:
        raise SelectionError(f"Cannot write release report: {exc}") from exc
    return report

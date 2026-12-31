"""Summarize local evidence and owner decisions. No upload or consent state."""

from pathlib import Path

from .ideas_archive import read_source
from .ideas_content import require, strict_json

OPTIONS = {
    "source": ("public-repo", "prepare-repo", "source-archive", "firmware-only"),
    "video": ("prepare", "reuse", "skip"),
    "screenshots": ("keep", "add-device"),
}
QUESTIONS = {
    "source": "Link a public repository, prepare a repository, attach a verified source ZIP, or ship firmware only?",
    "video": "Prepare a demo video, reuse a current gallery clip, or skip video?",
    "screenshots": "Keep the current captures or add physical-device screenshots?",
}


def load_decisions(filename, project, update):
    """Only explicit, project-bound preferences. Never discover approvals in project files."""
    if filename is None:
        return {}
    path = Path(filename).expanduser()
    require(path.is_file() and not path.is_symlink(), "Expected a regular decisions JSON file")
    require(project not in path.resolve().parents, "Keep the decisions file outside the app and its release materials.")
    obj = strict_json(read_source(path, 16384), path="decisions")
    require(isinstance(obj, dict) and set(obj) <= {"project", "public_id", *OPTIONS},
            "Unexpected decisions field. Only project, public_id, source, video and screenshots are allowed.")
    root = obj.get("project")
    require(isinstance(root, str) and root and (path.parent / root).resolve() == project,
            "Decision file must identify this project relative to the decision file or by absolute path.")
    if "public_id" in obj:
        require(update and obj["public_id"] == update, "Decisions belong to a different draft")
    for key, options in OPTIONS.items():
        if key in obj:
            require(obj[key] in options, f"Choose {key} from: " + ", ".join(options))
    return {key: obj[key] for key in OPTIONS if key in obj}


def checklist(report, kind, update, choices):
    """Keep questions separate from technical blockers and transfer-time checks."""
    stages = report["stages"]
    preview = stages.get("upload-preview", {})
    locale = stages.get("localization", {})
    language = locale.get("media_locale")
    source = locale.get("sources", {}).get(language, "unverified")
    count = preview.get("media_summary", {}).get("unique_native_480x480_count")
    artifacts = report["artifacts"]
    items = {}
    for key, options in OPTIONS.items():
        choice = choices.get(key)
        items[key] = (dict(status="reuse", choice=choice) if choice else
                      dict(status="ask", question=QUESTIONS[key], options=list(options)))
    archives = preview.get("source_archives", [])
    items["source"]["verified_archives"] = sum(bool(a.get("ok")) for a in archives) if preview else None
    items["screenshots"].update(unique_count=count, media_locale=language, reported_source=source)
    items["video"]["note"] = "Video is managed in the website gallery. Its presence is unknown offline."
    actions = []
    if choices.get("source") in ("public-repo", "source-archive", "prepare-repo"):
        actions.append("Check source rights, license and distribution scope. Ask only about unresolved terms.")
    if choices.get("source") == "public-repo":
        actions.append("Verify the public source link and matching revision with the owner.")
    if choices.get("source") == "prepare-repo":
        actions.append("Prepare the repository locally. Publishing it requires separate authorization.")
    if choices.get("source") == "source-archive" and not items["source"]["verified_archives"]:
        actions.append("Attach and verify the requested source archive before transfer.")
    if choices.get("source") == "firmware-only" and archives:
        actions.append("Source attachments conflict with firmware-only delivery. Resolve before transfer.")
    if choices.get("video") in ("prepare", "reuse"):
        actions.append("Check the clip against this version, then verify gallery order and playback in the editor.")
    if choices.get("screenshots") == "add-device":
        actions.append("Verify real device captures and their captions. Do not substitute simulator images.")
    items["rights"] = dict(status="review", note="Confirm code and asset rights, credits, privacy and unresolved findings.")
    items["preview"] = dict(status="review" if "html" in artifacts else "waiting",
                            html=artifacts.get("html"), sha256=report.get("sha256"),
                            note="Check the final ZIP preview on desktop and mobile, including cover crop.")
    items["target"] = dict(status="review" if preview.get("preview_id") and not report["blockers"] else "waiting",
                           action="update" if update else "create", public_id=update,
                           server=preview.get("server"), category_id=preview.get("category_id"),
                           note="Check the live account, destination and authorization for this exact draft and ZIP.")
    return dict(release_kind=kind, version=stages.get("validate", {}).get("version"), items=items,
                ask=[key for key, item in items.items() if item["status"] == "ask"],
                actions=actions, upload_authorized=False)


def print_checklist(report):
    summary = report["checklist"]
    print(f"Release check ({summary['release_kind']}): {report['status']}")
    print(f"Project: {report['project']}  Version: {summary['version'] or 'unverified'}")
    for key, item in summary["items"].items():
        detail = item.get("question") or item.get("choice") or item["note"]
        print(f"  [{item['status']}] {key}: {detail}")
        if key == "screenshots":
            count = item["unique_count"] if item["unique_count"] is not None else "unverified"
            print(f"    Reported source: {item['reported_source']}, unique captures: {count}")
        if key == "target":
            print(f"    {item['server'] or 'offline'} / {item['action']} / {item['public_id'] or 'new draft'}")
    for issue in report["blockers"]:
        print(f"  [blocked] {issue['stage']}: {issue['message']}")
    for label, notes in (("action", summary["actions"]), ("review", report["review"]),
                         ("reminder", report["reminders"])):
        for note in notes:
            print(f"  [{label}] {note}")
    if report.get("sha256"):
        print("ZIP SHA-256:", report["sha256"])
    for key, path in report["artifacts"].items():
        print(f"{key}: {path}")
    print("Report:", report["report"])
    print("Offline only. This report grants no permission to upload, submit or publish.")

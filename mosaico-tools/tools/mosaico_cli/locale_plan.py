"""Local language agreement and acceptance evidence. Never serialized into release/1."""
from __future__ import annotations

from functools import lru_cache
import io
import json
from pathlib import Path, PurePosixPath
import re

from .errors import SelectionError
from .ideas_content import digest, require, strict_json

PLAN = "mosaico-locales.json"
EVIDENCE = "locale-evidence.json"
EXPANSION_SCOPES = ("port", "rebuild", "ui-redesign")
EXISTING_SCOPES = (*EXPANSION_SCOPES, "minor", "release-only")

# BCP 47 language, optional script/region and variants. No paths or extensions.
_TAG = re.compile(r"[a-z]{2,8}(?:-[a-z]{4})?(?:-(?:[a-z]{2}|[0-9]{3}))?(?:-(?:[a-z0-9]{5,8}|[0-9][a-z0-9]{3}))*", re.I | re.ASCII)


@lru_cache(maxsize=1)
def listing_strings():
    return json.loads(Path(__file__).with_name("listing-locales.json").read_text(encoding="utf-8"))


def tag(value):
    require(isinstance(value, str) and len(value) <= 63 and _TAG.fullmatch(value),
            "Use a language tag such as es, fr-CA or zh-CN")
    language, *parts = value.split("-")
    return "-".join([language.lower()] + [
        s.title() if len(s) == 4 and s.isalpha() else s.upper() if len(s) == 2 else s.lower()
        for s in parts])


def template_locale(locale):
    return "zh-CN" if locale == "zh-CN" else "en"


def _read(root, name, limit):
    from .ideas_archive import read_source, source_path
    return read_source(source_path(root, name), limit)


def _object(root, name):
    limit = 1024 * 1024
    obj = strict_json(_read(root, name, limit), limit=limit, path=name)
    require(isinstance(obj, dict), f"Expected an object in {name}")
    return obj


def load_plan(root):
    path = root / PLAN
    if not path.exists() and not path.is_symlink():
        return None
    plan = _object(root, PLAN)
    locales = plan.get("app_locales")
    require(isinstance(locales, list) and locales, f"Set app_locales in {PLAN}")
    locales = [tag(v) for v in locales]
    require(len(set(locales)) == len(locales), "Duplicate app_locales")
    result = {"app_locales": locales}
    for field in ("design_locale", "default_locale", "fallback_locale", "publication_locale"):
        require(field in plan, f"Missing {field} in {PLAN}")
        result[field] = tag(plan[field])
    # Earlier plans used publication_locale for both the template request and artwork.
    requested = result["publication_locale"]
    result["media_locale"] = tag(plan.get("media_locale", requested))
    result["publication_locale"] = template_locale(requested)
    for field in ("default_locale", "fallback_locale"):
        require(result[field] in locales, f"{field} must be in app_locales")
    return result


def publication(root, requested=None):
    plan = load_plan(root)
    selected = plan and plan["publication_locale"]
    if requested is not None:
        requested = tag(requested)
        require(not selected or template_locale(requested) == selected,
                f"--language conflicts with {PLAN}. Confirm the change and update publication_locale.")
    return plan, selected or requested or "zh-CN"


def _font_errors(root, fonts):
    try:
        from fontTools.ttLib import TTFont, TTLibError
    except ImportError as exc:
        raise SelectionError("Install requirements-ideas.txt to check UI fonts.") from exc
    require(isinstance(fonts, dict) and fonts, "Supply per-font runtime strings or a text-free declaration")
    errors = []
    for path, text in fonts.items():
        require(isinstance(text, str) and text.strip(), f"Supply actual rendered characters for {path}")
        data = _read(root, path, 32 * 1024 * 1024)
        try:
            with TTFont(io.BytesIO(data)) as font:
                cmap = font.getBestCmap() or {}
        except (TTLibError, ValueError, KeyError, OSError) as exc:
            raise SelectionError(f"Cannot inspect {path}. Supply the final TTF/OTF subset.") from exc
        missing = sorted({ord(c) for c in text if c not in "\r\n\t" and not cmap.get(ord(c))})
        if missing:
            errors.append(f"{path} missing glyphs " + ", ".join(f"U+{cp:04X}" for cp in missing[:24]))
    return errors


def _scene_fonts(root):
    """Include literal labels and explicit charsets even if omitted from the evidence."""
    fonts = {}
    for path in root.glob("components/*/ui/main.json"):
        rel = PurePosixPath(path.relative_to(root).as_posix())
        data = _read(root, str(rel), 2 * 1024 * 1024)
        scene = strict_json(data, limit=2 * 1024 * 1024, path=str(rel))
        if not isinstance(scene, dict) or not isinstance(scene.get("objects"), list):
            continue
        for obj in scene["objects"]:
            if not isinstance(obj, dict):
                continue
            font = obj.get("font", scene.get("font"))
            if not isinstance(font, str) or not font.lower().endswith((".otf", ".ttf")):
                continue
            chars = "".join(v for v in (obj.get("text"), obj.get("font_charset")) if isinstance(v, str))
            if not chars.strip():
                continue
            key = str(rel.parent / font)
            fonts.setdefault(key, set()).update(chars)
    return {key: "".join(sorted(value)) for key, value in fonts.items()}


def _screen(root, path):
    from PIL import Image
    data = _read(root, path, 10 * 1024 * 1024)
    with Image.open(io.BytesIO(data)) as image:
        require(image.size == (480, 480) and getattr(image, "n_frames", 1) == 1,
                f"Expected a static 480x480 capture at {path}")
        return digest(image.convert("RGBA").tobytes())


def acceptance(root, plan):
    """Check supplied evidence, without claiming OCR, device or runtime verification."""
    require((root / EVIDENCE).is_file(), f"Record per-language screens, fonts and layout in {EVIDENCE}. "
            "See docs/localization.md#acceptance-evidence.")
    obj = _object(root, EVIDENCE)
    raw_languages = obj.get("languages")
    require(isinstance(raw_languages, dict), f"Missing languages in {EVIDENCE}")
    languages = {}
    for key, value in raw_languages.items():
        canonical = tag(key)
        require(canonical not in languages, f"Duplicate language {canonical} in {EVIDENCE}")
        languages[canonical] = value
    result = dict(plan=plan, screens={}, sources={}, blockers=[], review=[])
    scene_fonts = _scene_fonts(root)
    if scene_fonts:
        result["blockers"].extend(_font_errors(root, scene_fonts))
    for locale in plan["app_locales"]:
        item = languages.get(locale)
        if not isinstance(item, dict):
            result["blockers"].append(f"{locale}: missing acceptance evidence in {EVIDENCE}")
            continue
        try:
            require(item.get("source") in ("simulator", "device"), "Identify simulator or device evidence")
            result["sources"][locale] = item["source"]
            require(item.get("layout_ok") is True, "Check layout, clipping and missing text")
            if item.get("text_free") is not True:
                for message in _font_errors(root, item.get("fonts")):
                    result["blockers"].append(f"{locale}: {message}")
            paths = item.get("screens")
            require(isinstance(paths, list) and len(paths) >= 2, "Supply home and action screen paths")
            result["screens"][locale] = {path: _screen(root, path) for path in paths if isinstance(path, str)}
            require(len(result["screens"][locale]) == len(paths), "Invalid or duplicate capture paths")
            require(len(set(result["screens"][locale].values())) >= 2, "Capture two distinct UI states")
            if item.get("switch_ok") is not True and len(plan["app_locales"]) > 1:
                result["review"].append(f"{locale}: verify switching both ways and preserving state")
            if item.get("restart_ok") is not True:
                result["review"].append(f"{locale}: restart preference unverified")
        except (SelectionError, ValueError, OSError, ImportError) as exc:
            result["blockers"].append(f"{locale}: {exc}")
    for locale, screens in result["screens"].items():
        if any(other != locale and set(images.values()) == set(screens.values())
               for other, images in result["screens"].items()):
            result["review"].append(f"{locale}: identical captures across languages. Verify actual switching.")
    if set(plan["app_locales"]) - {"zh-CN", "en"}:
        result["review"].append("Verify and disclose system prompts such as battery warnings in English/Chinese.")
    return result


def check_media(root, site, result):
    locale = result["plan"]["media_locale"]
    media = _object(root, EVIDENCE).get("media_locales", {})
    require(isinstance(media, dict), "Expected media_locales keyed by file path")
    if locale not in result["screens"]:
        result["review"].append(f"No UI evidence for media language {locale}. Explain the actual UI language.")
    for path, actual in media.items():
        if tag(actual) not in (locale, "und"):
            result["review"].append(f"{path}: declared {actual}, expected media language {locale}. Check the caption.")
    covers, resources = site.get("covers", []), site.get("resources", [])
    require(isinstance(covers, list) and isinstance(resources, list), "Invalid website image lists")
    for path in covers + resources:
        if not isinstance(path, str):
            continue
        declared = media.get(path)
        if path in covers and not declared:
            result["review"].append(f"{path}: verify cover text and UI against {locale}")
        if declared and tag(declared) == "und":
            continue
        if not path.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp")):
            continue
        from PIL import Image
        data = _read(root, path, 10 * 1024 * 1024)
        with Image.open(io.BytesIO(data)) as im:
            if im.size != (480, 480):
                continue
            image_digest = digest(im.convert("RGBA").tobytes())
        matches = [lang for lang, captures in result["screens"].items() if image_digest in captures.values()]
        if not matches or locale not in matches:
            result["review"].append(f"{path}: screenshot evidence {matches or 'unknown'}, expected {locale}. "
                                    "Recapture or explain the actual UI language.")


def _scope_check(plan, scope, original, plan_only):
    """Compare the current plan with a pre-edit inventory, never modify the project."""
    require(scope in EXISTING_SCOPES, "Select --scope for an existing Idea")
    current = plan["app_locales"] if plan else []
    before = list(dict.fromkeys(tag(value) for value in original))
    expand = scope in EXPANSION_SCOPES
    target = list(before or current)
    if expand:
        target = list(dict.fromkeys([*target, *current, "zh-CN", "en"]))
    result = dict(scope=scope, original_locales=before, target_locales=target,
                  plan_only=plan_only, blockers=[], review=[])
    if not before:
        result["review"].append("No original UI inventory supplied. Verify the source languages before editing.")
    if plan_only:
        return result
    if plan is None:
        if expand:
            result["blockers"].append(f"Record the approved UI languages in {PLAN} before acceptance.")
        else:
            result["review"].append("No locale plan. Preserve the existing UI and verify it manually.")
        return result
    missing = [locale for locale in target if locale not in current]
    if missing:
        result["blockers"].append("Missing required UI languages: " + ", ".join(missing))
    if not expand and before:
        added = [locale for locale in current if locale not in before]
        if added:
            result["blockers"].append("Unexpected UI languages added: " + ", ".join(added))
    return result


def project_locale_check(args, context):
    from .project import resolve_project
    project = resolve_project(context.workspace, args.project, Path.cwd()).resolve()
    plan = load_plan(project)
    scope = getattr(args, "scope", None)
    original = getattr(args, "original_locale", [])
    plan_only = getattr(args, "plan_only", False)
    if scope:
        report = _scope_check(plan, scope, original, plan_only)
        if plan and not plan_only and not report["blockers"]:
            evidence = acceptance(project, plan)
            evidence["review"] = report["review"] + evidence["review"]
            report.update(evidence)
    else:
        require(not original and not plan_only, "Use --scope with --original-locale or --plan-only")
        require(plan is not None, f"Confirm the design and create {PLAN} first.")
        report = acceptance(project, plan)
    return {"command": "project locale-check", "ok": not report["blockers"], **report}

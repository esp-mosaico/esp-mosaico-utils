"""Software listing policy, separate from ZIP format and transport validation."""
from __future__ import annotations

import io
import json
from pathlib import Path
import re

from .errors import SelectionError
from .locale_plan import listing_strings, publication, template_locale
from .ideas_content import digest, require

ASSETS = Path(__file__).resolve().parents[2] / "skills/mosaico-ideas-upload/assets"


def template(locale):
    return (ASSETS / f"listing.{locale}.md").read_text(encoding="utf-8")


def project_listing_init(args, context):
    from .project import resolve_project
    root = resolve_project(context.workspace, args.project, Path.cwd()).resolve()
    folder = root / "website"
    require(not folder.is_symlink(), "Refusing linked website directory")
    config = root / "mosaico-ideas.json"
    target = folder / "README.md"
    plan, requested = publication(root, args.language)
    base = template_locale(requested)
    files = {target: template(base)}
    if not config.exists():
        data = json.loads((ASSETS / config.name).read_bytes())
        data["device"]["default_locale"] = base
        for view in data["device"]["presentations"].values():
            view["icon"] = "device/icon.png"
        data["firmware"] = f"build/{root.name}-system-update.irisfw"
        data["website"].update(changelog="website/CHANGELOG.md", covers=["website/covers/hero.png"],
                               resources=["website/resources/home.png", "website/resources/action.png"])
        files[config] = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    else:
        require(not config.is_symlink(), "Refusing linked author configuration")
        from .ideas_content import strict_json
        from .ideas_archive import read_source
        data = strict_json(read_source(config, 65536))
        require(isinstance(data, dict) and isinstance(data.get("website"), dict)
                and data["website"].get("readme") == "website/README.md",
                "Existing author configuration uses another readme; preserve it and migrate manually")
    notes = folder / "CHANGELOG.md"
    require(not notes.exists() or notes.is_file(), "Invalid changelog destination")
    if not notes.exists():
        files[notes] = listing_strings()["zh_rules"]["changelog"] if base == "zh-CN" else "{{What's new}}\n"
    paths = [folder, folder / "covers", folder / "resources"]
    for path in [*files, *paths, notes]:
        require(not path.is_symlink(), "Refusing linked listing destination", str(path))
    require(not target.exists(), "Listing already exists. Preserve it and update missing sections in place.")
    try:
        for path in paths:
            path.mkdir(exist_ok=True)
        for path, content in files.items():
            with path.open("x", encoding="utf-8") as output:
                output.write(content)
    except OSError as exc:
        raise SelectionError(f"Cannot initialize listing: {exc}") from exc
    return dict(command="project listing-init", files=[str(f) for f in files], language=requested,
                template_locale=base, publication_locale=base,
                media_locale=plan["media_locale"] if plan else requested)


def markdown():
    from markdown_it import MarkdownIt
    return MarkdownIt("commonmark", {"html": False}).enable("table")


def _tokens(text):
    return markdown().parse(re.sub(r"<!--.*?-->", "", text, flags=re.S))


def _inline(token, *, prose=False):
    parts = []
    for child in token.children or ():
        if child.type == "text" or (child.type == "code_inline" and not prose):
            parts.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            parts.append("\n")
        elif child.type == "image":
            parts.append(child.content)
    return "".join(parts).strip()


def _unfinished(tokens):
    for i, token in enumerate(tokens):
        if token.type != "inline":
            continue
        text = _inline(token, prose=True)
        if re.search(r"{{[^{}]*}}", text) or listing_strings()["zh_rules"]["placeholder"] in text:
            return True
        # A product name such as Todo List is not a field awaiting completion.
        if tokens[i-1].type != "heading_open" and re.search(
                r"^(?:TODO|TBD|FIXME)(?:[ \t]*[:：]|[ \t]*$)", text, re.M):
            return True
    return False


def _return_steps(paragraphs):
    for paragraph in paragraphs:
        ret = re.escape(listing_strings()["zh_rules"]["return_label"])
        match = re.search(rf"(?:{ret}|return to)\s*vibe mode", paragraph, re.I)
        if not match:
            continue
        before, after = paragraph[:match.start()], paragraph[match.end():]
        # Instructions can precede the destination or follow a labelled colon.
        instructions = after if after.lstrip().startswith((":", "：")) else before + after
        if re.search(r"[^\W_]", instructions):
            return True
    return False


def sections(text):
    """Only real top-level headings and tables count. Ignore examples in fences."""
    return _sections(_tokens(text))


def _sections(tokens):
    result = {}
    section = None
    for i, token in enumerate(tokens):
        if token.type == "heading_open" and token.level == 0 and token.tag in ("h1", "h2"):
            heading = _inline(tokens[i+1])
            name = heading.casefold() if token.tag == "h2" else "#"
            section = result.setdefault(name, dict(text=[], tables=[], titles=[]))
            section["titles"].append(heading)
        elif section is not None and token.type == "table_open" and token.level == 0:
            section["tables"].append([])
        elif section is not None and token.type == "tr_open" and token.level == 2:
            section["tables"][-1].append([])
        elif section is not None and token.type == "inline" and tokens[i-1].type != "heading_open":
            if tokens[i-1].type in ("th_open", "td_open"):
                if token.level == 4 and section["tables"]:
                    section["tables"][-1][-1].append(_inline(token).casefold())
            else:
                section["text"].append(_inline(token))
    return result


def bare_version(value):
    """Ignore a single display prefix only on numeric version labels."""
    return re.sub(r"^[vV](?=[0-9])", "", value)


def audit_text(text, changes, version=None):
    tokens = _tokens(text)
    actual = _sections(tokens)
    schemas = [sections(template(lang)) for lang in ("zh-CN", "en")]
    schema = max(schemas, key=lambda s: len(s.keys() & actual.keys()))
    errors = []
    if _unfinished(tokens) or _unfinished(_tokens(changes)):
        errors.append("Replace listing or changelog placeholders")
    if not re.sub(r"<!--.*?-->", "", changes, flags=re.S).strip():
        errors.append("Missing release changelog")
    if len(actual) > 1 and not (schema.keys() & (actual.keys() - {"#"})):
        errors.append("Unrecognized listing headings. Use the Chinese or English standard sections and tables. "
                      "For other languages use the English standard template.")
    for name, rule in schema.items():
        title = rule["titles"][0] if name != "#" else "title and introduction"
        part = actual.get(name)
        if not part or len(part["titles"]) != 1 or not part["titles"][0]:
            errors.append(f"Missing or duplicate section: {title}")
            continue
        if name in (listing_strings()["zh_rules"]["controls"], "getting started and controls"):
            if not _return_steps(part["text"]):
                errors.append("Describe how to return to Vibe Mode")
        if not rule["tables"]:
            if not any(part["text"]):
                errors.append(f"Empty section: {title}")
            continue
        header, *required_rows = rule["tables"][0]
        table = next((rows for rows in part["tables"] if rows and rows[0] == header), None)
        if not table:
            errors.append(f"Missing standard table: {title}")
            continue
        for row in required_rows:
            cells = next((r for r in table[1:] if r and r[0] == row[0]), None)
            if not cells or len(cells) != len(header) or not all(cells):
                errors.append(f"Missing or incomplete table row: {row[0]}")
            elif version and row[0] in (listing_strings()["zh_rules"]["version"], "application version"):
                expected = bare_version(version)
                if bare_version(cells[1].strip(" *`")) != expected.casefold():
                    errors.append(f"Application version cell must contain only {expected} or v{expected}")
    return errors


def listing_audit(release):
    from PIL import Image
    site = release.manifest["website"]
    project = release.manifest["project"]
    if project.get("content_type", "software") != "software":
        return {"applicable": False, "blockers": []}
    def document(field):
        return release.files[site[field]["path"]].decode("utf-8") if field in site else ""
    errors = audit_text(document("readme"), document("changelog"), release.firmware["release"])
    if not all(d["icon"] for d in release.displays.values()):
        errors.append("Provide a launcher icon for both languages")
    if not project.get("title", "").strip() or len(project["title"]) > 30:
        errors.append("Supply a title of at most 30 characters")
    if "{{" in json.dumps(project) or any("{{" in d[k]["text"] for d in release.displays.values()
                                          for k in ("name", "description")):
        errors.append("Replace project and presentation placeholders")
    unique = set()
    hero = False
    for group in ("covers", "resources"):
        for i, ref in enumerate(site.get(group, [])):
            try:
                with Image.open(io.BytesIO(release.files[ref["path"]])) as image:
                    if group == "covers" and i == 0:
                        hero = image.width * 9 == image.height * 16
                    if image.size == (480, 480):
                        unique.add(digest(image.convert("RGBA").tobytes()))
            except OSError:
                continue  # Non-image website resources are allowed.
    if not hero:
        errors.append("Use a 16:9 first cover")
    if len(unique) < 2:
        errors.append("Include two distinct 480x480 app screenshots in covers or resources")
    return dict(applicable=True, blockers=errors, unique_screenshots=len(unique), hero_16_9=hero)

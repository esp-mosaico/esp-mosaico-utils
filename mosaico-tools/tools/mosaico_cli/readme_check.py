"""Check the local project README pair, independently of the Ideas website ZIP."""

from pathlib import Path
from urllib.parse import unquote, urlsplit

from .errors import SelectionError
from .ideas_listing import _tokens
from .locale_plan import _read, _screen, load_plan
from .project import resolve_project


def _links(text):
    for token in _tokens(text):
        if token.type != "inline":
            continue
        for child in token.children:
            if child.type not in ("link_open", "image"):
                continue
            url = urlsplit(child.attrGet("src" if child.type == "image" else "href") or "")
            if not url.scheme and not url.netloc:
                yield child, unquote(url.path).removeprefix("./")


def check_readmes(root):
    plan = load_plan(root)
    blockers, review, screens = [], [], {}
    for doc, language, other in (("README.md", "en", "README_CN.md"),
                                 ("README_CN.md", "zh-CN", "README.md")):
        captures = screens[language] = {}
        expected = language
        if plan and language not in plan["app_locales"]:
            expected = plan["default_locale"]
            review.append(f"{doc}: verify the caption explains that the UI is in {expected}.")
        try:
            text = _read(root, doc, 1024 * 1024).decode("utf-8")
            links = list(_links(text))
        except (SelectionError, ValueError, OSError) as exc:
            blockers.append(f"{doc}: {exc}")
            continue
        if not any(node.type == "link_open" and path == other for node, path in links):
            blockers.append(f"{doc}: link to {other}")
        for node, path in links:
            if node.type != "image" or not path.startswith("preview/"):
                continue
            parts = path.split("/")
            if len(parts) != 3 or parts[1] != expected or not Path(path).suffix:
                blockers.append(f"{doc}: expected preview/{expected}/<state>.png, found {path}")
                continue
            if not node.content.strip():
                blockers.append(f"{doc}: describe the screen in the image alt text for {path}")
            state = Path(path).stem
            if state in captures:
                blockers.append(f"{doc}: repeated state {state}")
                continue
            try:
                captures[state] = _screen(root, path)
            except (SelectionError, ValueError, OSError) as exc:
                blockers.append(f"{doc}: {path}: {exc}")
        if "home" not in captures or len(set(captures.values())) < 2:
            blockers.append(f"{doc}: show home.png and a distinct 480x480 action state in preview/{expected}/")
    en, zh = screens["en"], screens["zh-CN"]
    if en.keys() != zh.keys():
        blockers.append("Match the screenshot state names in both project READMEs.")
    if set(en.values()) & set(zh.values()):
        review.append("Shared pixels across languages. Verify language-neutral art or a documented fallback.")
    return dict(command="project readme-check", ok=not blockers, blockers=blockers, review=review, screens=screens)


def project_readme_check(args, context):
    root = resolve_project(context.workspace, args.project, Path.cwd()).resolve()
    return check_readmes(root)

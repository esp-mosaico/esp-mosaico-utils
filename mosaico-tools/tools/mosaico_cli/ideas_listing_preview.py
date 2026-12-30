"""Self-contained, offline display of one validated Ideas archive."""
from __future__ import annotations

import base64
from html import escape
import io
from pathlib import Path
import posixpath
import re
from urllib.parse import urlsplit

from .errors import SelectionError
from .ideas_content import require
from .ideas_listing import bare_version, listing_audit, markdown
from .ideas_release import validate_release


def render(release, audit):
    from PIL import Image

    site = release.manifest["website"]
    project = release.manifest["project"]
    firmware = release.firmware
    images = {}
    budget = 140 * 1024 * 1024

    def image(path, alt):
        nonlocal budget
        if path not in images:
            data = release.files[path]
            try:
                with Image.open(io.BytesIO(data)) as decoded:
                    mime = Image.MIME.get(decoded.format)
                    if mime not in ("image/png", "image/jpeg", "image/gif", "image/webp"):
                        return escape(alt)
            except OSError:
                return escape(alt)
            images[path] = f"data:{mime};base64," + base64.b64encode(data).decode("ascii")
        budget -= len(images[path])
        require(budget >= 0, "Too many embedded image references for offline preview")
        return f'<img src="{images[path]}" alt="{escape(alt)}">'

    allowed = {r["path"] for group in ("covers", "resources", "attachments") for r in site.get(group, [])}

    def article(field):
        if field not in site:
            return ""
        name = site[field]["path"]
        text = re.sub(r"<!--.*?-->", "", release.files[name].decode("utf-8"), flags=re.S)
        md = markdown()

        def inline_image(tokens, index, options, env):
            token = tokens[index]
            src = token.attrGet("src") or ""
            path = posixpath.normpath(posixpath.join(posixpath.dirname(name), urlsplit(src).path))
            return image(path, token.content) if path in allowed else escape(token.content)

        def link(tokens, index, options, env):
            href = tokens[index].attrGet("href") or ""
            if href.startswith(("https://", "http://")):
                return f'<a href="{escape(href)}" rel="noreferrer noopener" target="_blank">'
            return "<a>"

        md.renderer.rules.update(image=inline_image, link_open=link)
        body = md.render(text)
        # The page header and release sidebar already supply these titles.
        duplicate = title if field == "readme" else "更新日志"
        body = body.removeprefix(f"<h1>{duplicate}</h1>\n")
        return body.replace("<table>", '<div class="scroll"><table>').replace("</table>", "</table></div>")

    title = escape(project["title"])
    version = escape(bare_version(firmware["release"]))
    covers = "".join(image(ref["path"], title) for ref in site.get("covers", []))
    cards = []
    icon = ""
    for locale, display in release.displays.items():
        picture = image(f'device/{locale}/' + display["icon"], locale) if display["icon"] else ""
        if locale == release.manifest["device"]["default_locale"]:
            icon = picture
        cards.append(f'<div class="device">{picture}<div><small>{escape(locale)}</small>'
                     f'<strong>{escape(display["name"]["text"])}</strong>'
                     f'<span>{escape(display["description"]["text"])}</span></div></div>')
    notices = list(audit["blockers"])
    if not project.get("category_id"):
        notices.append("尚未选择发布分类")
    note = " · ".join(escape(x) for x in notices) or "结构检查通过，仍需核实内容与授权"
    tags = "".join(f"<span>{escape(tag)}</span>" for tag in project.get("tags", []))
    extras = "".join(f'<li>{escape(item["path"])} · {item["size"]:,} B</li>'
                     for item in site.get("attachments", []))
    for item in project.get("external_links", []):
        extras += f'<li>{escape(item["url"])}</li>'
    extra_section = f"<h3>附件与链接</h3><ul>{extras}</ul>" if extras else ""
    css = Path(__file__).with_name("listing.css").read_text(encoding="utf-8")
    return f"""<!doctype html>
<html lang="zh-CN"><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; img-src data:; base-uri 'none'; form-action 'none'">
<meta name="referrer" content="no-referrer"><title>{title} · 本地预览</title>
<style>{css}</style>
<header><div><b><i></i> Mosaico <em>Ideas</em></b><span>本地预览　/　未上传</span></div></header>
<main><section class="identity">{icon}<div><h1>{title}</h1><p>{escape(project.get("summary") or "")}</p>
<div class="tags">{tags}</div></div></section>
<div class="layout"><div class="content"><div class="gallery">{covers}</div>
<article>{article("readme")}</article></div>
<aside><section><small>RELEASE</small><h3>版本信息</h3>
<dl><dt>应用版本</dt><dd>v{version}</dd><dt>最低 Recovery</dt><dd>{escape(firmware.get("minimum_recovery_version") or "未设置")}</dd>
<dt>固件大小</dt><dd>{release.manifest["firmware"]["size"]/1048576:.2f} MiB</dd>
<dt>分类 ID</dt><dd>{project.get("category_id") or "未选择"}</dd></dl>
<h3>设备展示</h3>{''.join(cards)}</section>
<section><small>CHANGELOG</small><h3>更新日志</h3>{article("changelog")}{extra_section}</section>
<section class="audit"><small>仅供本地核对</small><p>{note}</p><small>ZIP SHA-256</small><code>{release.archive_sha256}</code></section>
</aside></div><footer>由最终 ZIP 离线渲染 · 不含线上账号、审核状态或网页单独上传的视频</footer></main></html>"""


def project_listing_preview(args, context):
    release = validate_release(Path(args.package).expanduser())
    audit = listing_audit(release)
    html = render(release, audit)
    output = Path(args.output).expanduser()
    require(output.suffix.lower() == ".html", "Choose a new .html output")
    try:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8") as stream:
            stream.write(html)
    except OSError as exc:
        raise SelectionError(f"Choose a new preview destination: {exc}") from exc
    return dict(command="project listing-preview", output=str(output), sha256=release.archive_sha256,
                listing=audit, category_id=release.manifest["project"].get("category_id"))

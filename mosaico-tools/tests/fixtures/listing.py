"""A structurally complete listing with synthetic test images."""
import io
import re

from PIL import Image

from ideas_release import archive, encoded, ref, upload
from mosaico_cli.ideas_listing import template


def complete(locale="zh-CN"):
    text = template(locale).replace("v{{应用版本}}", "v1.0.0").replace("{{firmware version}}", "1.0.0")
    return re.sub(r"{{.*?}}", "Example", text)


def valid_listing(duplicate=False):
    manifest, files, _ = upload()
    manifest["project"].update(title="Example", category_id=12, summary="Offline demo")
    site = manifest["website"]

    def put(path, data):
        files[path] = data
        return ref(path, data)

    def photo(name, size, color):
        stream = io.BytesIO()
        Image.new("RGB", size, color).save(stream, "PNG")
        return put("website/" + name, stream.getvalue())

    site["covers"] = [photo("cover.png", (1280, 720), "blue")]
    site["resources"] = [photo("home.png", (480, 480), "red"),
                         photo("setup.png", (480, 480), "red" if duplicate else "green")]
    text = complete().replace("resources/home.png", "home.png").replace("resources/action.png", "setup.png")
    text += "\n<script>alert(1)</script>"
    site["readme"] = put("website/readme.md", text.encode())
    site["changelog"] = put("website/changes.md", b"First release")
    files["manifest.json"] = encoded(manifest)
    return archive(files)

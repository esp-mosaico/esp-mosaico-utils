"""Render the offline demo with the same local resources as the IDF page."""
from pathlib import Path
from tempfile import NamedTemporaryFile

root = Path(__file__).resolve().parent
assets = root.parents[1] / "components/esp_mosaico_settings_web"
page = (root / "phone.html").read_text(encoding="utf-8")
for ext in ("css", "js"):
    page = page.replace(f"@MOSAICO_SETTINGS_{ext.upper()}@",
                        (assets / f"settings.{ext}").read_text(encoding="utf-8"))
with NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as output:
    output.write(page)
    print(Path(output.name).as_uri())

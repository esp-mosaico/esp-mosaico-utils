"""The source documentation check never rewrites a listing or an application."""
import json
from pathlib import Path
import sys

from PIL import Image
import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from mosaico_cli.readme_check import check_readmes


def pair(root, only=None):
    for n, (name, other, lang) in enumerate([("README.md", "README_CN.md", "en"),
                                            ("README_CN.md", "README.md", "zh-CN")]):
        directory = root / "preview" / (only or lang)
        directory.mkdir(exist_ok=True, parents=True)
        text = f"# Demo\n[Other](./{other})\n\n"
        for i, state in enumerate(("home", "full")):
            path = directory / f"{state}.png"
            Image.new("RGB", (480, 480), (n, i, 32)).save(path)
            text += f"![{state}](./{path.relative_to(root).as_posix()})\n\n"
        (root / name).write_text(text)


def test_separate_readmes_and_no_website_requirement(tmp_path):
    pair(tmp_path)
    result = check_readmes(tmp_path)
    assert result["ok"] and not result["review"]
    assert not (tmp_path / "website").exists()
    assert set(result["screens"]["en"]) == {"home", "full"}


@pytest.mark.parametrize("old,new", [
    ("preview/en/", "preview/zh-CN/"),
    ("README_CN.md", "website/README.md"),
    ("preview/en/full.png", "preview/en/home.png"),
    ("preview/en/full.png", "preview/en/missing.png"),
    ("preview/en/full.png", "https://example.org/preview/en/full.png"),
    ("![full]", "![]"),
])
def test_reject_invalid_references(tmp_path, old, new):
    pair(tmp_path)
    p = tmp_path / "README.md"
    p.write_text(p.read_text().replace(old, new) + "\n```\n![full](preview/en/full.png)\n```\n")
    assert not check_readmes(tmp_path)["ok"]


def test_wrong_dimensions_duplicate_pixels_and_mismatched_states(tmp_path):
    pair(tmp_path)
    d = tmp_path / "preview/en"
    Image.new("RGB", (120, 120)).save(d / "full.png")
    assert not check_readmes(tmp_path)["ok"]
    (d / "full.png").write_bytes((d / "home.png").read_bytes())
    assert not check_readmes(tmp_path)["ok"]
    pair(tmp_path)
    (d / "full.png").rename(d / "empty.png")
    p = tmp_path / "README.md"
    p.write_text(p.read_text().replace("full.png", "empty.png"))
    assert not check_readmes(tmp_path)["ok"]


def test_documented_monolingual_fallback(tmp_path):
    pair(tmp_path, only="es")
    config = dict(app_locales=["es"], design_locale="es", default_locale="es",
                  fallback_locale="es", publication_locale="en")
    (tmp_path / "mosaico-locales.json").write_text(json.dumps(config))
    result = check_readmes(tmp_path)
    assert result["ok"] and any("UI is in es" in m for m in result["review"])
    assert any("Shared pixels" in m for m in result["review"])

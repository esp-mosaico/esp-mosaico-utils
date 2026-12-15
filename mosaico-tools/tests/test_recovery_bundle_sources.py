"""A candidate must report changes in all of its owned boot/runtime sources."""
from __future__ import annotations

import importlib.util
from pathlib import Path
import subprocess

import pytest


@pytest.mark.parametrize("changed", [
    "components/app_ideas/src/factory_ideas.c",
    "../mosaico-tools/components/esp_mosaico_boot/mosaico_boot.c",
    "../mosaico-tools/include/mosaico_recovery_contract.h",
    "../mosaico-tools/product_contract.json",
    "../mosaico-tools/cmake/mosaico_idf_project.cmake",
    "../ESP-Iris/components/esp_iris/src/esp_iris.c",
    "../shared/ideas/presentation.py",
    "../shared/ideas/font.py",
])
def test_candidate_source_state_includes_shared_components(tmp_path, monkeypatch, changed):
    tool = Path(__file__).resolve().parents[1] / "tools/prepare_recovery.py"
    monkeypatch.syspath_prepend(str(tool.parent))
    spec = importlib.util.spec_from_file_location("candidate_sources", tool)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    source = tmp_path / "vibe-mode"
    source.mkdir(parents=True)
    component = (source / changed).resolve()
    component.parent.mkdir(parents=True, exist_ok=True)
    component.write_text("original\n")
    unrelated = tmp_path / "unrelated.txt"
    unrelated.write_text("original\n")

    def git(*args):
        return subprocess.run(["git", "-C", str(tmp_path), *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q")
    git("add", ".")
    git("-c", "user.name=Test", "-c", "user.email=test@example.invalid",
        "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")
    commit = git("rev-parse", "HEAD")
    assert module.source_state(source) == (commit, False)
    unrelated.write_text("unrelated local edit\n")
    assert module.source_state(source) == (commit, False)
    component.write_text("new boot/runtime implementation\n")
    assert module.source_state(source) == (commit, True)


@pytest.mark.parametrize("dirty_repo,changed", [
    ("vibe", "components/app_ideas/src/factory_ideas.c"),
    ("utils", "mosaico-tools/components/esp_mosaico_boot/mosaico_boot.c"),
    ("utils", "mosaico-tools/include/mosaico_recovery_contract.h"),
    ("utils", "ESP-Iris/components/esp_iris/src/esp_iris.c"),
    ("utils", "shared/ideas/presentation.py"),
])
def test_split_repo_source_state_checks_both_vibe_and_utils(tmp_path, monkeypatch, dirty_repo, changed):
    tool = Path(__file__).resolve().parents[1] / "tools/prepare_recovery.py"
    monkeypatch.syspath_prepend(str(tool.parent))
    spec = importlib.util.spec_from_file_location("split_candidate_sources", tool)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    vibe_repo = tmp_path / "vibe-repo"
    vibe_dir = vibe_repo / "vibe-mode"
    vibe_dir.mkdir(parents=True)
    (vibe_dir / "components/app_ideas/src").mkdir(parents=True)
    (vibe_dir / "components/app_ideas/src/factory_ideas.c").write_text("orig\n")
    (vibe_repo / "unrelated.txt").write_text("orig\n")

    utils_repo = tmp_path / "utils-repo"
    for rel in (
        "mosaico-tools/components/esp_mosaico_boot/mosaico_boot.c",
        "mosaico-tools/include/mosaico_recovery_contract.h",
        "ESP-Iris/components/esp_iris/src/esp_iris.c",
        "shared/ideas/presentation.py",
    ):
        target = utils_repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("orig\n")
    (utils_repo / "README.md").write_text("orig\n")

    def git(repo, *args):
        return subprocess.run(["git", "-C", str(repo), *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    for repo in (vibe_repo, utils_repo):
        git(repo, "init", "-q")
        git(repo, "add", ".")
        git(repo, "-c", "user.name=Test", "-c", "user.email=test@example.invalid",
            "-c", "commit.gpgsign=false", "commit", "-qm", "fixture")

    vibe_commit = git(vibe_repo, "rev-parse", "HEAD")
    assert module.source_state(vibe_dir, utils_root=utils_repo) == (vibe_commit, False)

    (vibe_repo / "unrelated.txt").write_text("edited\n")
    (utils_repo / "README.md").write_text("edited\n")
    assert module.source_state(vibe_dir, utils_root=utils_repo) == (vibe_commit, False)

    if dirty_repo == "vibe":
        (vibe_dir / changed).write_text("modified\n")
    else:
        (utils_repo / changed).write_text("modified\n")
    assert module.source_state(vibe_dir, utils_root=utils_repo) == (vibe_commit, True)

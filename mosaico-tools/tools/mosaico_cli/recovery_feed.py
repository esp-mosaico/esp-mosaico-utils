"""Resolve, download, verify, and cache reviewed Vibe Mode Recovery bundles."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time
from typing import Any, Iterator
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from .errors import EnvironmentError, SelectionError
from .product_contract import COMPATIBILITY, MINIMUM_RECOVERY_VERSION

DEFAULT_RECOVERY_API_URLS = (
    "https://vibe-mode.mosaico.esp-claw.com/api/v1/recovery/stable/manifest.v1",
    "https://dl.espressif.com/AE/mosaico/recovery/stable/manifest.v1.json",
)
RECOVERY_FEED_SCHEMA_VERSION = 1
RECOVERY_FEED_PRODUCT = "esp-mosaico-vibe-mode"
RECOVERY_FILE_KEYS = ("manifest", "bootloader", "partition_table", "ota_data", "recovery")

_VERSION_PATTERN = re.compile(
    r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:\.(0|[1-9][0-9]*))?(?:(-[0-9A-Za-z.-]+)|(\+[0-9A-Za-z.-]+))?$"
)
_SHA256_PATTERN = re.compile(r"^[0-9a-f]{64}$", re.IGNORECASE)
_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
_LOCK_TIMEOUT_SECONDS = 120.0


def parse_recovery_version(text: str) -> tuple[tuple[int, int, int], bool]:
    """Parse X.Y or X.Y.Z with optional -prerelease or +build metadata."""
    if not isinstance(text, str):
        raise ValueError("Recovery version must be a string")
    value = text.strip()
    if not value or len(value) > 64:
        raise ValueError(f"Invalid recovery version: {text!r}")
    match = _VERSION_PATTERN.fullmatch(value)
    if match is None:
        raise ValueError(f"Invalid recovery version: {text!r}")
    major = int(match.group(1))
    minor = int(match.group(2))
    patch = int(match.group(3) or 0)
    if major > 0xFFFFFFFF or minor > 0xFFFFFFFF or patch > 0xFFFFFFFF:
        raise ValueError(f"Recovery version component exceeds uint32: {text!r}")
    is_prerelease = match.group(4) is not None
    return (major, minor, patch), is_prerelease


def version_satisfies(actual: str | None, minimum: str) -> bool:
    """Return True when actual numeric version is at least minimum."""
    if not actual:
        return False
    try:
        actual_parts, _ = parse_recovery_version(actual)
        minimum_parts, _ = parse_recovery_version(minimum)
    except ValueError:
        return False
    return actual_parts >= minimum_parts


def version_sort_key(text: str) -> tuple[int, int, int, int]:
    """Order final releases above matching-number prereleases."""
    parts, is_prerelease = parse_recovery_version(text)
    return (parts[0], parts[1], parts[2], 0 if is_prerelease else 1)


def _validate_url(url: str) -> str:
    candidate = str(url).strip()
    parsed = urlsplit(candidate)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    if scheme == "https" and host:
        return candidate
    if scheme == "http" and host in _LOOPBACK_HOSTS:
        return candidate
    raise EnvironmentError(
        f"Recovery feed URL must use https:// (or loopback http:// for tests): {url!r}"
    )


def resolve_api_urls(
    workspace: Any = None, cli_urls: Sequence[str] | None = None
) -> tuple[str, ...]:
    """Resolve ordered Recovery manifest API URLs by precedence."""
    if cli_urls:
        candidates = [str(item).strip() for item in cli_urls if str(item).strip()]
    elif os.environ.get("MOSAICO_RECOVERY_API_URLS"):
        raw = os.environ["MOSAICO_RECOVERY_API_URLS"]
        candidates = [part.strip() for part in re.split(r"[,;]", raw) if part.strip()]
    elif workspace is not None and getattr(workspace, "recovery_api_urls", ()):
        candidates = [
            str(item).strip() for item in workspace.recovery_api_urls if str(item).strip()
        ]
    else:
        candidates = list(DEFAULT_RECOVERY_API_URLS)
    if not candidates:
        raise EnvironmentError("No Recovery API URLs were configured.")
    return tuple(_validate_url(item) for item in candidates)


def cache_root(expected_target: str) -> Path:
    """Return the host-wide cache directory for downloaded Recovery bundles."""
    tools_root = Path(os.environ.get("IDF_TOOLS_PATH") or Path.home() / ".espressif")
    return tools_root / "esp-mosaico" / "vibe-mode-firmware" / expected_target


@contextmanager
def _bundle_lock(lock_path: Path) -> Iterator[None]:
    """Acquire an OS-managed file lock that releases automatically on exit."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a+b") as handle:
        if os.name == "nt":
            import msvcrt

            deadline = time.monotonic() + _LOCK_TIMEOUT_SECONDS
            while True:
                try:
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise EnvironmentError(
                            f"Timed out waiting for Vibe Mode bundle cache lock: {lock_path}"
                        )
                    time.sleep(0.1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl

            deadline = time.monotonic() + _LOCK_TIMEOUT_SECONDS
            while True:
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() >= deadline:
                        raise EnvironmentError(
                            f"Timed out waiting for Vibe Mode bundle cache lock: {lock_path}"
                        )
                    time.sleep(0.1)
            try:
                yield
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _fetch_bytes(url: str, *, timeout: float) -> bytes:
    validated = _validate_url(url)
    request = Request(
        validated,
        headers={
            "User-Agent": "esp-mosaico-tools/0.2",
            "Accept": "application/json, application/octet-stream, */*",
        },
    )
    try:
        with urlopen(request, timeout=timeout) as response:
            status_code = getattr(response, "status", 200)
            if status_code != 200:
                raise EnvironmentError(f"{validated}: HTTP {status_code}")
            return response.read()
    except (HTTPError, URLError, OSError, TimeoutError) as error:
        raise EnvironmentError(f"{validated}: {error}") from error


def _fetch_feed(urls: Sequence[str], *, timeout: float) -> tuple[dict[str, Any], str]:
    errors: list[str] = []
    for url in urls:
        try:
            raw = _fetch_bytes(url, timeout=timeout)
            payload = json.loads(raw.decode("utf-8"))
        except (EnvironmentError, UnicodeDecodeError, json.JSONDecodeError) as error:
            errors.append(str(error))
            continue
        if not isinstance(payload, dict):
            errors.append(f"{url}: feed must be a JSON object")
            continue
        if payload.get("schema_version") != RECOVERY_FEED_SCHEMA_VERSION:
            errors.append(
                f"{url}: unsupported feed schema_version {payload.get('schema_version')!r}"
            )
            continue
        if payload.get("product") != RECOVERY_FEED_PRODUCT:
            errors.append(f"{url}: unexpected product {payload.get('product')!r}")
            continue
        if not isinstance(payload.get("releases"), list):
            errors.append(f"{url}: feed is missing 'releases' array")
            continue
        return payload, url
    raise EnvironmentError(
        "Unable to fetch Vibe Mode recovery manifest from configured API sources. "
        "Retry with --offline to use a cached bundle or pass --recovery-bundle-dir PATH.",
        details={"urls": list(urls), "errors": errors},
    )


def _select_release(
    feed: dict[str, Any],
    expected_target: str,
    requested_version: str | None,
) -> dict[str, Any]:
    compatible: list[dict[str, Any]] = []
    for entry in feed.get("releases", []):
        if not isinstance(entry, dict):
            continue
        if entry.get("target") != expected_target:
            continue
        if entry.get("compatibility") != COMPATIBILITY:
            continue
        version = entry.get("version")
        if not isinstance(version, str) or not version_satisfies(
            version, MINIMUM_RECOVERY_VERSION
        ):
            continue
        compatible.append(entry)

    if requested_version is not None:
        for entry in compatible:
            if entry.get("version") == requested_version:
                return entry
        raise SelectionError(
            f"Vibe Mode version {requested_version!r} compatible with target {expected_target!r} "
            "was not found in the Recovery API feed.",
            details={
                "requested_version": requested_version,
                "target": expected_target,
                "available_versions": [entry.get("version") for entry in compatible],
            },
        )

    if not compatible:
        raise EnvironmentError(
            f"No Vibe Mode release in the Recovery API feed is compatible with {expected_target!r} "
            "and the current product contract.",
            details={"target": expected_target, "compatibility": COMPATIBILITY},
        )

    latest = feed.get("latest_version")
    if isinstance(latest, str):
        for entry in compatible:
            if entry.get("version") == latest:
                return entry

    return max(compatible, key=lambda entry: version_sort_key(str(entry["version"])))


def _safe_bundle_filename(filename: Any, key: str) -> str:
    if not isinstance(filename, str) or not filename or "/" in filename or "\\" in filename:
        raise EnvironmentError(f"Invalid filename for recovery entry '{key}': {filename!r}")
    if filename in {".", ".."}:
        raise EnvironmentError(f"Invalid filename for recovery entry '{key}': {filename!r}")
    return filename


def _download_release_to_dir(
    release: dict[str, Any],
    destination: Path,
    expected_target: str,
    *,
    timeout: float,
    status: Callable[[str], None] | None = None,
) -> dict[str, Any]:
    from .recovery import load_bundle

    version = str(release["version"])
    files = release.get("files")
    if not isinstance(files, dict):
        raise EnvironmentError(f"Release {version} in Recovery feed is missing 'files'.")

    destination.parent.mkdir(parents=True, exist_ok=True)
    temp_dir = Path(
        tempfile.mkdtemp(prefix=f".{version}-", dir=str(destination.parent))
    )
    try:
        for key in RECOVERY_FILE_KEYS:
            item = files.get(key)
            if not isinstance(item, dict):
                raise EnvironmentError(f"Release {version} is missing file entry '{key}'.")
            filename = (
                "manifest.json"
                if key == "manifest"
                else _safe_bundle_filename(item.get("file"), key)
            )
            size = item.get("size")
            expected_sha = item.get("sha256")
            urls = item.get("urls")
            if (
                not isinstance(size, int)
                or size <= 0
                or not isinstance(expected_sha, str)
                or _SHA256_PATTERN.fullmatch(expected_sha) is None
                or not isinstance(urls, list)
                or not urls
            ):
                raise EnvironmentError(
                    f"Release {version} has invalid metadata for '{key}'."
                )
            expected_sha = expected_sha.lower()

            downloaded: bytes | None = None
            file_errors: list[str] = []
            for url in urls:
                if not isinstance(url, str):
                    file_errors.append(f"invalid URL entry {url!r}")
                    continue
                if status is not None:
                    status(f"bundle: fetching {filename} ({url})")
                try:
                    data = _fetch_bytes(url, timeout=timeout)
                except EnvironmentError as error:
                    file_errors.append(str(error))
                    continue
                actual_sha = hashlib.sha256(data).hexdigest()
                if len(data) != size or actual_sha != expected_sha:
                    file_errors.append(
                        f"{url}: verification mismatch (size={len(data)}/{size}, sha256={actual_sha})"
                    )
                    continue
                downloaded = data
                break

            if downloaded is None:
                raise EnvironmentError(
                    f"Failed to download verified {filename} for Vibe Mode {version}.",
                    details={"file": filename, "errors": file_errors},
                )
            (temp_dir / filename).write_bytes(downloaded)

        manifest = load_bundle(temp_dir, expected_target)
        if manifest.get("version") != version:
            raise EnvironmentError(
                f"Downloaded Vibe Mode bundle version {manifest.get('version')!r} "
                f"does not match feed version {version!r}."
            )

        previous_dir = destination.parent / f".{destination.name}.previous"
        shutil.rmtree(previous_dir, ignore_errors=True)
        if destination.exists():
            destination.replace(previous_dir)
        temp_dir.replace(destination)
        shutil.rmtree(previous_dir, ignore_errors=True)
        return manifest
    except Exception:
        shutil.rmtree(temp_dir, ignore_errors=True)
        raise


def _resolve_offline_bundle(
    expected_target: str,
    *,
    workspace: Any = None,
    version: str | None = None,
) -> tuple[Path, dict[str, Any]]:
    from .recovery import load_bundle

    candidates: list[tuple[tuple[int, int, int, int], Path, dict[str, Any]]] = []
    search_dirs: list[Path] = []
    target_cache = cache_root(expected_target)
    if target_cache.is_dir():
        search_dirs.extend(
            path for path in sorted(target_cache.iterdir())
            if path.is_dir() and not path.name.startswith(".")
        )
    if workspace is not None:
        legacy_dir = getattr(workspace, "recovery_dir", None)
        if isinstance(legacy_dir, Path) and (legacy_dir / "manifest.json").is_file():
            search_dirs.append(legacy_dir)

    for directory in search_dirs:
        try:
            manifest = load_bundle(directory, expected_target)
        except EnvironmentError:
            continue
        bundle_version = manifest.get("version")
        if not isinstance(bundle_version, str) or not version_satisfies(
            bundle_version, MINIMUM_RECOVERY_VERSION
        ):
            continue
        if version is not None and bundle_version != version:
            continue
        try:
            sort_key = version_sort_key(bundle_version)
        except ValueError:
            continue
        candidates.append((sort_key, directory, manifest))

    if not candidates:
        detail = f" version {version!r}" if version else ""
        raise EnvironmentError(
            f"No cached verified Vibe Mode{detail} bundle for target {expected_target!r} "
            f"was found in {target_cache}. Run without --offline or pass --recovery-bundle-dir PATH."
        )
    _, best_dir, best_manifest = max(candidates, key=lambda item: item[0])
    return best_dir, best_manifest


def resolve_reviewed_bundle(
    expected_target: str,
    *,
    workspace: Any = None,
    version: str | None = None,
    bundle_dir: str | Path | None = None,
    api_urls: Sequence[str] | None = None,
    offline: bool = False,
    status: Callable[[str], None] | None = None,
    timeout: float = 30.0,
) -> tuple[Path, dict[str, Any]]:
    """Resolve a verified reviewed Vibe Mode bundle from override, cache, or multi-source API."""
    from .recovery import load_bundle

    if version is not None and not version_satisfies(version, MINIMUM_RECOVERY_VERSION):
        raise SelectionError(
            f"Requested Vibe Mode version {version!r} is older than the minimum supported version "
            f"{MINIMUM_RECOVERY_VERSION!r}.",
            details={
                "requested_version": version,
                "minimum_version": MINIMUM_RECOVERY_VERSION,
            },
        )

    explicit_dir: Path | None = None
    if bundle_dir is not None:
        raw_path = Path(bundle_dir).expanduser()
        explicit_dir = raw_path.resolve() if raw_path.is_absolute() else (Path.cwd() / raw_path).resolve()
    elif os.environ.get("MOSAICO_RECOVERY_DIR"):
        raw_path = Path(os.environ["MOSAICO_RECOVERY_DIR"]).expanduser()
        explicit_dir = raw_path.resolve() if raw_path.is_absolute() else (Path.cwd() / raw_path).resolve()
    elif workspace is not None and getattr(workspace, "recovery_bundle_dir", None) is not None:
        explicit_dir = workspace.recovery_bundle_dir

    if explicit_dir is not None:
        manifest = load_bundle(explicit_dir, expected_target)
        bundle_version = manifest.get("version")
        if not isinstance(bundle_version, str) or not version_satisfies(
            bundle_version, MINIMUM_RECOVERY_VERSION
        ):
            raise EnvironmentError(
                f"Local Vibe Mode bundle at {explicit_dir} has version {bundle_version!r}, "
                f"which is older than the minimum supported version {MINIMUM_RECOVERY_VERSION!r}.",
                details={
                    "bundle_dir": str(explicit_dir),
                    "version": bundle_version,
                    "minimum_version": MINIMUM_RECOVERY_VERSION,
                },
            )
        if version is not None and bundle_version != version:
            raise SelectionError(
                f"Local Vibe Mode bundle at {explicit_dir} has version {bundle_version!r}, "
                f"expected {version!r}."
            )
        return explicit_dir, manifest

    if offline:
        return _resolve_offline_bundle(
            expected_target, workspace=workspace, version=version
        )

    urls = resolve_api_urls(workspace=workspace, cli_urls=api_urls)
    feed, source_url = _fetch_feed(urls, timeout=timeout)
    if status is not None:
        status(f"bundle: resolved Recovery feed from {source_url}")
    release = _select_release(feed, expected_target, version)
    selected_version = str(release["version"])

    target_cache = cache_root(expected_target)
    destination = target_cache / selected_version
    with _bundle_lock(target_cache / f".{selected_version}.lock"):
        if destination.is_dir():
            try:
                manifest = load_bundle(destination, expected_target)
                if manifest.get("version") == selected_version:
                    if status is not None:
                        status(f"bundle: reusing verified cache {destination}")
                    return destination, manifest
            except EnvironmentError:
                pass
        manifest = _download_release_to_dir(
            release,
            destination,
            expected_target,
            timeout=timeout,
            status=status,
        )
        return destination, manifest

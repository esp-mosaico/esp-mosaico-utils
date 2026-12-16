#!/usr/bin/env python3
"""Validate a reviewed Vibe Mode Recovery bundle from a local directory or API feed."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "mosaico-tools" / "tools"))

from mosaico_cli.errors import MosaicoError
from mosaico_cli.recovery import load_bundle
from mosaico_cli.recovery_feed import resolve_reviewed_bundle


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--bundle-dir", type=Path, help="Local reviewed Recovery bundle directory")
    source.add_argument(
        "--from-api",
        action="store_true",
        help="Resolve and verify a reviewed bundle from the Recovery API feed",
    )
    parser.add_argument("--target", default="esp32s31", help="Expected chip target")
    parser.add_argument("--version", help="Expected Vibe Mode version (with --from-api)")
    parser.add_argument(
        "--api-url",
        action="append",
        help="Override Recovery manifest API URL (repeatable)",
    )
    parser.add_argument("--offline", action="store_true", help="Use cached bundle only")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    try:
        if args.bundle_dir is not None:
            manifest = load_bundle(args.bundle_dir, args.target)
            location = str(args.bundle_dir)
        else:
            bundle_dir, manifest = resolve_reviewed_bundle(
                args.target,
                version=args.version,
                api_urls=args.api_url,
                offline=args.offline,
            )
            location = str(bundle_dir)
    except MosaicoError as error:
        print(str(error), file=sys.stderr)
        return 1
    print(f"Vibe Mode {manifest['version']}: all Recovery images verified ({location})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

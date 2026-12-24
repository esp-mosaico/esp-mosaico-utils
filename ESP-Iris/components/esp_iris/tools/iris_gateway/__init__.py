"""ESP-Iris PC hub."""

import sys

if sys.version_info < (3, 10):  # noqa: UP036 - report unsupported runtimes before imports
    raise SystemExit("ESP-Iris requires Python 3.10 or newer.")

from .protocol import Frame, FrameDecoder

__all__ = ["Frame", "FrameDecoder", "IrisHub"]
__version__ = "0.3.0"


def __getattr__(name: str):
    """Keep bundle-only tooling independent of Gateway runtime packages."""

    if name == "IrisHub":
        from .hub import IrisHub

        return IrisHub
    raise AttributeError(name)

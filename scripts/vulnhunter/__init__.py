"""VulnHunter — authorized bug bounty research and vulnerability discovery harness.

The package is deliberately standard-library only so it runs on a fresh machine
with no third-party dependencies. Optional external binaries (subfinder, httpx,
etc.) are detected at runtime and used when present.
"""

__version__ = "1.0.0"
__all__ = ["__version__"]

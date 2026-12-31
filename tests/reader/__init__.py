"""Load the display and thread code for tests without importing Home Assistant."""

from pathlib import Path

__path__ = [
    str(Path(__file__).resolve().parents[2] / "custom_components" / "systatouch")
]

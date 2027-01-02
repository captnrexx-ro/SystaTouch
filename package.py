"""Build a reproducible manual installation ZIP with no local configuration."""

import json
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

root = Path(__file__).resolve().parent
component = root / "custom_components" / "systatouch"
version = json.loads((component / "manifest.json").read_text())["version"]
out = root / "dist" / f"SystaTouch-{version}.zip"
out.parent.mkdir(exist_ok=True)
paths = [
    root / name
    for name in (
        "LICENSE",
        *(
            f"README{suffix}.md"
            for suffix in ("", ".en", ".it", ".nl", ".pl", ".fr", ".es")
        ),
        "docs/display.png",
        "docs/week.png",
        "dashboard.yaml",
        "ANLEITUNG.md",
        "DIAGNOSE.md",
        "CHANGELOG.md",
    )
]
for pattern in (
    "*.py",
    "manifest.json",
    "strings.json",
    "display-card.js",
    "translations/*.json",
    "brand/icon*.png",
):
    paths.extend(component.glob(pattern))
with ZipFile(out, "w") as archive:
    for path in sorted(paths):
        info = ZipInfo(path.relative_to(root).as_posix())
        info.external_attr = 0o100644 << 16
        archive.writestr(info, path.read_bytes(), compress_type=ZIP_DEFLATED)
with ZipFile(out) as archive:
    assert archive.testzip() is None
    assert {p.relative_to(root).as_posix(): p.read_bytes() for p in paths} == {
        name: archive.read(name) for name in archive.namelist()
    }
print(out)

"""Check the HACS payload and browser cache version."""

import json
import re
import tomllib
from pathlib import Path

from custom_components.appliance_care.const import DOMAIN
from PIL import Image


def test_distribution():
    """Catch missing assets and mismatched versions before a release."""
    root = Path("custom_components") / DOMAIN
    manifest = json.loads((root / "manifest.json").read_text())
    hacs = json.loads(Path("hacs.json").read_text())
    project = tomllib.loads(Path("pyproject.toml").read_text())["project"]
    card = (root / "frontend/appliance-care-card.js").read_text()
    assert manifest["domain"] == DOMAIN
    assert manifest["name"] == hacs["name"]
    assert hacs["homeassistant"] in Path("README.md").read_text()
    assert manifest["version"] == project["version"]
    assert f'const VERSION = "{manifest["version"]}"' in card
    for name in ("icon.png", "icon@2x.png"):
        with Image.open(root / "brand" / name) as icon:
            assert icon.width == icon.height
            icon.verify()
    for lang in ("fr", "en"):
        for folder in (root, root / "frontend"):
            assert (folder / "translations" / f"{lang}.json").is_file()
    for doc in ("README.md", "README.fr.md"):
        for image in re.findall(
            r"!\[.*?\]\((docs/images/[^)]+)\)", Path(doc).read_text()
        ):
            assert Path(image).is_file()

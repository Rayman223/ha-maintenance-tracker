"""Check the HACS payload, migration data and browser cache version."""

import json
import re
import tomllib
from pathlib import Path

from custom_components.appliance_care.const import DOMAIN
from custom_components.appliance_care.transfer import parse_state
from PIL import Image
from scripts.export_legacy import convert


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


def test_convert_old_store(tmp_path):
    """Preserve old service baselines and skip unrelated entries."""
    task = {
        "title": "Filter",
        "subentry_id": "T",
        "subentry_type": "task",
        "data": {"name": "Filter", "limit_cycles": 30},
    }
    old = {
        "domain": "maintenance_tracker",
        "entry_id": "A",
        "title": "Washer",
        "data": {"name": "Washer", "detection_mode": "none"},
        "subentries": [task],
    }
    data = {"entries": [old, {"domain": "other", "data": {"secret": "private"}}]}
    state = {
        "appliance": {"cycles": 37},
        "tasks": {
            "T": {
                "baseline_cycles": 12,
                "last_service": "2025-02-01T00:00:00+00:00",
                "last_note": "cleaned",
            }
        },
    }
    (tmp_path / "core.config_entries").write_text(json.dumps({"data": data}))
    (tmp_path / "maintenance_tracker.A").write_text(json.dumps({"data": state}))
    result = convert(tmp_path)
    assert "private" not in json.dumps(result)
    appliance, tasks = parse_state(result["appliances"][0])
    assert appliance.cycles - tasks[0].baseline_cycles == 25
    assert tasks[0].last_note == "cleaned"

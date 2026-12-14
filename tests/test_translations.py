"""Verify every locale against the English dictionary."""

import json
import re
from pathlib import Path


def placeholders(data):
    """Compare nested keys and their named substitutions."""
    if isinstance(data, dict):
        return {key: placeholders(value) for key, value in data.items()}
    assert isinstance(data, str)
    assert data.strip()
    return sorted(re.findall(r"{(\w+)}", data))


def test_translation_keys():
    """Check all newly added languages as well."""
    root = Path("custom_components/appliance_care")
    for folder in (root / "translations", root / "frontend/translations"):
        expected = placeholders(json.loads((folder / "en.json").read_text()))
        for path in folder.glob("*.json"):
            assert placeholders(json.loads(path.read_text())) == expected, path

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


def test_minimum_version():
    """The minimum CI dependency follows the HACS declaration."""
    minimum = json.loads(Path("hacs.json").read_text())["homeassistant"]
    assert (
        f"homeassistant=={minimum}"
        in Path("requirements-minimum.txt").read_text().splitlines()
    )
    for doc in ("README.md", "README.fr.md"):
        assert minimum in Path(doc).read_text()


async def test_frontend_registration(hass, manual_entry, setup_integration):
    """Serve the versioned card and translations once, even on reload."""
    from unittest.mock import patch

    from custom_components.appliance_care import CARD_URL
    from homeassistant.components.http import HomeAssistantHTTP

    hass.config.components.add("frontend")
    with (
        patch.object(
            HomeAssistantHTTP, "async_register_static_paths", autospec=True
        ) as paths,
        patch(
            "custom_components.appliance_care.add_extra_js_url", autospec=True
        ) as register,
    ):
        await setup_integration(manual_entry)
        await hass.config_entries.async_reload(manual_entry.entry_id)
        register.assert_called_once()
        assert register.call_args.args[1].startswith(CARD_URL + "?v=")
        assert any(
            CARD_URL in {cfg.url_path for cfg in call.args[1]}
            for call in paths.call_args_list
        )

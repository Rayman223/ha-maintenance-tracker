"""Find the test plugin built for this exact Home Assistant release."""

import re
import sys
from urllib.error import HTTPError

from scripts.compatibility.matrix import fetch

URL = "https://pypi.org/pypi"
PLUGIN = "pytest-homeassistant-custom-component"


def resolve(target):
    """Check release metadata near the Core upload, including delayed builds."""
    try:
        core = fetch(f"{URL}/homeassistant/{target}/json")
    except HTTPError as error:
        # The container channel can advance before the PyPI release appears.
        if error.code == 404:
            return None
        raise
    if not core["urls"]:
        return None
    published = min(f["upload_time"] for f in core["urls"])
    releases = fetch(f"{URL}/{PLUGIN}/json")["releases"]
    candidates = sorted(
        (files[0]["upload_time"], version)
        for version, files in releases.items()
        if files
        and not files[0]["yanked"]
        and files[0]["upload_time"] >= published
        and re.fullmatch(r"\d+\.\d+\.\d+", version)
    )
    for _, version in candidates[:5]:
        info = fetch(f"{URL}/{PLUGIN}/{version}/json")["info"]
        if f"homeassistant=={target}" in info["requires_dist"]:
            python = re.match(r">=(3\.\d+)", core["info"]["requires_python"])
            if not python:
                raise ValueError("Check the Python requirement of Home Assistant")
            return version, python[1]
    return None


if __name__ == "__main__":
    target = sys.argv[1]
    if match := resolve(target):
        print(f"plugin={match[0]}")
        print(f"python={match[1]}")
    elif sys.argv[2] == "minimum":
        raise RuntimeError(f"No compatible pytest plugin for minimum {target}")
    else:
        print(
            f"::warning::No matching pytest plugin found for HA {target}. "
            "Only Docker and Playwright cover this version.",
            file=sys.stderr,
        )

"""Resolve exact releases for the Home Assistant compatibility workflow."""

import json
import os
import re
import sys
from pathlib import Path
from urllib.request import Request, urlopen

STABLE = r"\d{4}\.\d{1,2}\.\d+"


def fetch(url):
    """Read public version metadata."""
    request = Request(url, headers={"User-Agent": "Appliance-Care-Compatibility/1.0"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def channel(name):
    """Only permit release tags from the official version service."""
    version = fetch(f"https://version.home-assistant.io/{name}.json")["homeassistant"][
        "default"
    ]
    if not re.fullmatch(STABLE + (r"(?:b\d+)?" if name == "beta" else ""), version):
        raise ValueError(f"Unexpected {name} version")
    return version


def previous(stable, releases):
    """Find the last non-yanked patch before this monthly release."""
    month = tuple(map(int, stable.split(".")[:2]))
    candidates = [
        tuple(map(int, tag.split(".")))
        for tag, files in releases.items()
        if re.fullmatch(STABLE, tag) and any(not f["yanked"] for f in files)
    ]
    return ".".join(map(str, max(v for v in candidates if v[:2] < month)))


def targets(event, weekly):
    """Skip redundant beta runs when the two channels coincide."""
    stable = channel("stable")
    releases = fetch("https://pypi.org/pypi/homeassistant/json")["releases"]
    prior = previous(stable, releases)
    minimum = json.loads(Path("hacs.json").read_text())["homeassistant"]
    if not re.fullmatch(STABLE, minimum):
        raise ValueError("Invalid minimum release")
    rows = [("stable", prior, stable)]
    if event != "schedule" or weekly:
        rows.append(("minimum", minimum, minimum))
    if event in {"schedule", "workflow_dispatch"}:
        try:
            beta = channel("beta")
        except (OSError, ValueError, KeyError, TypeError) as error:
            print(
                f"::warning::Beta release unavailable ({type(error).__name__}). "
                "Skipping the advisory beta job.",
                file=sys.stderr,
            )
        else:
            if beta != stable:
                rows.append(("beta", stable, beta))
        if weekly or event == "workflow_dispatch":
            rows.extend([("previous", prior, prior), ("dev", stable, "dev")])
    return [
        {"channel": name, "source": source, "target": target}
        for name, source, target in rows
    ]


if __name__ == "__main__":
    matrix = targets(os.environ["GITHUB_EVENT_NAME"], os.environ["WEEKLY"] == "true")
    print("matrix=" + json.dumps({"include": matrix}))

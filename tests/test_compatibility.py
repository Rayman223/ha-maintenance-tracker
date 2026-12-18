"""Offline regression tests for the compatibility matrix."""

from urllib.error import HTTPError

import pytest
from scripts.compatibility import matrix, plugin


@pytest.mark.parametrize(
    ("event", "weekly", "beta", "expected"),
    [
        ("pull_request", False, "2026.2.0b1", ["stable", "minimum"]),
        ("schedule", False, "2026.1.1", ["stable"]),
        ("schedule", False, "2026.2.0b1", ["stable", "beta"]),
        ("schedule", True, "2026.1.1", ["stable", "minimum", "previous", "dev"]),
        (
            "workflow_dispatch",
            False,
            "2026.2.0b1",
            ["stable", "minimum", "beta", "previous", "dev"],
        ),
    ],
)
def test_matrix(monkeypatch, event, weekly, beta, expected):
    """Cover year boundaries, pre-releases, yanked files and numeric patches."""
    releases = {
        tag: [{"yanked": tag.endswith(".11")}]
        for tag in ["2025.12.9", "2025.12.10", "2025.12.11", "2026.1.0", "2026.2.0b1"]
    }
    monkeypatch.setattr(matrix, "fetch", lambda url: {"releases": releases})
    monkeypatch.setattr(matrix, "channel", {"stable": "2026.1.1", "beta": beta}.get)
    rows = matrix.targets(event, weekly)
    assert [row["channel"] for row in rows] == expected
    assert rows[0]["source"] == "2025.12.10"
    assert rows[0]["target"] == "2026.1.1"


def test_invalid_release(monkeypatch):
    """Never pass arbitrary metadata to the workflow."""
    monkeypatch.setattr(
        matrix, "fetch", lambda url: {"homeassistant": {"default": "latest"}}
    )
    with pytest.raises(ValueError, match="Unexpected stable version"):
        matrix.channel("stable")


def test_exact_plugin(monkeypatch):
    """A recent plugin release may be for a different version of Core."""

    def metadata(url):
        if "/homeassistant/" in url:
            return {
                "urls": [{"upload_time": "2025-12-01"}],
                "info": {"requires_python": ">=3.13.2"},
            }
        if "/0.13.298/" in url:
            return {"info": {"requires_dist": ["homeassistant==2025.12.0"]}}
        return {
            "releases": {"0.13.298": [{"upload_time": "2025-12-05", "yanked": False}]}
        }

    monkeypatch.setattr(plugin, "fetch", metadata)
    assert plugin.resolve("2025.12.0") == ("0.13.298", "3.13")
    assert plugin.resolve("2025.12.1") is None


def test_beta_outage(monkeypatch, capsys):
    """A broken advisory feed must not suppress the weekly matrix."""

    def unavailable(name):
        if name == "beta":
            raise TimeoutError
        return "2026.1.1"

    releases = {"2025.12.2": [{"yanked": False}]}
    monkeypatch.setattr(matrix, "channel", unavailable)
    monkeypatch.setattr(matrix, "fetch", lambda url: {"releases": releases})
    rows = matrix.targets("schedule", weekly=True)
    assert [row["channel"] for row in rows] == ["stable", "minimum", "previous", "dev"]
    assert "::warning::" in capsys.readouterr().err


@pytest.mark.parametrize("status", [404, 503])
def test_unpublished_core(monkeypatch, status):
    """Distinguish a missing release from a PyPI outage."""

    def missing(url):
        raise HTTPError(url, status, "Unavailable", {}, None)

    monkeypatch.setattr(plugin, "fetch", missing)
    if status == 404:
        assert plugin.resolve("2026.2.0b1") is None
    else:
        with pytest.raises(HTTPError):
            plugin.resolve("2026.2.0b1")

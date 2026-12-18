"""Exercise a fresh Appliance Care installation across two real HA boots."""

import json
import os
import re
import secrets
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import Error, expect, sync_playwright

URL = "http://127.0.0.1:18123"
IMAGE = "ghcr.io/home-assistant/home-assistant:"
TASKS = ["Drum", "Filter", "Seal"]


def configure(config):
    """Use a private dashboard and skip onboarding steps that add cloud services."""
    for name in ("configuration.yaml", "dashboard.yaml"):
        shutil.copy(Path(__file__).with_name(name), config)
    storage = config / ".storage"
    storage.mkdir()
    (storage / "onboarding").write_text(
        json.dumps(
            {
                "key": "onboarding",
                "version": 4,
                "minor_version": 1,
                "data": {"done": ["core_config", "analytics", "integration"]},
            }
        )
    )
    component = Path("custom_components/appliance_care")
    shutil.copytree(
        component, config / component, ignore=shutil.ignore_patterns("__pycache__")
    )


def docker(*args):
    """Run a Docker operation and return stdout."""
    return subprocess.check_output(["docker", *args], text=True).strip()


@contextmanager
def storage():
    """Keep the same isolated Docker volume across both containers."""
    volume = docker("volume", "create")
    try:
        yield volume
    finally:
        docker("volume", "rm", volume)


@contextmanager
def server(volume, version, *, fresh=False):
    """Stop gracefully so HA flushes its stores before the next image starts."""
    container = docker(
        "create",
        "--publish",
        "127.0.0.1:18123:8123",
        "--volume",
        f"{volume}:/config",
        IMAGE + version,
    )
    try:
        if fresh:
            with TemporaryDirectory() as directory:
                configure(Path(directory))
                docker("cp", directory + "/.", container + ":/config")
        docker("start", container)
        try:
            yield
        finally:
            docker("stop", "--timeout", "60", container)
            logs = subprocess.check_output(
                ["docker", "logs", container], stderr=subprocess.STDOUT, text=True
            )
            print(logs[-6000:])
            for line in logs.splitlines():
                if re.search(r"appliance_care", line, re.I) and re.search(
                    r"deprecated|will (be removed|stop working)", line, re.I
                ):
                    print(f"::warning::{line}")
            if docker("inspect", "-f", "{{.State.ExitCode}}", container) == "137":
                raise RuntimeError("HA was killed before it could flush its stores")
    finally:
        docker("rm", "-f", container)


def ready(request, headers=None):
    """Wait for onboarding or for Core to finish loading the stored entries."""
    path = "/api/config" if headers else "/api/onboarding"
    for _ in range(120):
        try:
            response = request.get(URL + path, headers=headers, timeout=2000)
            if response.ok and (not headers or response.json()["state"] == "RUNNING"):
                return
        except Error:
            pass
        time.sleep(1)
    raise TimeoutError("Home Assistant did not start")


def onboard(request):
    """Create an ephemeral owner and install the integration via its config flow."""
    client = URL + "/"
    user = request.post(
        URL + "/api/onboarding/users",
        data={
            "name": "Owner",
            "username": "owner",
            "password": secrets.token_urlsafe(),
            "language": "en",
            "client_id": client,
        },
        fail_on_status_code=True,
    ).json()
    tokens = request.post(
        URL + "/auth/token",
        form={
            "grant_type": "authorization_code",
            "code": user["auth_code"],
            "client_id": client,
        },
        fail_on_status_code=True,
    ).json()
    tokens.update(
        hassUrl=URL,
        clientId=client,
        expires=int((time.time() + tokens["expires_in"]) * 1000),
    )
    headers = {"Authorization": "Bearer " + tokens["access_token"]}
    ready(request, headers)
    endpoint = URL + "/api/config/config_entries/flow"
    flow = request.post(
        endpoint,
        headers=headers,
        data={"handler": "appliance_care"},
        fail_on_status_code=True,
    ).json()
    entry = request.post(
        endpoint + "/" + flow["flow_id"],
        headers=headers,
        data={"name": "Washer", "detection_mode": "none"},
        fail_on_status_code=True,
    ).json()
    assert entry["type"] == "create_entry", entry
    return tokens


def manage(page, op, **data):
    """Use the authenticated dashboard WebSocket."""
    return page.evaluate(
        "msg => document.querySelector('home-assistant').hass.callWS(msg)",
        {"type": "appliance_care/manage", "op": op, "data": data},
    )


def dashboard(browser, tokens, language, version):
    """Open Lovelace with automatic card registration."""
    # Scope the owner session to the test origin, including across navigations.
    origin = {
        "origin": URL,
        "localStorage": [{"name": "hassTokens", "value": json.dumps(tokens)}],
    }
    page = browser.new_page(
        locale=language, storage_state={"cookies": [], "origins": [origin]}
    )
    page.on(
        "pageerror", lambda error: print("Browser error", error.message, error.stack)
    )
    page.goto(URL + "/appliance-test/0")
    page.wait_for_function(
        "() => document.querySelector('home-assistant')"
        "?.hass?.config?.state === 'RUNNING'"
    )
    actual = page.evaluate(
        "document.querySelector('home-assistant').hass.config.version"
    )
    print(f"Running Home Assistant {actual}")
    assert actual == version or (version == "dev" and ".dev" in actual)
    page.wait_for_function("() => !!customElements.get('appliance-care-card')")
    expect(page.locator("appliance-care-card")).to_be_visible(timeout=15000)
    return page


def check_errors(page):
    """Fail on exceptions originating in the bundled card."""
    for error in page.page_errors():
        detail = f"{error.message} {error.stack}"
        assert not re.search("appliance[-_]care", detail, re.I), detail


def check_tasks(page, label):
    """Check discovery, translations and all task entities in the actual card."""
    card = page.locator("appliance-care-card")
    expect(card.locator("article")).to_have_count(3, timeout=20000)
    for task in TASKS:
        expect(card.locator("article h3").get_by_text(task, exact=True)).to_be_visible()
    expect(card.locator('[data-action="done"]').first).to_have_text(label)
    return card


def seed(page):
    """Record a service at 15 cycles and verify the exported history."""
    (entry,) = manage(page, "list")
    manage(
        page,
        "batch",
        entry_id=entry["id"],
        tasks=[{"name": name, "limit_cycles": 30} for name in TASKS],
    )
    card = check_tasks(page, "Mark as done")
    page.evaluate(
        """id => document.querySelector('home-assistant').hass.callService(
        'appliance_care', 'add_cycles', {count: 15}, {entity_id: id})""",
        entry["counter"],
    )
    drum = card.locator("article").filter(has_text="Drum")
    expect(drum.locator(".pill")).to_contain_text("50%")
    drum.locator('[data-action="done"]').click()
    card.locator('input[name="note"]').fill("Checked before upgrade")
    card.locator("form button.primary").click()
    expect(drum.locator(".pill")).to_contain_text("0%")
    snapshot = manage(page, "export")
    (item,) = snapshot["appliances"]
    assert item["state"]["cycles"] == 15
    assert any(t["state"]["history"] for t in item["tasks"])
    return snapshot, manage(page, "list")


def main(source, target):
    """Compare service history, counters, settings and registry IDs across boots."""
    with storage() as volume, sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        request = pw.request.new_context()
        with server(volume, source, fresh=True):
            ready(request)
            tokens = onboard(request)
            page = dashboard(browser, tokens, "en", source)
            snapshot, entries = seed(page)
            check_errors(page)
            page.close()
        with server(volume, target):
            ready(request, {"Authorization": "Bearer " + tokens["access_token"]})
            page = dashboard(browser, tokens, "fr", target)
            card = check_tasks(page, "Effectué")
            assert manage(page, "list") == entries, "Entity registry changed"
            assert manage(page, "export") == snapshot, "Stored appliance data changed"
            card.locator('[data-action="cycle"]').click()
            expect(card.locator("footer")).to_contain_text("16")
            assert manage(page, "export")["appliances"][0]["state"]["cycles"] == 16
            card.locator('[data-action="tab"][data-id="journal"]').click()
            expect(
                card.get_by_text("Checked before upgrade", exact=False)
            ).to_be_visible()
            check_errors(page)
            page.close()
        browser.close()


if __name__ == "__main__":
    main(*sys.argv[1:])

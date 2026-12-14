"""Local and Companion notifications, scoped to a single alert generation."""

import json
import logging
from pathlib import Path
from secrets import token_hex

from homeassistant.components import persistent_notification
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import DOMAIN, STATUS_DUE_SOON, STATUS_OK, STATUS_OVERDUE

DEFAULTS = {
    "enabled": True,
    "persistent": True,
    "hour": None,
    "targets": [],
    "prealert": False,
}


def messages(language):
    """Reuse the card's localized actions in the server language."""
    folder = Path(__file__).parent / "frontend" / "translations"
    content = json.loads((folder / "en.json").read_text())
    path = folder / (language.split("-")[0] + ".json")
    if path.is_file():
        content.update(json.loads(path.read_text()))
    return content


async def deliver(coordinator, key, progress, task):
    """Dispatch at most once per stage and catch up after outages."""
    options = coordinator.reminders
    now = dt_util.now()
    stage = progress.status
    if (
        stage == STATUS_OK
        or (stage == STATUS_DUE_SOON and not options["prealert"])
        or not options["enabled"]
        or not progress.limits.notify
    ):
        if task.alert or task.snooze_until:
            coordinator.clear_alert(key)
            return True
        return False
    if task.snooze_until:
        if now < task.snooze_until:
            return False
    elif task.alert == stage or (
        options["hour"] is not None and now.hour < options["hour"]
    ):
        return False
    task.snooze_until = None
    task.alert = stage
    task.token = token_hex(16)
    text = coordinator.messages
    title = coordinator.task_title(key)
    message = text["due_message" if stage == STATUS_OVERDUE else "soon_message"].format(
        task=title, appliance=coordinator.config_entry.title
    )
    tag = f"{DOMAIN}_{key}"
    if options["persistent"]:
        persistent_notification.async_create(
            coordinator.hass, message, title=title, notification_id=tag
        )
    actions = [
        {"action": f"{DOMAIN}_{task.token}_{action}", "title": text[action]}
        for action in ("done", "later")
    ]
    for service in options["targets"]:
        try:
            await coordinator.hass.services.async_call(
                "notify",
                service,
                {
                    "title": title,
                    "message": message,
                    "data": {"tag": tag, "actions": actions},
                },
                blocking=True,
            )
        except HomeAssistantError:
            logging.getLogger(__name__).exception("Could not notify %s", service)
    return True

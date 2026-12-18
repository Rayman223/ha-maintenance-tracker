"""Local and Companion notifications, scoped to a single alert generation."""

import json
import logging
from datetime import timedelta
from pathlib import Path
from secrets import token_hex

from homeassistant.components import persistent_notification
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util import dt as dt_util

from .const import DOMAIN, STATUS_DUE_SOON, STATUS_OK, STATUS_OVERDUE

DEFAULTS = {
    "frequency": "instant",
    "weekday": 0,
    "enabled": True,
    "vacation_until": None,
    "persistent": True,
    "hour": None,
    "source_timeout": 60,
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
    if stage == STATUS_OK or not options["enabled"] or not progress.limits.notify:
        if task.alert or task.snooze_until:
            coordinator.clear_alert(key)
            return True
        return False

    if options["frequency"] != "instant":
        if task.alert:
            coordinator.clear_alert(key)
            return True
        return False

    changed = False
    if task.alert and task.alert != stage:
        coordinator.clear_alert(key)
        changed = True
    if task.snooze_until:
        if now < task.snooze_until:
            return changed
    elif stage == STATUS_DUE_SOON and not options["prealert"] and not task.alert:
        # Keep a manually requested reminder actionable after the next refresh.
        return changed
    elif not task.alert and options["hour"] is not None and now.hour < options["hour"]:
        return changed

    if coordinator.vacation_active:
        return changed
    if not task.token:
        task.snooze_until = None
        task.alert = stage
        task.token = token_hex(16)
        changed = True
    token = task.token
    text = coordinator.messages
    title = coordinator.task_title(key)
    message = text["due_message" if stage == STATUS_OVERDUE else "soon_message"].format(
        task=title, appliance=coordinator.config_entry.title
    )
    tag = f"{DOMAIN}_{key}"
    if options["persistent"] and key not in coordinator.persistent_alerts:
        coordinator.persistent_alerts.add(key)
        persistent_notification.async_create(
            coordinator.hass, message, title=title, notification_id=tag
        )
    actions = [
        {"action": f"{DOMAIN}_{task.token}_{action}", "title": text[action]}
        for action in ("done", "later")
    ]
    for service in options["targets"]:
        if token != task.token:
            break
        if service in task.sent_targets or not coordinator.hass.services.has_service(
            "notify", service
        ):
            continue
        task.sent_targets.add(service)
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
        except (HomeAssistantError, OSError):
            if task.token == token:
                task.sent_targets.discard(service)
            logging.getLogger(__name__).exception("Could not notify %s", service)
        else:
            changed = True
    return changed


async def send_digests(hass, appliances):
    """Send at most one digest per destination for the current schedule."""
    now = dt_util.now()
    groups = {}
    changed = set()
    for entry in appliances:
        c = entry.runtime_data
        opts = c.reminders
        frequency = opts["frequency"]
        if frequency == "instant" or not opts["enabled"] or c.vacation_active:
            continue
        hour = opts["hour"] if opts["hour"] is not None else 9
        if now.hour < hour and frequency == "daily":
            continue
        day = now.date()
        if frequency == "weekly":
            day -= timedelta(days=(day.weekday() - opts["weekday"]) % 7)
            if day == now.date() and now.hour < hour:
                continue
        slot = day.isoformat()
        if slot < c.digest_since:
            continue
        lines = []
        for key, p in c.data.progress.items():
            task = c.data.tasks[key]
            if (
                not p.limits.notify
                or p.status == STATUS_OK
                or (p.status == STATUS_DUE_SOON and not opts["prealert"])
                or (task.snooze_until and task.snooze_until > now)
                or key not in entry.subentries
            ):
                continue
            lines.append(
                (
                    p.status != STATUS_OVERDUE,
                    entry.title,
                    c.task_title(key),
                    c.messages[p.status],
                )
            )
        targets = set(opts["targets"])
        if opts["persistent"]:
            targets.add(None)
        for target in targets:
            if c.digest_sent.get(target or "_local", "") >= slot:
                continue
            if not lines:
                # Close empty slots too. New tasks wait for the next scheduled digest.
                c.digest_sent[target or "_local"] = slot
                changed.add(c)
                continue
            groups.setdefault(target, []).append((c, slot, lines))
    for target, items in groups.items():
        lines = sorted(line for _, _, rows in items for line in rows)
        message = "\n".join(
            f"{status} · {name} · {task}" for _, name, task, status in lines
        )
        title = items[0][0].messages["digest"]
        if target is None:
            # A later schedule must not overwrite an earlier group's report.
            schedules = {}
            for c, _, rows in items:
                opts = c.reminders
                hour = opts["hour"] if opts["hour"] is not None else 9
                weekday = opts["weekday"] if opts["frequency"] == "weekly" else "daily"
                schedules.setdefault((weekday, hour), []).extend(rows)
            for (weekday, hour), rows in schedules.items():
                persistent_notification.async_create(
                    hass,
                    "\n".join(
                        f"{status} · {name} · {task}"
                        for _, name, task, status in sorted(rows)
                    ),
                    title=title,
                    notification_id=f"{DOMAIN}_digest_{weekday}_{hour}",
                )
        else:
            if not hass.services.has_service("notify", target):
                continue
            try:
                await hass.services.async_call(
                    "notify",
                    target,
                    {"title": title, "message": message},
                    blocking=True,
                )
            except (HomeAssistantError, OSError):
                logging.getLogger(__name__).exception(
                    "Could not send maintenance digest"
                )
                continue
        for c, slot, _ in items:
            c.digest_sent[target or "_local"] = slot
            changed.add(c)
    for c in changed:
        await c.async_save_digest()

"""Portable snapshots and conversion of calendar-only registries."""

from datetime import date, datetime
from math import isfinite

import voluptuous as vol
from homeassistant.helpers import config_validation as cv
from homeassistant.util import dt as dt_util

from .const import EXPORT_VERSION, GENERAL_GROUP_ID
from .models import ApplianceState, TaskState


def snapshot(entries):
    """Export data without notification tokens or in-flight callbacks."""
    result = []
    for entry in entries:
        c = entry.runtime_data
        config = {**entry.data, **entry.options}
        config["name"] = entry.title
        tasks = []
        for key, t in entry.subentries.items():
            state = c.data.tasks[key].as_dict()
            state.pop("token")
            state.pop("sent_targets")
            tasks.append(
                {
                    "ref": t.unique_id,
                    "name": t.title,
                    "config": dict(t.data),
                    "state": state,
                }
            )
        result.append(
            {
                "name": entry.title,
                "general": entry.unique_id == GENERAL_GROUP_ID,
                "config": config,
                "settings": c.reminders,
                "tasks": tasks,
                "state": c.data.appliance.as_dict(),
            }
        )
    return {"version": EXPORT_VERSION, "format": "appliance_care", "appliances": result}


def unpack(document, group):
    """Recognize only supported formats, never a full HA backup."""
    if document.get("format") == "appliance_care":
        version = document.get("version")
        if type(version) is not int or version != EXPORT_VERSION:
            raise ValueError("Unsupported Appliance Care export version")
        items = document["appliances"]
        for item in items:
            # Missing native state would silently reset usage and service history.
            if not {"cycles", "runtime"} <= item["state"].keys():
                raise ValueError
            for task in item["tasks"]:
                if (
                    not {
                        "baseline_cycles",
                        "baseline_runtime",
                        "last_service",
                        "history",
                        "service_count",
                    }
                    <= task["state"].keys()
                ):
                    raise ValueError("Incomplete task state")
        return items
    registry = document.get("data", document)
    if not isinstance(registry, dict) or not isinstance(registry.get("trackers"), list):
        raise ValueError
    tasks = []
    for item in registry["trackers"]:
        config = {
            "name": item["title"],
            "limit_days": item["lifespan_days"],
            "initial_date": item["last_done"],
            "category": item.get("category", ""),
            "icon": item.get("icon") or "mdi:wrench",
            "instructions": item.get("notes", ""),
        }
        tasks.append({"name": config["name"], "config": config})
    return [{"name": group, "general": True, "config": {"name": group}, "tasks": tasks}]


def positive(number):
    """Require a finite, non-negative quantity."""
    if not isinstance(number, (int, float)) or not isfinite(number) or number < 0:
        raise ValueError
    return number


def timestamp(value):
    """Normalize imported timestamps for local calendar calculations."""
    when = dt_util.as_utc(datetime.fromisoformat(value))
    if when > dt_util.utcnow():
        raise ValueError("Future service date")
    return when.isoformat()


def cycle_reading(value):
    """Only whole readings can become the reference after an undo."""
    if type(value) is not int or value < 0:
        raise ValueError("Invalid cycle reading")
    return value


RECORD = vol.Schema(
    {
        vol.Optional("record_id"): cv.slug,
        vol.Optional("seconds"): positive,
        "date": timestamp,
        "cost": positive,
        "currency": str,
        "note": vol.Any(None, str),
        "part": vol.Any(None, str),
        "hours": positive,
        "cycles": cycle_reading,
        "overdue": bool,
    },
    required=True,
)


def parse_state(item):
    """Validate all records before creating the first appliance."""
    if not isinstance(item.get("state", {}).get("archived", False), bool):
        raise ValueError("Invalid appliance archive flag")
    state = ApplianceState.from_dict(item.get("state", {}))
    if state.counter_source is not None and not isinstance(state.counter_source, str):
        raise ValueError
    if not isinstance(state.counter_reset, bool):
        raise ValueError
    if state.counter_reading is not None and (
        type(state.counter_reading) is not int or state.counter_reading < 0
    ):
        raise ValueError
    positive(state.runtime)
    positive(state.cycles)
    date.fromisoformat(state.tracking_since)
    date.fromisoformat(state.retained_since)
    for day, values in state.daily.items():
        date.fromisoformat(day)
        cycles, seconds = values
        positive(cycles)
        positive(seconds)
    if state.active_since is not None:
        pending = positive(state.cycle_runtime)
        # A manual downward correction can leave less than the active duration.
        # Apply the same floor as the coordinator when discarding a live cycle.
        state.runtime = max(0.0, state.runtime - pending)
    state.active_since = state.last_tick = None
    state.cycle_runtime = 0
    tasks = []
    for task in item["tasks"]:
        raw = task.get("state")
        if not raw:
            tasks.append(None)
            continue
        if not isinstance(raw.get("archived", False), bool):
            raise ValueError("Invalid task archive flag")
        saved = TaskState.from_dict(raw)
        saved.token = saved.alert = ""
        saved.sent_targets.clear()
        positive(saved.baseline_cycles)
        positive(saved.baseline_runtime)
        if item.get("state", {}).get("active_since"):
            # Servicing during this cycle may have captured provisional hours.
            saved.baseline_runtime = min(saved.baseline_runtime, state.runtime)
        positive(saved.service_count)
        if saved.last_service is None or saved.last_service > dt_util.utcnow():
            raise ValueError
        saved.history = [RECORD(row) for row in saved.history]
        if len({r["record_id"] for r in saved.history}) != len(saved.history):
            raise ValueError("Duplicate record")
        if saved.original is not None:
            saved.original = vol.Schema(
                {"cycles": cycle_reading, "seconds": positive, "date": timestamp},
                required=True,
            )(saved.original)
        tasks.append(saved)
    return state, tasks

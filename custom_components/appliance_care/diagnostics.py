"""Anonymous per-entry diagnostics for Appliance Care."""

from collections import Counter

from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN, __version__
from homeassistant.loader import async_get_loaded_integration

from .const import DETECTION_MODES, DOMAIN, STORAGE_VERSION


async def async_get_config_entry_diagnostics(hass, entry):
    """Report only operational metadata from a fixed allowlist."""
    coordinator = getattr(entry, "runtime_data", None)
    result = {
        "home_assistant_version": __version__,
        "integration_version": str(async_get_loaded_integration(hass, DOMAIN).version),
        "storage_version": STORAGE_VERSION,
        "entry_version": entry.version,
        "setup_state": entry.state.value,
        "configured_tasks": len(entry.subentries),
    }
    if coordinator is None or coordinator.data is None:
        return result

    source = coordinator.source_entity_id
    sample = hass.states.get(source) if source else None
    availability = "manual"
    if source:
        if sample is None:
            availability = "missing"
        elif sample.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
            availability = "unavailable"
        else:
            availability = "available"
    mode = coordinator.detection_mode
    data = coordinator.data
    result.update(
        {
            "detection_mode": mode if mode in DETECTION_MODES else "unknown",
            "source": availability,
            "cycle_in_progress": data.appliance.active_since is not None,
            "timers": coordinator.timer_status(),
            "task_statuses": dict(Counter(p.status for p in data.progress.values())),
            "reminders_enabled": bool(coordinator.reminders["enabled"]),
            "snoozed_tasks": sum(
                t.snooze_until is not None for t in data.tasks.values()
            ),
        }
    )
    return result

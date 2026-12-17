"""Storage migrations and portable version boundaries."""

from copy import deepcopy

import pytest
from custom_components.appliance_care.const import STORAGE_VERSION
from custom_components.appliance_care.storage import MaintenanceStore
from custom_components.appliance_care.transfer import unpack
from homeassistant.helpers.storage import Store

STAMP = "2025-01-02T00:00:00+00:00"


@pytest.mark.parametrize("name", ["washer", "dryer"])
async def test_migration(hass, name):
    """Both tasks survive an interrupted migration and two loads."""
    key = f"appliance_care.{name}"
    task = {
        "baseline_cycles": 10,
        "baseline_runtime": 3600,
        "last_service": STAMP,
        "service_count": 1,
        "token": "old",
        "snooze_until": STAMP,
        "history": [
            {
                "date": STAMP,
                "note": "Filter",
                "cost": 9,
                "currency": "EUR",
                "cycles": 10,
                "hours": 1,
                "part": None,
                "overdue": False,
            }
        ],
    }
    original = {
        "appliance": {"cycles": 20, "runtime": 7200},
        "reminders": {"hour": 9},
        "tasks": {"filter": task, "drum": deepcopy(task)},
    }
    legacy = Store(hass, 1, key)
    await legacy.async_save(original)
    target = MaintenanceStore(hass, STORAGE_VERSION, key, atomic_writes=True)
    converted = await target._async_migrate_func(1, 1, original)
    assert await legacy.async_load() == original
    assert await target.async_load() == converted
    assert await MaintenanceStore(hass, STORAGE_VERSION, key).async_load() == converted
    assert converted == {**original, "journal_slot": None}


async def test_invalid_input(hass):
    """Keep the old snapshot on invalid data and reject future exports."""
    key = "appliance_care.incomplete"
    legacy = Store(hass, 1, key)
    data = {"appliance": {}, "tasks": {}}
    await legacy.async_save(data)
    with pytest.raises(ValueError, match="Incomplete"):
        await MaintenanceStore(hass, STORAGE_VERSION, key).async_load()
    assert await legacy.async_load() == data
    with pytest.raises(ValueError, match="Unsupported"):
        unpack({"format": "appliance_care", "version": 999, "trackers": []}, "General")


@pytest.mark.parametrize("cycles", [-0.5, 1.5, True])
async def test_invalid_cycles(hass, cycles):
    """Do not silently truncate or convert corrupted cycle counts."""
    key = "appliance_care.invalid"
    legacy = Store(hass, 1, key)
    data = {"appliance": {"cycles": cycles, "runtime": 0}, "tasks": {}}
    await legacy.async_save(data)
    with pytest.raises(ValueError, match="cycle count"):
        await MaintenanceStore(hass, STORAGE_VERSION, key).async_load()
    assert await legacy.async_load() == data

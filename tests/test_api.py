"""Public service and dashboard behavior."""

import pytest
from custom_components.appliance_care.api import query
from custom_components.appliance_care.const import DOMAIN
from homeassistant.exceptions import ServiceValidationError


async def test_create_and_use_task(hass, manual_entry, setup_integration):
    """An automation can reference a task after a rename."""
    await setup_integration(manual_entry)
    await hass.services.async_call(
        DOMAIN,
        "create_task",
        {"entry_id": manual_entry.entry_id, "name": "Water filter", "limit_days": 30},
        blocking=True,
    )
    await hass.async_block_till_done()
    ref = "washing_machine_water_filter"
    for action, data in [
        ("update_task", {"name": "Filter"}),
        ("mark_serviced", {"cost": 4}),
        ("snooze", {}),
    ]:
        await hass.services.async_call(
            DOMAIN, action, {"task": ref, **data}, blocking=True
        )
        await hass.async_block_till_done()
    assert manual_entry.runtime_data.journal()["rows"][0]["task"] == "Filter"
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "mark_serviced", {"task": "missing"}, blocking=True
        )


async def test_bulk_create(hass, manual_entry, setup_integration):
    """Create two initial tasks with their device."""
    await setup_integration(manual_entry)
    entry_id = await query(
        hass,
        "create",
        {
            "config": {"name": "Office"},
            "tasks": [
                {"name": "Dust", "limit_days": 20},
                {"name": "Fan", "limit_hours": 70},
            ],
        },
    )
    await hass.async_block_till_done()
    assert len(hass.config_entries.async_get_entry(entry_id).subentries) == 2


async def test_restore_and_preview(hass, manual_entry, setup_integration):
    """Never overwrite the source appliance when restoring a backup."""
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    await c.async_add_cycles(19)
    await c.async_mark_serviced(next(iter(manual_entry.subentries)), part="A")
    doc = await query(hass, "export", {})
    request = {"document": doc, "selected": ["Restored"]}
    assert (await query(hass, "preview", request))[0]["duplicate"]
    doc["appliances"][0]["name"] = "Restored"
    assert await query(hass, "restore", request) == 1
    assert await query(hass, "restore", request) == 0
    restored = next(
        e.runtime_data
        for e in hass.config_entries.async_entries(DOMAIN)
        if e.title == "Restored"
    )
    assert restored.data.appliance.cycles == 19
    assert restored.journal()["rows"][0]["part"] == "A"


async def test_third_party_preview(hass, manual_entry, setup_integration):
    """Read the tracker registry envelope and reject invalid dates."""
    await setup_integration(manual_entry)
    obj = {
        "data": {
            "trackers": [
                {"title": "Filter", "lifespan_days": 20, "last_done": "2024-01-01"}
            ]
        }
    }
    result = await query(hass, "preview", {"document": obj})
    assert result == [{"name": "General", "count": 1, "duplicate": False}]


async def test_batch(hass, manual_entry, setup_integration):
    """Add two presets to the same entry and retain the original one."""
    await setup_integration(manual_entry)
    await query(
        hass,
        "batch",
        {
            "entry_id": manual_entry.entry_id,
            "tasks": [
                {"name": "Filter", "limit_days": 12},
                {"name": "Filter", "limit_hours": 10},
            ],
        },
    )
    await hass.async_block_till_done()
    assert len(manual_entry.runtime_data.data.tasks) == 3
    assert len({t.unique_id for t in manual_entry.subentries.values()}) == 3

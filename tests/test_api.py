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

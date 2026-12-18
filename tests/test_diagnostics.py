"""Exercise anonymous diagnostics with sensitive sample data."""

import json
from types import SimpleNamespace

from custom_components.appliance_care.diagnostics import (
    async_get_config_entry_diagnostics,
)


async def test_privacy(hass, detecting_entry, setup_integration, source_entity):
    """Never include user text, IDs, financial data, recipients or tokens."""
    await setup_integration(detecting_entry)
    c = detecting_entry.runtime_data
    key = next(iter(detecting_entry.subentries))
    await c.async_mark_serviced(
        key, note="private_note", part="private_part", cost=54321.87
    )
    await c.async_settings({"targets": ["private_phone"]})
    await c.async_set_cycles(30)
    token = c.data.tasks[key].token
    assert token
    report = await async_get_config_entry_diagnostics(hass, detecting_entry)
    assert report["source"] == "missing"
    assert report["task_statuses"] == {"overdue": 1}
    payload = json.dumps(report)
    for value in (
        source_entity,
        detecting_entry.title,
        detecting_entry.entry_id,
        key,
        c.task_title(key),
        token,
        "private_",
        "54321.87",
    ):
        assert value not in payload
    hass.states.async_set(source_entity, "450")
    await hass.async_block_till_done()
    report = await async_get_config_entry_diagnostics(hass, detecting_entry)
    assert report["source"] == "available"
    assert report["timers"]["runtime"]


async def test_incomplete_setup(hass, manual_entry, setup_integration):
    """Support unloaded entries without runtime state."""
    await setup_integration(manual_entry)
    entry = SimpleNamespace(state=manual_entry.state, version=1, subentries={})
    report = await async_get_config_entry_diagnostics(hass, entry)
    assert report["configured_tasks"] == 0
    assert "source" not in report

"""Public service and dashboard behavior."""

import pytest
from custom_components.appliance_care.api import query
from custom_components.appliance_care.const import DOMAIN
from homeassistant.core import Context
from homeassistant.exceptions import ServiceValidationError, Unauthorized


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


async def test_correct_record(hass, manual_entry, setup_integration):
    """Undo two same-day services without discarding subsequent usage."""
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    key = next(iter(manual_entry.subentries))
    await c.async_add_cycles(10)
    await c.async_mark_serviced(key, cost=20)
    await c.async_add_cycles(2)
    await c.async_mark_serviced(key)
    await c.async_add_cycles(3)
    a, b = c.data.tasks[key].history
    data = {"entry_id": manual_entry.entry_id, "subentry_id": key}
    await query(
        hass,
        "correct_record",
        {**data, "record_id": a["record_id"], "changes": {"cost": 10}},
    )
    assert c.statistics(7)[-1]["cost"] == 10
    assert c.data.progress[key].cycles_since == 3
    await hass.config_entries.async_reload(manual_entry.entry_id)
    for row, count in ((b, 5), (a, 15)):
        await query(
            hass,
            "correct_record",
            {**data, "record_id": row["record_id"], "remove": True},
        )
        assert manual_entry.runtime_data.data.progress[key].cycles_since == count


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


def test_pending_runtime():
    """Only confirmed hours should survive a transfer, exactly once."""
    from custom_components.appliance_care.transfer import parse_state

    stamp = "2025-01-01T10:00:00+00:00"
    item = {
        "state": {"active_since": stamp, "runtime": 36034, "cycle_runtime": 70},
        "tasks": [{"state": {"baseline_runtime": 36004, "last_service": stamp}}],
    }
    state, tasks = parse_state(item)
    assert state.runtime == 35964
    assert state.cycle_runtime == 0
    assert tasks[0].baseline_runtime == 35964
    again, _ = parse_state({"state": state.as_dict(), "tasks": []})
    assert again.runtime == 35964
    item["state"]["runtime"] = 20
    corrected, records = parse_state(item)
    assert corrected.runtime == 0
    assert records[0].baseline_runtime == 0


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


async def test_backups(hass, manual_entry, setup_integration, freezer):
    """Rotate only after successful verification."""
    from datetime import timedelta
    from unittest.mock import patch

    from custom_components.appliance_care.backups import KEY

    await setup_integration(manual_entry)
    b = hass.data[KEY]
    await query(hass, "backups", {"days": 1, "keep": 1})
    await b.tick(None)
    first = b.status["files"][0]["id"]
    freezer.tick(timedelta(days=2))
    with patch.object(b, "_file", side_effect=OSError("disk full")):
        await b.tick(None)
    assert b.status["failed"]
    assert (await b.read(first))["format"] == "appliance_care"
    await b.tick(None)
    assert b.status["files"][0]["id"] != first
    assert await b._file(first).async_load() is None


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


async def test_archive(hass, manual_entry, setup_integration):
    """Archive flags are independent and history remains accessible."""
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    key = next(iter(manual_entry.subentries))
    await c.async_mark_serviced(key, cost=2)
    await c.async_add_cycles(30)
    for target, flag in [(key, True), (None, True), (None, False)]:
        await query(
            hass,
            "archive",
            {"entry_id": manual_entry.entry_id, "key": target, "archived": flag},
        )
        assert not c.data.progress[key].is_overdue
    await hass.config_entries.async_reload(manual_entry.entry_id)
    c = manual_entry.runtime_data
    assert c.archived(key)
    assert c.journal()["total"] == 1
    assert (await query(hass, "export", {}))["appliances"][0]["tasks"][0]["state"][
        "archived"
    ]
    await c.async_archive(key, False)
    assert c.data.progress[key].is_overdue


async def test_templates(hass, manual_entry, setup_integration):
    """Reject duplicate names and private fields before modifying the library."""
    import voluptuous as vol

    await setup_integration(manual_entry)
    t = {"name": "Filter", "limit_cycles": 12}
    await query(hass, "templates", {"templates": [t]})
    with pytest.raises(ServiceValidationError):
        await query(hass, "templates", {"templates": [t]})
    with pytest.raises(vol.Invalid):
        await query(hass, "templates", {"templates": [{**t, "history": []}]})
    assert await query(hass, "templates", {}) == [t]
    assert await query(hass, "templates", {"remove": "Filter"}) == []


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


async def test_restore_keeps_available_ref(hass, manual_entry, setup_integration):
    """Restoring a renamed task retains its original automation handle."""
    await setup_integration(manual_entry)
    doc = await query(hass, "export", {})
    appliance = doc["appliances"][0]
    appliance["name"] = "Other"
    appliance["tasks"][0]["ref"] = "before_rename"
    await query(hass, "restore", {"document": doc, "selected": ["Other"]})
    await hass.services.async_call(
        DOMAIN, "mark_serviced", {"task": "before_rename"}, blocking=True
    )
    appliance["name"] = "Another"
    await query(hass, "restore", {"document": doc, "selected": ["Another"]})
    listing = await query(hass, "list", {})
    assert sum(t["ref"] == "before_rename" for e in listing for t in e["tasks"]) == 1


async def test_read_only_user(
    hass, manual_entry, setup_integration, hass_read_only_user
):
    """A read-only user cannot change tasks or reset progress."""
    await setup_integration(manual_entry)
    ref = next(iter(manual_entry.subentries))
    for action in ("delete_task", "mark_serviced", "snooze"):
        with pytest.raises(Unauthorized):
            await hass.services.async_call(
                DOMAIN,
                action,
                {"task": ref},
                blocking=True,
                context=Context(user_id=hass_read_only_user.id),
            )
    assert manual_entry.runtime_data.journal()["rows"] == []


async def test_restore_validates_all_first(hass, manual_entry, setup_integration):
    """A bad second device must not cause a partial restore."""
    await setup_integration(manual_entry)
    doc = await query(hass, "export", {})
    first = doc["appliances"][0]
    first["name"] = "First"
    doc["appliances"].append(
        {**first, "name": "Bad", "config": {"detection_mode": "state"}}
    )
    with pytest.raises(ServiceValidationError):
        await query(hass, "restore", {"document": doc, "selected": ["First", "Bad"]})
    assert len(await query(hass, "list", {})) == 1


async def test_import_does_not_fire_stale_due_event(
    hass, manual_entry, setup_integration
):
    """Do not announce overdue tasks before their real state is restored."""
    await setup_integration(manual_entry)
    doc = await query(hass, "export", {})
    appliance = doc["appliances"][0]
    appliance["name"] = "Restored"
    config = appliance["tasks"][0]["config"]
    config.update(limit_days=10, initial_date="2020-01-01")
    events = []
    hass.bus.async_listen("appliance_care_maintenance_due", events.append)
    await query(hass, "restore", {"document": doc, "selected": ["Restored"]})
    await hass.async_block_till_done()
    assert not events


async def test_incomplete_backup_rejected(hass, manual_entry, setup_integration):
    """A missing counter or history cannot be silently replaced with zero."""
    await setup_integration(manual_entry)
    doc = await query(hass, "export", {})
    item = doc["appliances"][0]
    item["name"] = "Broken"
    del item["tasks"][0]["state"]["history"]
    with pytest.raises(ValueError, match="Incomplete task state"):
        await query(hass, "restore", {"document": doc, "selected": ["Broken"]})
    assert len(await query(hass, "list", {})) == 1


async def test_comparisons(hass, manual_entry, setup_integration, freezer):
    """Clamp leap day and exclude other currencies from totals."""
    from datetime import date

    from homeassistant.util import dt as dt_util

    freezer.move_to(dt_util.as_utc(dt_util.start_of_local_day(date(2024, 2, 29))))
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    await c.async_add_cycles(2)
    key = next(iter(manual_entry.subentries))
    await c.async_mark_serviced(key, cost=10)
    c.data.tasks[key].history[0]["currency"] = "XXX"
    await query(hass, "create", {"config": {"name": "Second"}, "tasks": []})
    rows = await query(hass, "comparisons", {"period": "yearly"})
    assert len(rows) == 2
    current, old = next(r for r in rows if r["name"] == manual_entry.title)["periods"]
    assert current["cost"] == 0
    assert current["cycles"] == 2
    assert old["end"] == "2023-02-28"
    assert old["partial"]


async def test_general_group_identity(hass, manual_entry, setup_integration):
    """The group survives a rename, a reload and a portable backup."""
    await setup_integration(manual_entry)
    payload = {
        "general": True,
        "config": {"name": "Général"},
        "tasks": [{"name": "Filter", "limit_days": 10}],
    }
    group_id = await query(hass, "create", payload)
    group = hass.config_entries.async_get_entry(group_id)
    hass.config_entries.async_update_entry(group, title="Maison")
    await hass.async_block_till_done()
    listing = await query(hass, "list", {})
    assert [a["id"] for a in listing if a["general"]] == [group_id]

    # A stale English form must never create a second group.
    payload["config"]["name"] = "General"
    with pytest.raises(ServiceValidationError):
        await query(hass, "create", payload)
    doc = await query(hass, "export", {})
    item = next(a for a in doc["appliances"] if a["general"])
    item["name"] = "General"
    request = {"document": doc, "selected": ["General"]}
    assert await query(hass, "restore", request) == 0
    await hass.config_entries.async_remove(group_id)
    assert await query(hass, "restore", request) == 1
    listing = await query(hass, "list", {})
    assert [a["name"] for a in listing if a["general"]] == ["General"]


async def test_link_general_group(hass, manual_entry, setup_integration):
    """Explicit adoption keeps the original entry and its maintenance history."""
    await setup_integration(manual_entry)
    old_id = await query(
        hass,
        "create",
        {
            "config": {"name": "Général"},
            "tasks": [{"name": "Clean", "limit_days": 30}],
        },
    )
    old = hass.config_entries.async_get_entry(old_id)
    first = next(iter(old.subentries))
    await old.runtime_data.async_mark_serviced(first, note="Before")
    listing = await query(hass, "list", {})
    assert next(a for a in listing if a["id"] == old_id)["can_link_general"]
    request = {
        "general": True,
        "entry_id": old_id,
        "tasks": [{"name": "Filter", "limit_days": 5}],
    }
    assert await query(hass, "batch", request) == 1
    await hass.async_block_till_done()
    assert len(old.subentries) == 2
    assert old.runtime_data.journal()["rows"][0]["note"] == "Before"
    listing = await query(hass, "list", {})
    assert [a["id"] for a in listing if a["general"]] == [old_id]
    with pytest.raises(ServiceValidationError):
        await query(hass, "batch", request)
    assert len(old.subentries) == 2


async def test_unrelated_general_name(hass, detecting_entry, setup_integration):
    """An appliance named General cannot be silently repurposed."""
    await setup_integration(detecting_entry)
    hass.config_entries.async_update_entry(detecting_entry, title="General")
    await hass.async_block_till_done()
    task = {"name": "Clean", "limit_days": 10}
    with pytest.raises(ServiceValidationError):
        await query(
            hass,
            "batch",
            {"entry_id": detecting_entry.entry_id, "tasks": [task], "general": True},
        )
    group_id = await query(
        hass,
        "create",
        {"general": True, "config": {"name": "General"}, "tasks": [task]},
    )
    assert hass.config_entries.async_get_entry(group_id).title == "General (2)"
    assert len(detecting_entry.subentries) == 1


async def test_tracker_group_across_languages(hass, manual_entry, setup_integration):
    """A second registry import cannot bypass duplicate checks by changing locale."""
    await setup_integration(manual_entry)
    request = {
        "group": "Général",
        "document": {
            "trackers": [
                {"title": "Dust", "lifespan_days": 7, "last_done": "2024-01-01"}
            ]
        },
        "selected": ["Général"],
    }
    assert await query(hass, "restore", request) == 1
    request.update(group="General", selected=["General"])
    assert (await query(hass, "preview", request))[0]["duplicate"]
    assert await query(hass, "restore", request) == 0


async def test_invalid_undo_baseline(hass, manual_entry, setup_integration):
    """Reject imported baselines that would corrupt counters on undo."""
    import voluptuous as vol
    from custom_components.appliance_care.transfer import parse_state

    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    await c.async_mark_serviced(next(iter(manual_entry.subentries)))
    item = (await query(hass, "export", {}))["appliances"][0]
    original = item["tasks"][0]["state"]["original"]
    original["cycles"] = 1.5
    with pytest.raises(vol.Invalid):
        parse_state(item)
    original.update(cycles=1, date="2999-01-01T12:00:00+00:00")
    with pytest.raises(vol.Invalid):
        parse_state(item)


async def test_archive_validation(hass, manual_entry, setup_integration):
    """Do not hide tasks on an ambiguous archive flag or break pending reloads."""
    from custom_components.appliance_care.transfer import parse_state

    await setup_integration(manual_entry)
    item = (await query(hass, "export", {}))["appliances"][0]
    item["tasks"][0]["state"]["archived"] = "false"
    with pytest.raises(ValueError, match="archive flag"):
        parse_state(item)
    tasks = manual_entry.runtime_data.data.tasks
    key, task = tasks.popitem()
    try:
        assert not (await query(hass, "list", {}))[0]["tasks"][0]["archived"]
    finally:
        tasks[key] = task


async def test_interrupted_publication(hass, manual_entry, setup_integration, freezer):
    """Clean an unpublished file after a failed manifest write and restart."""
    from datetime import timedelta
    from unittest.mock import patch

    from custom_components.appliance_care.backups import KEY, Backups

    await setup_integration(manual_entry)
    b = hass.data[KEY]
    await b.configure(1, 2)
    await b.tick(None)
    first = b.status["files"][0]["id"]
    freezer.tick(timedelta(days=2))
    save = b._save

    async def fail_publish(status):
        if len(status["files"]) > 1:
            raise OSError("disk full")
        await save(status)

    with patch.object(b, "_save", side_effect=fail_publish):
        await b.tick(None)
    (staged,) = b.status["retired"]
    assert await b._file(staged).async_load()
    restarted = Backups(hass, b.entries)
    await restarted.load()
    await restarted.tick(None)
    assert await restarted._file(staged).async_load() is None
    assert (await restarted.read(first))["format"] == "appliance_care"


async def test_template_storage_failure(hass):
    """Prevent destructive empty replacements and false success on write failure."""
    from unittest.mock import patch

    from homeassistant.exceptions import HomeAssistantError
    from homeassistant.helpers.storage import Store

    t = {"name": "Filter", "limit_days": 30}
    await query(hass, "templates", {"templates": [t]})
    with pytest.raises(ServiceValidationError):
        await query(hass, "templates", {"replace": "Filter", "templates": []})
    with (
        patch.object(Store, "async_save"),
        pytest.raises(HomeAssistantError, match="write failed"),
    ):
        await query(hass, "templates", {"remove": "Filter"})
    assert await query(hass, "templates", {}) == [t]

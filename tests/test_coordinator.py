"""Tests for counter bookkeeping and automatic cycle detection."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime, timedelta

import pytest
from custom_components.appliance_care.const import (
    EVENT_CYCLE_COMPLETED,
    EVENT_MAINTENANCE_COMPLETED,
    EVENT_MAINTENANCE_DUE,
    SECONDS_PER_HOUR,
    STATUS_OVERDUE,
)
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)


async def _advance(hass: HomeAssistant, freezer: FrozenDateTimeFactory, seconds: int):
    """Move the clock forward and let scheduled callbacks run."""
    freezer.tick(timedelta(seconds=seconds))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def _coordinator(entry: MockConfigEntry):
    return entry.runtime_data


def _only_task(entry: MockConfigEntry) -> str:
    return next(iter(entry.subentries))


async def test_manual_increment(
    hass: HomeAssistant,
    manual_entry: MockConfigEntry,
    setup_integration: Callable[[MockConfigEntry], Awaitable[None]],
) -> None:
    """Pressing the button adds one cycle and moves the task forward."""
    await setup_integration(manual_entry)

    await hass.services.async_call(
        "button",
        "press",
        {"entity_id": "button.washing_machine_register_a_cycle"},
        blocking=True,
    )

    assert _coordinator(manual_entry).data.appliance.cycles == 1
    assert hass.states.get("sensor.washing_machine_cycles").state == "1"


async def test_task_falls_due_and_is_serviced(
    hass: HomeAssistant,
    manual_entry: MockConfigEntry,
    setup_integration: Callable[[MockConfigEntry], Awaitable[None]],
) -> None:
    """Reaching the limit raises the alert; servicing clears it."""
    await setup_integration(manual_entry)
    coordinator = _coordinator(manual_entry)
    subentry_id = _only_task(manual_entry)

    due_events = []
    hass.bus.async_listen(EVENT_MAINTENANCE_DUE, due_events.append)
    done_events = []
    hass.bus.async_listen(EVENT_MAINTENANCE_COMPLETED, done_events.append)

    await coordinator.async_set_cycles(30)
    await hass.async_block_till_done()

    assert coordinator.data.progress[subentry_id].status == STATUS_OVERDUE
    assert (
        hass.states.get("binary_sensor.washing_machine_maintenance_required").state
        == "on"
    )
    assert len(due_events) == 1

    await coordinator.async_mark_serviced(subentry_id, note="Vinegar cycle")
    await hass.async_block_till_done()

    progress = coordinator.data.progress[subentry_id]
    assert progress.status != STATUS_OVERDUE
    assert progress.cycles_since == 0
    assert progress.service_count == 1
    assert progress.last_note == "Vinegar cycle"
    assert len(done_events) == 1


async def test_due_notification_is_raised_once(
    hass: HomeAssistant,
    manual_entry: MockConfigEntry,
    setup_integration: Callable[[MockConfigEntry], Awaitable[None]],
) -> None:
    """A task that stays overdue does not re-notify on every refresh."""
    await setup_integration(manual_entry)
    coordinator = _coordinator(manual_entry)

    events = []
    hass.bus.async_listen(EVENT_MAINTENANCE_DUE, events.append)

    await coordinator.async_set_cycles(30)
    await coordinator.async_refresh()
    await coordinator.async_refresh()
    await hass.async_block_till_done()

    assert len(events) == 1


@pytest.mark.parametrize(("initial", "count"), [("450", 1), ("0", 0), ("unknown", 0)])
async def test_initial_reading(
    hass, detecting_entry, freezer, setup_integration, source_entity, initial, count
):
    """Count steady activity already present on setup exactly once."""
    hass.states.async_set(source_entity, initial)
    await setup_integration(detecting_entry)
    await _advance(hass, freezer, 400)
    await hass.config_entries.async_reload(detecting_entry.entry_id)
    await _advance(hass, freezer, 200)
    hass.states.async_set(source_entity, "0")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 200)
    state = detecting_entry.runtime_data.data.appliance
    assert state.cycles == count
    assert state.runtime == pytest.approx(count * 600, abs=1)


async def test_full_cycle_is_detected(
    hass: HomeAssistant,
    detecting_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    setup_integration: Callable[[MockConfigEntry], Awaitable[None]],
    source_entity: str,
) -> None:
    """A long run followed by the grace period counts exactly one cycle."""
    hass.states.async_set(source_entity, "0")
    await setup_integration(detecting_entry)
    coordinator = _coordinator(detecting_entry)

    events = []
    hass.bus.async_listen(EVENT_CYCLE_COMPLETED, events.append)

    hass.states.async_set(source_entity, "450")
    await hass.async_block_till_done()
    assert coordinator.data.appliance.active_since is not None

    await _advance(hass, freezer, 3600)

    hass.states.async_set(source_entity, "0")
    await hass.async_block_till_done()
    # Still within the grace period: the cycle is not closed yet.
    assert coordinator.data.appliance.cycles == 0

    await _advance(hass, freezer, 200)

    assert coordinator.data.appliance.cycles == 1
    assert coordinator.data.appliance.active_since is None
    assert coordinator.data.appliance.runtime == pytest.approx(3600, abs=90)
    assert len(events) == 1


@pytest.mark.parametrize("confirm", [True, False])
async def test_provisional_alert(
    hass, detecting_entry, freezer, setup_integration, source_entity, confirm
):
    """Wait for minimum active runtime before announcing an hours limit."""
    await setup_integration(detecting_entry)
    key = _only_task(detecting_entry)
    await hass.services.async_call(
        "appliance_care", "update_task", {"task": key, "limit_hours": 10}, blocking=True
    )
    await hass.async_block_till_done()
    c = detecting_entry.runtime_data
    await c.async_add_runtime_hours(9.99)
    events = []
    hass.bus.async_listen(EVENT_MAINTENANCE_DUE, events.append)
    hass.states.async_set(source_entity, "450")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 70)
    assert not c.data.progress[key].is_overdue
    assert not events
    await hass.config_entries.async_reload(detecting_entry.entry_id)
    c = detecting_entry.runtime_data
    if confirm:
        await _advance(hass, freezer, 250)
        assert c.data.progress[key].is_overdue
    hass.states.async_set(source_entity, "0")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 200)
    assert len(events) == int(confirm)
    assert c.data.progress[key].is_overdue == confirm


async def test_short_burst_is_ignored(
    hass: HomeAssistant,
    detecting_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    setup_integration: Callable[[MockConfigEntry], Awaitable[None]],
    source_entity: str,
) -> None:
    """Standby draw below the minimum duration counts no cycle and no runtime."""
    hass.states.async_set(source_entity, "0")
    await setup_integration(detecting_entry)
    coordinator = _coordinator(detecting_entry)

    hass.states.async_set(source_entity, "50")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 60)
    hass.states.async_set(source_entity, "0")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 200)

    assert coordinator.data.appliance.cycles == 0
    # The runtime credited to the discarded burst is rolled back.
    assert coordinator.data.appliance.runtime == 0


@pytest.mark.parametrize("minute", [48, 51])
async def test_local_stop_day(
    hass, detecting_entry, freezer, setup_integration, source_entity, minute
):
    """The grace period must not shift a finished cycle to another day."""
    from homeassistant.util import dt as dt_util

    freezer.move_to(
        dt_util.as_utc(
            dt_util.now().replace(hour=23, minute=minute, second=0, microsecond=0)
        )
    )
    await setup_integration(detecting_entry)
    hass.states.async_set(source_entity, "450")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 660)
    stop = dt_util.now().date().isoformat()
    hass.states.async_set(source_entity, "0")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 200)
    assert detecting_entry.runtime_data.data.appliance.daily == {stop: [1, 660]}


async def test_pause_does_not_split_a_cycle(
    hass: HomeAssistant,
    detecting_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    setup_integration: Callable[[MockConfigEntry], Awaitable[None]],
    source_entity: str,
) -> None:
    """A dip below the threshold shorter than the grace period stays one cycle."""
    hass.states.async_set(source_entity, "0")
    await setup_integration(detecting_entry)
    coordinator = _coordinator(detecting_entry)

    hass.states.async_set(source_entity, "450")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 1800)

    hass.states.async_set(source_entity, "2")  # soaking
    await hass.async_block_till_done()
    await _advance(hass, freezer, 60)
    hass.states.async_set(source_entity, "450")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 1800)

    hass.states.async_set(source_entity, "0")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 200)

    assert coordinator.data.appliance.cycles == 1
    # The 60 s pause is not credited as runtime.
    assert coordinator.data.appliance.runtime == pytest.approx(3600, abs=1)


async def test_source_health(
    hass, detecting_entry, setup_integration, source_entity, freezer
):
    """Warn on unreadable samples and clear after a stable valid value."""
    await setup_integration(detecting_entry)
    c = detecting_entry.runtime_data
    await c.async_settings({"source_timeout": 10})
    await _advance(hass, freezer, 300)
    assert not c.source_warning
    await _advance(hass, freezer, 320)
    await c.async_refresh()
    assert c.source_warning
    entity_id = "sensor.washing_machine_cycles"
    assert hass.states.get(entity_id).attributes["source_warning"]
    hass.states.async_set(source_entity, "0")
    await hass.async_block_till_done()
    assert not hass.states.get(entity_id).attributes["source_warning"]
    assert hass.states.get(entity_id).attributes["source_missing_since"] is None
    await _advance(hass, freezer, 900)
    assert not c.source_warning
    assert c.data.appliance.cycles == 0


async def test_unavailable_source_does_not_end_a_cycle(
    hass: HomeAssistant,
    detecting_entry: MockConfigEntry,
    freezer: FrozenDateTimeFactory,
    setup_integration: Callable[[MockConfigEntry], Awaitable[None]],
    source_entity: str,
) -> None:
    """A flaky sensor going unavailable must not cut a running cycle short."""
    hass.states.async_set(source_entity, "0")
    await setup_integration(detecting_entry)
    coordinator = _coordinator(detecting_entry)

    hass.states.async_set(source_entity, "450")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 600)

    hass.states.async_set(source_entity, "unavailable")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 600)

    assert coordinator.data.appliance.active_since is not None
    assert coordinator.data.appliance.cycles == 0


async def test_counters_survive_a_reload(
    hass: HomeAssistant,
    manual_entry: MockConfigEntry,
    setup_integration: Callable[[MockConfigEntry], Awaitable[None]],
) -> None:
    """Counters and service history are restored from storage."""
    await setup_integration(manual_entry)
    coordinator = _coordinator(manual_entry)
    subentry_id = _only_task(manual_entry)

    await coordinator.async_set_cycles(17)
    await coordinator.async_add_runtime_hours(5)
    await coordinator.async_mark_serviced(subentry_id, note="done")
    await hass.async_block_till_done()

    await hass.config_entries.async_reload(manual_entry.entry_id)
    await hass.async_block_till_done()

    restored = _coordinator(manual_entry)
    assert restored.data.appliance.cycles == 17
    assert restored.data.appliance.runtime == pytest.approx(5 * SECONDS_PER_HOUR)
    assert restored.data.tasks[subentry_id].service_count == 1
    assert restored.data.tasks[subentry_id].last_note == "done"


async def test_removing_a_task_drops_its_state(
    hass: HomeAssistant,
    manual_entry: MockConfigEntry,
    setup_integration: Callable[[MockConfigEntry], Awaitable[None]],
) -> None:
    """Deleting a subentry removes its bookkeeping and its entities."""
    await setup_integration(manual_entry)
    subentry_id = _only_task(manual_entry)
    assert hass.states.get("sensor.washing_machine_clean_the_drum") is not None

    hass.config_entries.async_remove_subentry(manual_entry, subentry_id)
    await hass.async_block_till_done()

    assert subentry_id not in _coordinator(manual_entry).data.tasks
    assert hass.states.get("sensor.washing_machine_clean_the_drum") is None


async def test_mark_serviced_accepts_a_naive_datetime(
    hass: HomeAssistant,
    manual_entry: MockConfigEntry,
    setup_integration: Callable[[MockConfigEntry], Awaitable[None]],
) -> None:
    """A `serviced_at` coming from a service call carries no timezone.

    Mixing it with the aware "now" used to raise inside the refresh, which took
    every entity of the appliance down with it.
    """
    await setup_integration(manual_entry)
    coordinator = _coordinator(manual_entry)
    subentry_id = _only_task(manual_entry)

    await coordinator.async_mark_serviced(
        subentry_id, serviced_at=datetime(2025, 1, 1, 8, 0, 0)
    )
    await hass.async_block_till_done()

    progress = coordinator.data.progress[subentry_id]
    assert progress.last_service is not None
    assert progress.last_service.tzinfo is not None
    assert (
        hass.states.get("sensor.washing_machine_clean_the_drum").state != "unavailable"
    )


async def test_restart_unknown_source(
    hass, detecting_entry, freezer, setup_integration, source_entity
):
    """Wait for a reliable sample and exclude the offline interval."""
    await setup_integration(detecting_entry)
    hass.states.async_set(source_entity, "50")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 180)
    hass.states.async_set(source_entity, "unavailable")
    await hass.async_block_till_done()
    await hass.config_entries.async_reload(detecting_entry.entry_id)
    await _advance(hass, freezer, 3600)
    hass.states.async_set(source_entity, "50")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 60)
    hass.states.async_set(source_entity, "0")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 200)
    state = detecting_entry.runtime_data.data.appliance
    assert (state.cycles, state.runtime) == (0, 0)


async def test_separate_journal(hass, manual_entry, setup_integration):
    """Frequent counter writes keep the last committed journal slot."""
    from unittest.mock import patch

    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    key = _only_task(manual_entry)
    await c.async_mark_serviced(key, note="Filter")
    snapshot = await c._store.async_load()
    slot = snapshot["journal_slot"]
    assert "history" not in snapshot["tasks"][key]
    await c.async_add_cycles(1)
    await c._async_save(immediate=True)
    assert (await c._store.async_load())["journal_slot"] == slot
    with (
        patch.object(type(c._store), "async_save", side_effect=OSError("interrupted")),
        pytest.raises(OSError, match="interrupted"),
    ):
        await c.async_mark_serviced(key, note="Interrupted")
    assert len((await c._journals[slot].async_load())[key]) == 1
    await hass.config_entries.async_reload(manual_entry.entry_id)
    assert manual_entry.runtime_data.journal()["total"] == 2


async def test_initial_state_saved(manual_entry, setup_integration):
    """Persist the calendar baseline even without any usage."""
    await setup_integration(manual_entry)
    coordinator = manual_entry.runtime_data
    saved = await coordinator._store.async_load()
    key = _only_task(manual_entry)
    assert (
        saved["tasks"][key]["last_service"]
        == coordinator.data.tasks[key].last_service.isoformat()
    )


async def test_out_of_order(hass, manual_entry, setup_integration):
    """Preserve the current baseline when filling a gap in history."""
    from homeassistant.util import dt as dt_util

    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    key = _only_task(manual_entry)
    last = dt_util.utcnow() - timedelta(days=1)
    await c.async_mark_serviced(key, serviced_at=last)
    await c.async_mark_serviced(key, serviced_at=last, note="latest")
    await c.async_add_cycles(10)
    await c.async_mark_serviced(key, serviced_at=last - timedelta(days=30), cost=42)
    await hass.config_entries.async_reload(manual_entry.entry_id)
    c = manual_entry.runtime_data
    p = c.data.progress[key]
    assert p.last_service == last
    assert p.cycles_since == 10
    assert p.last_note == "latest"
    assert p.service_count == 3
    assert sum(day["cost"] for day in c.statistics(40)) == 42


async def test_pages_after_write(manual_entry, setup_integration, freezer):
    """Equal dates have stable pages and new writes invalidate the index."""
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    key = _only_task(manual_entry)
    for i in range(3):
        await c.async_mark_serviced(key, note=str(i))
    assert c.journal(offset=2)["rows"][0]["note"] == "2"
    assert c.journal(offset=3)["rows"] == []
    freezer.tick(timedelta(seconds=1))
    await c.async_mark_serviced(key, note="Latest")
    assert c.journal()["rows"][0]["note"] == "Latest"
    assert c.journal("latest", offset=1) == {"total": 1, "rows": []}


async def test_history_filters_and_reload(hass, manual_entry, setup_integration):
    """Keep parts, prices and previous notes after a reload."""
    await setup_integration(manual_entry)
    coordinator = manual_entry.runtime_data
    key = _only_task(manual_entry)
    await coordinator.async_mark_serviced(
        key, part="Filter A", cost=19.5, note="replaced"
    )
    await coordinator.async_mark_serviced(key, note="cleaned")
    await hass.config_entries.async_reload(manual_entry.entry_id)
    coordinator = manual_entry.runtime_data
    assert coordinator.journal("FILTER")["rows"][0]["cost"] == 19.5
    assert coordinator.journal(limit=1)["total"] == 2
    assert len(coordinator.journal(offset=1)["rows"]) == 1


async def test_rates_shared(manual_entry, setup_integration, freezer):
    """Reuse one average across 100 consumers until usage or day changes."""
    from unittest.mock import patch

    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    freezer.tick(timedelta(days=10))
    with patch.object(c, "_compute_rates", wraps=c._compute_rates) as rates:
        for _ in range(100):
            c.usage_rates()
        assert rates.call_count == 1
        await c.async_add_cycles(11)
        assert c.usage_rates() == (22 / 18, 0)
        freezer.tick(timedelta(days=1))
        assert c.usage_rates() == (22 / 19, 0)
        assert rates.call_count == 3


async def test_daily_usage(manual_entry, setup_integration, freezer):
    """Project usage only after at least seven days of observations."""
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    await c.async_add_cycles(7)
    await c.async_add_runtime_hours(14)
    assert c.usage_rates() == (0, 0)
    await c.async_mark_serviced(_only_task(manual_entry), cost=10)
    freezer.tick(timedelta(days=6))
    assert c.usage_rates() == (1, 2)
    assert c.statistics(7)[0]["cost"] == 10
    assert len(c.statistics(365)) == 365


async def test_vacation(hass, manual_entry, setup_integration, freezer):
    """Continue usage and resume after the configured local date."""
    from homeassistant.util import dt as dt_util

    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    await c.async_settings(
        {"vacation_until": (dt_util.now().date() + timedelta(days=1)).isoformat()}
    )
    await c.async_add_cycles(30)
    key = _only_task(manual_entry)
    assert c.data.progress[key].is_overdue
    assert not c.data.tasks[key].token
    await hass.config_entries.async_reload(manual_entry.entry_id)
    c = manual_entry.runtime_data
    assert c.vacation_active
    freezer.tick(timedelta(days=2))
    await c.async_refresh()
    assert c.data.tasks[key].token


async def test_action_and_replay(hass, manual_entry, setup_integration, freezer):
    """Do not accept an obsolete Companion action."""
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    await c.async_add_cycles(30)
    key = _only_task(manual_entry)
    task = c.data.tasks[key]
    action = {"action": f"appliance_care_{task.token}_done"}
    await c.async_snooze(key)
    hass.bus.async_fire("mobile_app_notification_action", action)
    await hass.async_block_till_done()
    assert task.service_count == 0
    freezer.tick(timedelta(days=2))
    await c.async_refresh()
    action = {"action": f"appliance_care_{task.token}_done"}
    for _ in range(2):
        hass.bus.async_fire("mobile_app_notification_action", action)
    await hass.async_block_till_done()
    assert task.service_count == 1


@pytest.mark.parametrize(
    ("recent", "old", "expected"),
    [(2, 2, 2), (2, 0, 28 / 37), (0, 2, 46 / 37), (0, 0, 0)],
)
async def test_weighted_forecast(
    manual_entry, setup_integration, freezer, recent, old, expected
):
    """Recent and older weeks contribute equally for a steady routine."""
    from homeassistant.util import dt as dt_util

    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    freezer.tick(timedelta(days=30))
    today = dt_util.now().date()
    for i in range(30):
        amount = recent if i < 7 else old
        c.data.appliance.daily[(today - timedelta(days=i)).isoformat()] = [
            amount,
            amount * 3600,
        ]
    assert c.usage_rates() == pytest.approx((expected, expected))


async def test_usage_due_date_is_stable(hass, manual_entry, setup_integration, freezer):
    """The compact visibility window counts from the first overdue day."""
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    await c.async_add_cycles(30)
    key = _only_task(manual_entry)
    deadline = c.data.progress[key].usage_due
    assert deadline is not None
    freezer.tick(timedelta(days=7))
    await hass.config_entries.async_reload(manual_entry.entry_id)
    c = manual_entry.runtime_data
    assert c.data.progress[key].usage_due == deadline
    await c.async_mark_serviced(key)
    assert c.data.progress[key].usage_due is None


async def test_reload_credits_partial_minute(
    hass, detecting_entry, freezer, setup_integration, source_entity
):
    """Adding a task during a wash must not lose partial intervals."""
    await setup_integration(detecting_entry)
    hass.states.async_set(source_entity, "50")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 35)
    await hass.config_entries.async_reload(detecting_entry.entry_id)
    assert detecting_entry.runtime_data.data.appliance.runtime == 35


async def test_snooze_until(hass, manual_entry, setup_integration):
    """Persist a custom time and keep it when a past date is rejected."""
    from homeassistant.exceptions import ServiceValidationError
    from homeassistant.util import dt as dt_util

    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    await c.async_add_cycles(30)
    key = _only_task(manual_entry)
    until = dt_util.utcnow() + timedelta(hours=2)
    await hass.services.async_call(
        "appliance_care",
        "snooze",
        {"task": key, "until": until.isoformat()},
        blocking=True,
    )
    await hass.config_entries.async_reload(manual_entry.entry_id)
    c = manual_entry.runtime_data
    with pytest.raises(ServiceValidationError):
        await c.async_snooze(key, dt_util.utcnow() - timedelta(hours=1))
    assert c.data.tasks[key].snooze_until == until
    await c.async_mark_serviced(key)
    assert c.data.tasks[key].snooze_until is None


async def test_snooze_before_due(hass, manual_entry, setup_integration, freezer):
    """Manual snooze survives disabled prealerts and crossing the limit."""
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    await c.async_set_cycles(27)
    key = _only_task(manual_entry)
    await c.async_snooze(key)
    await c.async_set_cycles(30)
    task = c.data.tasks[key]
    assert task.snooze_until
    assert not task.token
    freezer.tick(timedelta(days=2))
    await c.async_refresh()
    assert task.token
    assert task.snooze_until is None


async def test_digest(hass, manual_entry, setup_integration):
    """Deduplicate per destination across a reload."""
    from custom_components.appliance_care.reminders import send_digests

    calls = []

    async def receive(call):
        calls.append(call.data["message"])

    hass.services.async_register("notify", "phone", receive)
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    await c.async_settings({"frequency": "daily", "targets": ["phone"], "hour": 0})
    await c.async_add_cycles(30)
    assert not calls
    from homeassistant.util import dt as dt_util

    await c.async_settings(
        {"vacation_until": (dt_util.now().date() + timedelta(days=1)).isoformat()}
    )
    await send_digests(hass, [manual_entry])
    assert not calls
    await c.async_settings({"vacation_until": None})
    await send_digests(hass, [manual_entry])
    await hass.config_entries.async_reload(manual_entry.entry_id)
    await send_digests(hass, [manual_entry])
    assert len(calls) == 1
    assert "Clean the drum" in calls[0]


async def test_late_notification_target(hass, manual_entry, setup_integration):
    """Retry a missing phone without notifying a working phone twice."""
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    calls = []

    async def receive(call):
        calls.append(call.service)

    hass.services.async_register("notify", "first", receive)
    c.reminders["targets"] = ["first", "second"]
    await c.async_set_cycles(30)
    assert calls == ["first"]
    await hass.config_entries.async_reload(manual_entry.entry_id)
    hass.services.async_register("notify", "second", receive)
    await manual_entry.runtime_data.async_refresh()
    await manual_entry.runtime_data.async_refresh()
    assert calls == ["first", "second"]


async def test_read_only_mobile_event(
    hass, manual_entry, setup_integration, hass_read_only_user
):
    """A Companion action cannot bypass task sensor permissions."""
    from homeassistant.core import Context

    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    await c.async_set_cycles(30)
    task = c.data.tasks[_only_task(manual_entry)]
    hass.bus.async_fire(
        "mobile_app_notification_action",
        {"action": f"appliance_care_{task.token}_done"},
        context=Context(user_id=hass_read_only_user.id),
    )
    await hass.async_block_till_done()
    assert task.service_count == 0


async def test_manual_early_reminder_keeps_actions(
    manual_entry, setup_integration, freezer
):
    """An explicit reminder stays usable until acknowledged or superseded."""
    await setup_integration(manual_entry)
    coordinator = manual_entry.runtime_data
    await coordinator.async_set_cycles(27)
    key = _only_task(manual_entry)
    await coordinator.async_snooze(key)
    freezer.tick(timedelta(days=2))
    await coordinator.async_refresh()
    token = coordinator.data.tasks[key].token
    assert token
    await coordinator.async_refresh()
    assert coordinator.data.tasks[key].token == token


async def test_machine_counter(hass, manual_entry, setup_integration, source_entity):
    """Use a separate baseline per task and recover gaps exactly once."""
    from custom_components.appliance_care.api import query
    from homeassistant.exceptions import ServiceValidationError

    await setup_integration(manual_entry)
    eid = manual_entry.entry_id
    await query(
        hass,
        "batch",
        {"entry_id": eid, "tasks": [{"name": "Filter", "limit_cycles": 10}]},
    )
    await hass.async_block_till_done()
    config = {"detection_mode": "counter", "source_entity": source_entity}
    hass.config_entries.async_update_entry(manual_entry, options=config)
    await hass.async_block_till_done()

    async def sample(value):
        hass.states.async_set(source_entity, str(value))
        await hass.async_block_till_done()

    c = manual_entry.runtime_data
    drum, flt = manual_entry.subentries
    for v in ("unknown", "-1", "1.5", "nan", 1250):
        await sample(v)
    assert c.data.appliance.cycles == 0
    assert c.data.appliance.counter_reading == 1250
    for v in (1257, "unavailable", "unknown", "bad", 1257):
        await sample(v)
        counter = hass.states.get("sensor.washing_machine_cycles")
        assert counter.attributes["counter_reading"] == (1257 if v == 1257 else None)
        assert c.data.appliance.counter_reading == 1257
    assert c.data.progress[flt].cycles_since == 7
    await c.async_mark_serviced(flt)
    await hass.config_entries.async_reload(eid)
    c = manual_entry.runtime_data
    await sample(1260)
    assert c.data.progress[flt].cycles_since == 3
    assert c.data.progress[drum].cycles_since == 10
    assert c.statistics(7)[-1]["cycles"] == 10
    with pytest.raises(ServiceValidationError):
        await c.async_add_cycles()
    backup = await query(hass, "export", {})
    await sample(1)
    await sample(1261)
    assert c.data.appliance.counter_reset
    assert c.data.appliance.cycles == 10
    for options in ({"detection_mode": "none"}, config):
        hass.config_entries.async_update_entry(manual_entry, options=options)
        await hass.async_block_till_done()
    assert manual_entry.runtime_data.data.appliance.counter_reading == 1261
    assert manual_entry.runtime_data.data.progress[flt].cycles_since == 3
    backup["appliances"][0]["name"] = "Copy"
    await query(hass, "restore", {"document": backup, "selected": ["Copy"]})
    copy = hass.config_entries.async_entries("appliance_care")[-1].runtime_data
    assert sorted(p.cycles_since for p in copy.data.progress.values()) == [4, 11]


async def test_cached_calendar_live_hours(
    hass, detecting_entry, setup_integration, source_entity, freezer
):
    """Reuse the date calculation but keep published usage up to date."""
    await setup_integration(detecting_entry)
    key = _only_task(detecting_entry)
    await hass.services.async_call(
        "appliance_care",
        "update_task",
        {"task": key, "limit_cycles": 0, "limit_days": 90},
        blocking=True,
    )
    await hass.async_block_till_done()
    hass.states.async_set(source_entity, "450")
    await hass.async_block_till_done()
    await _advance(hass, freezer, 180)
    assert detecting_entry.runtime_data.data.progress[key].hours_since == 0.05


@pytest.mark.parametrize("version", [1, 2])
async def test_inline_storage(hass, manual_entry, setup_integration, version):
    """Only switch to a new storage version with a complete journal."""
    from homeassistant.helpers.storage import Store
    from homeassistant.util import dt as dt_util

    key = _only_task(manual_entry)
    store = Store(hass, version, f"appliance_care.{manual_entry.entry_id}")
    record = {
        "date": dt_util.utcnow().isoformat(),
        "note": "legacy",
        "cycles": 9,
        "hours": 0,
        "currency": "EUR",
        "part": None,
        "cost": 0,
        "overdue": False,
    }
    await store.async_save(
        {
            "appliance": {"cycles": 9, "runtime": 0},
            "tasks": {
                key: {
                    "history": [record],
                    "baseline_cycles": 9,
                    "baseline_runtime": 0,
                    "last_service": record["date"],
                    "service_count": 1,
                }
            },
        }
    )
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    snapshot = await c._store.async_load()
    assert c._store.version > version
    assert snapshot["appliance"]["cycles"] == 9
    migrated = {**record, "record_id": "legacy_0"}
    assert (await c._journals[snapshot["journal_slot"]].async_load())[key] == [migrated]
    await hass.config_entries.async_reload(manual_entry.entry_id)
    assert manual_entry.runtime_data.data.tasks[key].history == [migrated]
    if version == 1:
        await store.async_save(snapshot)
        from custom_components.appliance_care.storage import MaintenanceStore

        assert await MaintenanceStore(hass, 3, store.key).async_load() == snapshot


async def test_backdated_active_reference(manual_entry, setup_integration):
    """Deleting the active legacy reading restores the remaining meters."""
    from homeassistant.util import dt as dt_util

    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    key = _only_task(manual_entry)
    await c.async_add_cycles(5)
    await c.async_mark_serviced(key, note="recent")
    await c.async_add_cycles(2)
    await c.async_mark_serviced(
        key, note="older", serviced_at=dt_util.utcnow() - timedelta(days=1)
    )
    task = c.data.tasks[key]
    first, older = task.history
    # Simulate the active reference persisted before backdating was fixed.
    task.last_service = datetime.fromisoformat(older["date"])
    task.last_note = older["note"]
    task.baseline_cycles = older["cycles"]
    assert c.journal()["total"] == 2
    await c.async_correct_record(key, first["record_id"], {"cost": 3})
    assert task.last_note == "older"
    await c.async_correct_record(key, older["record_id"], None)
    assert task.last_note == "recent"
    assert c.journal()["total"] == 1
    assert c.data.progress[key].cycles_since == 2


async def test_empty_digest_slot(hass, manual_entry, setup_integration, freezer):
    """Tasks that become due after the scheduled report wait until tomorrow."""
    from custom_components.appliance_care.reminders import send_digests

    calls = []

    async def receive(call):
        calls.append(call.data["message"])

    hass.services.async_register("notify", "phone", receive)
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    await c.async_settings({"frequency": "daily", "targets": ["phone"], "hour": 0})
    await send_digests(hass, [manual_entry])
    await c.async_add_cycles(30)
    await send_digests(hass, [manual_entry])
    assert not calls
    freezer.tick(timedelta(days=1, hours=1))
    await send_digests(hass, [manual_entry])
    assert len(calls) == 1


@pytest.mark.parametrize("cancel", [True, False])
async def test_vacation_before_delivery_hour(
    manual_entry, setup_integration, freezer, cancel
):
    """Retain the resumption marker while still inside quiet hours."""
    from homeassistant.util import dt as dt_util

    freezer.move_to("2026-03-10 01:00:00+00:00")
    await setup_integration(manual_entry)
    c = manual_entry.runtime_data
    await c.async_settings(
        {
            "hour": 22,
            "vacation_until": (dt_util.now().date() + timedelta(days=1)).isoformat(),
        }
    )
    await c.async_add_cycles(30)
    if cancel:
        await c.async_settings({"vacation_until": None})
    else:
        freezer.tick(timedelta(days=1))
        await c.async_refresh()
    assert not c.vacation_active
    assert c.reminders["vacation_until"]
    assert not c.data.tasks[_only_task(manual_entry)].token
    await c.async_settings({"hour": 0})
    assert c.data.tasks[_only_task(manual_entry)].token
    await c.async_refresh()
    assert c.reminders["vacation_until"] is None

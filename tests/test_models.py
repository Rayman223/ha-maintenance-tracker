"""Unit tests for the progress computation."""

from __future__ import annotations

from datetime import timedelta

import pytest
from custom_components.appliance_care.const import (
    CONF_LIMIT_CYCLES,
    CONF_LIMIT_DAYS,
    CONF_LIMIT_HOURS,
    CONF_WARN_RATIO,
    SECONDS_PER_HOUR,
    STATUS_DUE_SOON,
    STATUS_OK,
    STATUS_OVERDUE,
)
from custom_components.appliance_care.models import (
    ApplianceState,
    TaskLimits,
    TaskState,
    compute_progress,
)
from homeassistant.util import dt as dt_util

NOW = dt_util.utcnow()


def _progress(appliance: ApplianceState, task: TaskState, **limits_data):
    limits = TaskLimits.from_subentry({CONF_WARN_RATIO: 90, **limits_data})
    return compute_progress(appliance, task, limits, NOW)


@pytest.mark.parametrize(
    ("cycles", "expected"),
    [(0, STATUS_OK), (26, STATUS_OK), (27, STATUS_DUE_SOON), (30, STATUS_OVERDUE)],
)
def test_cycle_limit_thresholds(cycles: int, expected: str) -> None:
    """The 90 % warning and the limit itself land on the right cycle."""
    progress = _progress(
        ApplianceState(cycles=cycles), TaskState(), **{CONF_LIMIT_CYCLES: 30}
    )
    assert progress.status == expected


def test_progress_counts_from_the_baseline() -> None:
    """A serviced task measures from the totals it was last serviced at."""
    progress = _progress(
        ApplianceState(cycles=100),
        TaskState(baseline_cycles=90),
        **{CONF_LIMIT_CYCLES: 30},
    )
    assert progress.cycles_since == 10
    assert progress.remaining_cycles == 20
    assert progress.status == STATUS_OK


def test_nearest_limit_wins() -> None:
    """The task is driven by whichever limit is closest to being reached."""
    progress = _progress(
        ApplianceState(cycles=3, runtime=95 * SECONDS_PER_HOUR),
        TaskState(last_service=NOW - timedelta(days=1)),
        **{CONF_LIMIT_CYCLES: 100, CONF_LIMIT_HOURS: 100, CONF_LIMIT_DAYS: 365},
    )
    assert progress.status == STATUS_DUE_SOON
    assert progress.ratio == pytest.approx(0.95)


def test_calendar_limit_alone() -> None:
    """A task can fall due purely on elapsed days."""
    progress = _progress(
        ApplianceState(),
        TaskState(last_service=NOW - timedelta(days=200)),
        **{CONF_LIMIT_DAYS: 180},
    )
    assert progress.status == STATUS_OVERDUE
    assert progress.remaining_days == pytest.approx(-20, abs=0.1)


def test_task_without_limits_never_falls_due() -> None:
    """A task with no threshold stays OK, and reports a zero ratio."""
    progress = _progress(ApplianceState(cycles=10_000), TaskState())
    assert progress.status == STATUS_OK
    assert progress.ratio == 0
    assert progress.remaining_cycles is None


def test_zero_limits_are_treated_as_unset() -> None:
    """The config flow writes 0 for "not tracked"; it must not divide by zero."""
    limits = TaskLimits.from_subentry(
        {CONF_LIMIT_CYCLES: 0, CONF_LIMIT_HOURS: 0.0, CONF_LIMIT_DAYS: 0}
    )
    assert limits.is_empty
    assert limits.cycles is None


def test_counters_never_go_negative() -> None:
    """Lowering the totals below a baseline must not produce negative progress."""
    progress = _progress(
        ApplianceState(cycles=5, runtime=0),
        TaskState(baseline_cycles=50, baseline_runtime=10 * SECONDS_PER_HOUR),
        **{CONF_LIMIT_CYCLES: 30},
    )
    assert progress.cycles_since == 0
    assert progress.hours_since == 0


def test_round_trip_through_storage() -> None:
    """State survives serialisation without losing precision or timestamps."""
    original = ApplianceState(
        cycles=42, runtime=1234.5, active_since=NOW, last_tick=NOW, cycle_runtime=60.0
    )
    assert ApplianceState.from_dict(original.as_dict()) == original

    task = TaskState(
        baseline_cycles=10,
        baseline_runtime=99.5,
        last_service=NOW,
        service_count=3,
        last_note="filter",
        notified=True,
    )
    assert TaskState.from_dict(task.as_dict()) == task


def test_forecast_chooses_nearest_deadline():
    """Prefer a known date if usage is insufficient."""
    from datetime import UTC, datetime, timedelta

    from custom_components.appliance_care.models import next_due

    now = datetime(2026, 1, 1, tzinfo=UTC)
    progress = compute_progress(
        ApplianceState(),
        TaskState(last_service=now),
        TaskLimits(cycles=10, days=30),
        now,
    )
    assert next_due(progress, (0, 0), now) == (now + timedelta(days=30), False)
    assert next_due(progress, (2, 0), now) == (now + timedelta(days=5), True)


async def test_local_calendar_fall_back(hass):
    """A one-day task stays on Monday when Sunday lasts 25 hours."""
    from datetime import UTC, datetime
    from zoneinfo import ZoneInfo

    from custom_components.appliance_care.models import next_due

    zone = ZoneInfo("Europe/Brussels")
    await hass.config.async_set_time_zone("Europe/Brussels")
    start = datetime(2026, 10, 25, tzinfo=zone).astimezone(UTC)
    now = start + timedelta(days=1)
    task = TaskState(last_service=start)
    limits = TaskLimits(days=1)
    progress = compute_progress(ApplianceState(), task, limits, now)
    assert not progress.is_overdue
    expected = now + timedelta(hours=1)
    assert next_due(progress, (0, 0), now) == (expected, False)
    assert compute_progress(ApplianceState(), task, limits, expected).is_overdue


async def test_task_does_not_reopen_during_repeated_hour(hass):
    """The second 02:15 must stay overdue after the first 02:30 deadline."""
    from datetime import UTC, datetime
    from zoneinfo import ZoneInfo

    zone = ZoneInfo("Europe/Brussels")
    await hass.config.async_set_time_zone("Europe/Brussels")
    start = datetime(2026, 10, 24, 2, 30, tzinfo=zone).astimezone(UTC)
    now = datetime(2026, 10, 25, 2, 15, tzinfo=zone, fold=1).astimezone(UTC)
    assert compute_progress(
        ApplianceState(), TaskState(last_service=start), TaskLimits(days=1), now
    ).is_overdue


def test_independent_rules():
    """Use the same rules without a running Home Assistant event loop."""
    from types import SimpleNamespace

    from custom_components.appliance_care.detection import is_active
    from custom_components.appliance_care.interventions import record_service
    from custom_components.appliance_care.models import ApplianceState, TaskState
    from custom_components.appliance_care.statistics import usage_rates
    from homeassistant.util import dt as dt_util

    assert is_active(
        SimpleNamespace(state="on"),
        {"detection_mode": "state", "active_states": ["on"]},
    )
    appliance = ApplianceState(cycles=9)
    task = TaskState()
    record_service(task, appliance, dt_util.utcnow(), None, None, 5, "EUR", False)
    assert task.baseline_cycles == 9
    assert appliance.cycles == 9
    assert usage_rates(appliance, dt_util.now().date()) == (0, 0)

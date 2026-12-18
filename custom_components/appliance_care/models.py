"""Data model for the Appliance Care integration.

Counters are stored once per appliance, as lifetime totals, and every
maintenance task records the totals it was last serviced at. A task's progress
is then always ``total - baseline``, which keeps a single writer per counter and
makes "mark as serviced" a baseline update rather than a destructive reset.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any, Self

from homeassistant.util import dt as dt_util

from .const import (
    CONF_LIMIT_CYCLES,
    CONF_LIMIT_DAYS,
    CONF_LIMIT_HOURS,
    CONF_NOTIFY,
    CONF_WARN_RATIO,
    DEFAULT_NOTIFY,
    DEFAULT_WARN_RATIO,
    SECONDS_PER_HOUR,
    STATUS_DUE_SOON,
    STATUS_OK,
    STATUS_OVERDUE,
)


def _parse_dt(value: Any) -> datetime | None:
    """Parse a stored ISO timestamp, tolerating missing or corrupt values.

    The result is always timezone aware: a naive value written by an older
    build would otherwise poison every later comparison against "now".
    """
    if not value:
        return None
    parsed = dt_util.parse_datetime(value)
    return dt_util.as_utc(parsed) if parsed else None


def _dump_dt(value: datetime | None) -> str | None:
    """Serialise a timestamp for storage."""
    return value.isoformat() if value else None


@dataclass
class ApplianceState:
    """Persisted lifetime counters and in-flight cycle bookkeeping."""

    archived: bool = False
    counter_source: str | None = None
    counter_reading: int | None = None
    counter_reset: bool = False
    cycles: int = 0
    runtime: float = 0.0
    """Cumulated runtime, in seconds."""

    active_since: datetime | None = None
    """Start of the cycle currently in progress, if any."""

    last_tick: datetime | None = None
    """Last instant runtime was accounted for; end of cycle on restart."""

    daily: dict[str, list[float]] = field(default_factory=dict)
    retained_since: str = field(
        default_factory=lambda: dt_util.now().date().isoformat()
    )
    tracking_since: str = field(
        default_factory=lambda: dt_util.now().date().isoformat()
    )
    cycle_runtime: float = 0.0
    """Runtime credited to the in-flight cycle, rolled back if it is discarded."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Restore from storage."""
        return cls(
            archived=bool(data.get("archived", False)),
            counter_source=data.get("counter_source"),
            counter_reading=data.get("counter_reading"),
            counter_reset=data.get("counter_reset", False),
            daily=dict(data.get("daily", {})),
            retained_since=data.get("retained_since")
            or (dt_util.now().date() - timedelta(days=365)).isoformat(),
            tracking_since=data.get("tracking_since")
            or dt_util.now().date().isoformat(),
            cycles=int(data.get("cycles", 0)),
            runtime=float(data.get("runtime", 0.0)),
            active_since=_parse_dt(data.get("active_since")),
            last_tick=_parse_dt(data.get("last_tick")),
            cycle_runtime=float(data.get("cycle_runtime", 0.0)),
        )

    def as_dict(self) -> dict[str, Any]:
        """Serialise for storage."""
        return {
            "archived": self.archived,
            "counter_source": self.counter_source,
            "counter_reading": self.counter_reading,
            "counter_reset": self.counter_reset,
            "daily": self.daily,
            "retained_since": self.retained_since,
            "tracking_since": self.tracking_since,
            "cycles": self.cycles,
            "runtime": self.runtime,
            "active_since": _dump_dt(self.active_since),
            "last_tick": _dump_dt(self.last_tick),
            "cycle_runtime": self.cycle_runtime,
        }


@dataclass
class TaskState:
    """Persisted per-task bookkeeping, keyed by subentry id."""

    archived: bool = False
    baseline_cycles: int = 0
    baseline_runtime: float = 0.0
    last_service: datetime | None = None
    service_count: int = 0
    last_note: str | None = None
    original: dict[str, Any] | None = None
    history: list[dict[str, Any]] = field(default_factory=list)
    usage_due: datetime | None = None
    sent_targets: set[str] = field(default_factory=set)
    alert: str = ""
    snooze_until: datetime | None = None
    token: str = ""
    notified: bool = False
    """Whether the current overdue period already produced a notification."""

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        """Restore from storage."""
        return cls(
            archived=bool(data.get("archived", False)),
            baseline_cycles=int(data.get("baseline_cycles", 0)),
            baseline_runtime=float(data.get("baseline_runtime", 0.0)),
            last_service=_parse_dt(data.get("last_service")),
            service_count=int(data.get("service_count", 0)),
            last_note=data.get("last_note"),
            original=data.get("original"),
            history=[
                {"record_id": f"legacy_{i}", **row}
                for i, row in enumerate(data.get("history", []))
            ],
            usage_due=_parse_dt(data.get("usage_due")),
            sent_targets=set(data.get("sent_targets", [])),
            alert=data.get("alert", "overdue" if data.get("notified") else ""),
            snooze_until=_parse_dt(data.get("snooze_until")),
            token=data.get("token", ""),
            notified=bool(data.get("notified", False)),
        )

    def as_dict(self, *, include_history: bool = True) -> dict[str, Any]:
        """Serialise for storage or portable backups."""
        return {
            "archived": self.archived,
            "baseline_cycles": self.baseline_cycles,
            "baseline_runtime": self.baseline_runtime,
            "last_service": _dump_dt(self.last_service),
            "service_count": self.service_count,
            "last_note": self.last_note,
            "original": self.original,
            **({"history": list(self.history)} if include_history else {}),
            "usage_due": _dump_dt(self.usage_due),
            "sent_targets": sorted(self.sent_targets),
            "alert": self.alert,
            "snooze_until": _dump_dt(self.snooze_until),
            "token": self.token,
            "notified": self.notified,
        }


@dataclass(frozen=True, slots=True)
class TaskLimits:
    """The thresholds configured for a task, as read from its subentry."""

    cycles: int | None = None
    hours: float | None = None
    days: int | None = None
    warn_ratio: float = DEFAULT_WARN_RATIO / 100
    warn_days: int | None = None
    notify: bool = DEFAULT_NOTIFY

    @classmethod
    def from_subentry(cls, data: dict[str, Any]) -> Self:
        """Build limits from stored subentry data.

        A limit that is absent, ``None`` or ``0`` means "not tracked", which is
        how the config flow represents an omitted field.
        """
        cycles = data.get(CONF_LIMIT_CYCLES)
        hours = data.get(CONF_LIMIT_HOURS)
        days = data.get(CONF_LIMIT_DAYS)
        return cls(
            cycles=int(cycles) if cycles else None,
            hours=float(hours) if hours else None,
            days=int(days) if days else None,
            warn_ratio=float(data.get(CONF_WARN_RATIO, DEFAULT_WARN_RATIO)) / 100,
            warn_days=data.get("warn_days"),
            notify=bool(data.get(CONF_NOTIFY, DEFAULT_NOTIFY)),
        )

    @property
    def is_empty(self) -> bool:
        """Return True when no threshold at all is configured."""
        return self.cycles is None and self.hours is None and self.days is None


@dataclass(frozen=True, slots=True)
class TaskProgress:
    """Computed view of a task, refreshed by the coordinator."""

    status: str
    ratio: float
    """Progress towards the nearest limit, 0.0 to 1.0+ (unclamped past 1.0)."""

    cycles_since: int
    hours_since: float
    days_since: float | None
    limits: TaskLimits
    last_service: datetime | None
    service_count: int
    last_note: str | None
    usage_due: datetime | None

    @property
    def is_overdue(self) -> bool:
        """Return True when at least one limit has been reached."""
        return self.status == STATUS_OVERDUE

    @property
    def remaining_cycles(self) -> int | None:
        """Cycles left before the limit, negative once exceeded."""
        if self.limits.cycles is None:
            return None
        return self.limits.cycles - self.cycles_since

    @property
    def remaining_hours(self) -> float | None:
        """Runtime hours left before the limit, negative once exceeded."""
        if self.limits.hours is None:
            return None
        return round(self.limits.hours - self.hours_since, 2)

    @property
    def remaining_days(self) -> float | None:
        """Days left before the limit, negative once exceeded."""
        if self.limits.days is None or self.days_since is None:
            return None
        return round(self.limits.days - self.days_since, 1)


def compute_progress(
    appliance: ApplianceState,
    task: TaskState,
    limits: TaskLimits,
    now: datetime,
) -> TaskProgress:
    """Derive a task's progress and status from the appliance counters."""
    cycles_since = max(appliance.cycles - task.baseline_cycles, 0)
    hours_since = max(appliance.runtime - task.baseline_runtime, 0.0) / SECONDS_PER_HOUR

    days_since: float | None = None
    if task.last_service is not None:
        # Measure a local calendar day between successive anniversaries.
        # Using UTC within that day avoids going backwards in a repeated hour.
        start = dt_util.as_local(task.last_service)
        days = max(0, (dt_util.as_local(now).date() - start.date()).days)
        current = dt_util.as_utc(start + timedelta(days=days))
        if days and current > now:
            days -= 1
            current = dt_util.as_utc(start + timedelta(days=days))
        following = dt_util.as_utc(start + timedelta(days=days + 1))
        days_since = max(0.0, days + (now - current) / (following - current))

    ratios: list[float] = []
    if limits.cycles:
        ratios.append(cycles_since / limits.cycles)
    if limits.hours:
        ratios.append(hours_since / limits.hours)
    if limits.days and days_since is not None:
        ratios.append(days_since / limits.days)

    usage_due = None
    if (limits.cycles and cycles_since >= limits.cycles) or (
        limits.hours and hours_since >= limits.hours
    ):
        usage_due = task.usage_due or now

    # The task is driven by whichever limit is closest to being reached.
    ratio = max(ratios) if ratios else 0.0

    if ratio >= 1:
        status = STATUS_OVERDUE
    elif (
        limits.warn_days is not None
        and limits.days
        and days_since is not None
        and limits.days - days_since <= limits.warn_days
    ) or (
        ratios
        and ratio >= limits.warn_ratio
        and (
            limits.warn_days is None
            or any(x >= limits.warn_ratio for x in ratios[:-1] if limits.days)
            or not limits.days
        )
    ):
        status = STATUS_DUE_SOON
    else:
        status = STATUS_OK

    return TaskProgress(
        status=status,
        ratio=ratio,
        cycles_since=cycles_since,
        hours_since=round(hours_since, 3),
        days_since=round(days_since, 3) if days_since is not None else None,
        limits=limits,
        last_service=task.last_service,
        service_count=task.service_count,
        last_note=task.last_note,
        usage_due=usage_due,
    )


@dataclass
class MaintenanceData:
    """Everything the entities need, rebuilt on every coordinator refresh."""

    appliance: ApplianceState = field(default_factory=ApplianceState)
    tasks: dict[str, TaskState] = field(default_factory=dict)
    progress: dict[str, TaskProgress] = field(default_factory=dict)


def next_due(
    progress: TaskProgress, rates: tuple[float, float], now: datetime
) -> tuple[datetime | None, bool]:
    """Return the earliest known deadline and whether it is estimated."""
    candidates = []
    if progress.limits.days and progress.last_service:
        candidates.append(
            (
                dt_util.as_utc(
                    dt_util.as_local(progress.last_service)
                    + timedelta(days=progress.limits.days)
                ),
                False,
            )
        )
    for remaining, rate in zip(
        (progress.remaining_cycles, progress.remaining_hours), rates, strict=True
    ):
        if remaining is None:
            continue
        if remaining <= 0:
            if progress.usage_due is not None:
                candidates.append((progress.usage_due, False))
        elif rate > 0 and remaining / rate < 365000:
            candidates.append((now + timedelta(days=remaining / rate), True))
    return min(candidates) if candidates else (None, False)

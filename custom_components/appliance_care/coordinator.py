"""Counter bookkeeping and automatic cycle detection."""

from __future__ import annotations

import asyncio
import logging
from dataclasses import replace
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from math import isfinite
from typing import Any
from uuid import uuid4

from homeassistant.auth.permissions.const import POLICY_CONTROL
from homeassistant.components import persistent_notification
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import (
    CALLBACK_TYPE,
    Event,
    EventStateChangedData,
    HomeAssistant,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import (
    async_call_later,
    async_track_state_change_event,
    async_track_time_interval,
)
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
from homeassistant.util import dt as dt_util

from . import reminders
from .const import (
    CONF_ACTIVE_STATES,
    CONF_DETECTION_MODE,
    CONF_IDLE_DEBOUNCE,
    CONF_MIN_ACTIVE_DURATION,
    CONF_POWER_THRESHOLD,
    CONF_SOURCE_ENTITY,
    DEFAULT_IDLE_DEBOUNCE,
    DEFAULT_MIN_ACTIVE_DURATION,
    DEFAULT_POWER_THRESHOLD,
    DETECTION_MODE_NONE,
    DETECTION_MODE_STATE,
    DETECTION_MODE_THRESHOLD,
    DOMAIN,
    EVENT_CYCLE_COMPLETED,
    EVENT_MAINTENANCE_COMPLETED,
    EVENT_MAINTENANCE_DUE,
    RECOMPUTE_INTERVAL_MINUTES,
    RUNTIME_TICK_SECONDS,
    SECONDS_PER_HOUR,
    STATUS_DUE_SOON,
    STATUS_OK,
    STATUS_OVERDUE,
    STORAGE_VERSION,
    SUBENTRY_TYPE_TASK,
)
from .models import (
    ApplianceState,
    MaintenanceData,
    TaskLimits,
    TaskState,
    compute_progress,
)
from .storage import MaintenanceStore

_LOGGER = logging.getLogger(__name__)

type MaintenanceConfigEntry = ConfigEntry[MaintenanceCoordinator]

_IGNORED_STATES = {STATE_UNAVAILABLE, STATE_UNKNOWN, None}

#: Delay before the debounced write of counters to disk.
_SAVE_DELAY = 10


class MaintenanceCoordinator(DataUpdateCoordinator[MaintenanceData]):
    """Own the appliance counters and keep every task's progress up to date.

    The coordinator is the single writer of the persisted state. Entities and
    services never mutate counters themselves; they call the ``async_*`` methods
    here, which update, persist, recompute and notify in one place.
    """

    config_entry: MaintenanceConfigEntry

    def __init__(
        self, hass: HomeAssistant, config_entry: MaintenanceConfigEntry
    ) -> None:
        """Initialise the coordinator."""
        super().__init__(
            hass,
            _LOGGER,
            config_entry=config_entry,
            name=config_entry.title,
            # Calendar-based tasks must be able to fall due on their own, with
            # no state change anywhere to trigger a refresh.
            update_interval=timedelta(minutes=RECOMPUTE_INTERVAL_MINUTES),
        )
        self._store = MaintenanceStore(
            hass,
            STORAGE_VERSION,
            f"{DOMAIN}.{config_entry.entry_id}",
            atomic_writes=True,
        )
        self._journals = [
            Store(
                hass,
                1,
                f"{DOMAIN}.{config_entry.entry_id}.journal_{slot}",
                atomic_writes=True,
            )
            for slot in (0, 1)
        ]
        self._journal_slot = None
        self._journal_dirty = False
        self._write_lock = asyncio.Lock()
        self.counter_available = False
        self._state = MaintenanceData()
        self._journal_index = None
        self.reminders = dict(reminders.DEFAULTS)
        self.source_missing_since = None
        self.last_good_reading = None
        self.source_warning = False
        self.persistent_alerts: set[str] = set()
        self._rates: tuple[date, tuple[float, float]] | None = None
        self._calendar_refresh: datetime | None = None
        self._cancel_tick: CALLBACK_TYPE | None = None
        self._cancel_idle: CALLBACK_TYPE | None = None

    # -- Configuration shortcuts ---------------------------------------------

    @property
    def _options(self) -> dict[str, Any]:
        return {**self.config_entry.data, **self.config_entry.options}

    @property
    def detection_mode(self) -> str:
        """Return the configured automatic cycle detection mode."""
        return self._options.get(CONF_DETECTION_MODE, DETECTION_MODE_NONE)

    @property
    def source_entity_id(self) -> str | None:
        """Return the entity cycles are detected from, if any."""
        if self.detection_mode == DETECTION_MODE_NONE:
            return None
        return self._options.get(CONF_SOURCE_ENTITY)

    @property
    def _min_active_duration(self) -> float:
        return float(
            self._options.get(CONF_MIN_ACTIVE_DURATION, DEFAULT_MIN_ACTIVE_DURATION)
        )

    @property
    def _idle_debounce(self) -> float:
        return float(self._options.get(CONF_IDLE_DEBOUNCE, DEFAULT_IDLE_DEBOUNCE))

    def task_limits(self, subentry_id: str) -> TaskLimits:
        """Return the limits configured for a task."""
        subentry = self.config_entry.subentries[subentry_id]
        return TaskLimits.from_subentry(dict(subentry.data))

    def task_title(self, subentry_id: str) -> str:
        """Return a task's user-facing name."""
        return self.config_entry.subentries[subentry_id].title

    # -- Setup / teardown ----------------------------------------------------

    async def async_setup(self) -> None:
        """Load persisted state, reconcile tasks and start cycle detection."""
        stored = await self._store.async_load() or {}
        self.digest_since = stored.get("digest_since", dt_util.now().date().isoformat())
        self.digest_sent = stored.get("digest_sent", {})
        self._journal_slot = stored.get("journal_slot")
        if self._journal_slot is not None:
            if type(self._journal_slot) is not int or self._journal_slot not in (0, 1):
                raise ValueError("Invalid journal slot")
            journal = await self._journals[self._journal_slot].async_load()
            if (
                not isinstance(journal, dict)
                or journal.keys() != stored["tasks"].keys()
                or any(not isinstance(rows, list) for rows in journal.values())
            ):
                raise ValueError("Missing or incomplete maintenance journal")
            for key, task in stored["tasks"].items():
                task["history"] = journal[key]
        else:
            # Inline histories from existing installations migrate on first save.
            self._journal_dirty = True
        self.reminders.update(stored.get("reminders", {}))
        self.messages = await self.hass.async_add_executor_job(
            reminders.messages, self.hass.config.language
        )
        self.config_entry.async_on_unload(
            self.hass.bus.async_listen(
                "mobile_app_notification_action", self._mobile_action
            )
        )
        self._state = MaintenanceData(
            appliance=ApplianceState.from_dict(stored.get("appliance", {})),
            tasks={
                subentry_id: TaskState.from_dict(data)
                for subentry_id, data in stored.get("tasks", {}).items()
            },
        )
        if self._reconcile_tasks() or self._journal_dirty:
            self._journal_dirty = True
            await self._async_save(immediate=True)
        appliance = self._state.appliance
        if self.detection_mode == "counter":
            if appliance.active_since is not None:
                self._discard_cycle()
            self._read_counter(self.hass.states.get(self.source_entity_id))
            await self._async_save()
        else:
            if appliance.counter_source:
                appliance.counter_source = appliance.counter_reading = None
                appliance.counter_reset = False
                await self._async_save()
            await self._async_restore_in_flight_cycle()
        self._async_start_detection()

    def _reconcile_tasks(self) -> bool:
        """Create state for new tasks and drop state for deleted ones."""
        now = dt_util.utcnow()
        configured = {
            subentry_id
            for subentry_id, subentry in self.config_entry.subentries.items()
            if subentry.subentry_type == SUBENTRY_TYPE_TASK
        }

        if configured == self._state.tasks.keys():
            return False
        for subentry_id in configured - self._state.tasks.keys():
            initial = self.config_entry.subentries[subentry_id].data.get("initial_date")
            start = (
                dt_util.as_utc(dt_util.start_of_local_day(date.fromisoformat(initial)))
                if initial
                else now
            )
            self._state.tasks[subentry_id] = TaskState(
                baseline_cycles=self._state.appliance.cycles,
                baseline_runtime=self._state.appliance.runtime,
                last_service=start,
            )

        for subentry_id in self._state.tasks.keys() - configured:
            self._async_dismiss_notification(subentry_id)
            del self._state.tasks[subentry_id]
        return True

    def _async_start_detection(self) -> None:
        """Subscribe to the source entity, when automatic detection is on."""
        source = self.source_entity_id
        if not source:
            return

        self.config_entry.async_on_unload(
            async_track_state_change_event(
                self.hass, [source], self._async_source_changed
            )
        )
        self.config_entry.async_on_unload(self._async_pause_detection)

    def _async_pause_detection(self) -> None:
        """Save the partial minute of active usage when reloading."""
        if self._cancel_tick is not None:
            self._async_accumulate_runtime()
        self._async_stop_timers()

    def timer_status(self) -> dict[str, bool]:
        """Expose timer activity without callbacks, identifiers or timestamps."""
        return {
            "runtime": self._cancel_tick is not None,
            "idle": self._cancel_idle is not None,
        }

    def _async_stop_timers(self) -> None:
        """Cancel the runtime tick and the idle debounce."""
        if self._cancel_tick is not None:
            self._cancel_tick()
            self._cancel_tick = None
        if self._cancel_idle is not None:
            self._cancel_idle()
            self._cancel_idle = None

    async def async_shutdown(self) -> None:
        """Flush counters to disk before going away."""
        self._async_pause_detection()
        await self._async_save(immediate=True)
        persistent_notification.async_dismiss(
            self.hass, f"{DOMAIN}_source_{self.config_entry.entry_id}"
        )
        await super().async_shutdown()

    # -- Persistence ---------------------------------------------------------

    def _as_stored(self, *, compact: bool = False) -> dict[str, Any]:
        return {
            "digest_since": self.digest_since,
            "digest_sent": self.digest_sent,
            "journal_slot": None
            if self._journal_dirty and not compact
            else self._journal_slot,
            "reminders": self.reminders,
            "appliance": self._state.appliance.as_dict(),
            "tasks": {
                subentry_id: task.as_dict(
                    include_history=self._journal_dirty and not compact
                )
                for subentry_id, task in self._state.tasks.items()
            },
        }

    async def _async_save(self, *, immediate: bool = False) -> None:
        """Persist counters, debounced unless the write must not be lost."""
        async with self._write_lock:
            if self._journal_dirty:
                # The old slot remains valid until the counter snapshot switches.
                slot = 1 if self._journal_slot == 0 else 0
                snapshot = self._as_stored(compact=True)
                snapshot["journal_slot"] = slot
                journal = {key: list(t.history) for key, t in self._state.tasks.items()}
                try:
                    await self._journals[slot].async_save(journal)
                    if await self._journals[slot].async_load() != journal:
                        raise OSError("Could not save maintenance history")
                    await self._store.async_save(snapshot)
                    saved = await self._store.async_load()
                    if saved is None or saved.get("journal_slot") != slot:
                        raise OSError("Could not save maintenance counters")
                except BaseException:
                    self._journal_dirty = True
                    raise
                self._journal_slot = slot
                self._journal_dirty = journal != {
                    k: t.history for k, t in self._state.tasks.items()
                }
            elif immediate:
                await self._store.async_save(self._as_stored())
            else:
                self._store.async_delay_save(self._as_stored, _SAVE_DELAY)

    async def async_save_digest(self):
        """Persist successful deliveries before the next timer or restart."""
        await self._async_save(immediate=True)

    async def async_remove_storage(self) -> None:
        """Delete persisted counters, when the appliance is removed."""
        await self._store.async_remove()
        for journal in self._journals:
            await journal.async_remove()

    # -- Refresh -------------------------------------------------------------

    async def _async_update_data(self) -> MaintenanceData:
        """Recompute every task's progress and raise due notifications."""
        now = dt_util.utcnow()
        self._check_source_health(now)
        appliance = self._state.appliance
        if (
            appliance.active_since
            and appliance.cycle_runtime < self._min_active_duration
        ):
            # Keep live readings visible but base alerts on confirmed usage.
            appliance = replace(
                appliance, runtime=max(0, appliance.runtime - appliance.cycle_runtime)
            )
        previous = self._state.progress
        current = {}
        runtime_only = (
            self._cancel_tick is not None
            and self._calendar_refresh is not None
            and (
                self._calendar_refresh
                <= now
                < self._calendar_refresh + self.update_interval
            )
        )
        if not runtime_only:
            self._calendar_refresh = now
        for key, task in self._state.tasks.items():
            if key not in self.config_entry.subentries:
                continue
            limits = self.task_limits(key)
            old = previous.get(key)
            if (
                runtime_only
                and old
                and limits.days
                and not limits.cycles
                and not limits.hours
                and old.limits == limits
                and old.last_service == task.last_service
                and old.service_count == task.service_count
                and old.last_note == task.last_note
                and old.cycles_since
                == max(0, self._state.appliance.cycles - task.baseline_cycles)
                and self._can_wait(old, now)
            ):
                # Even calendar-only sensors publish the current meter reading.
                hours = max(0, self._state.appliance.runtime - task.baseline_runtime)
                current[key] = replace(
                    old, hours_since=round(hours / SECONDS_PER_HOUR, 3)
                )
            else:
                current[key] = compute_progress(appliance, task, limits, now)
        self._state.progress = current
        for key, p in self._state.progress.items():
            if self.archived(key):
                self._state.progress[key] = replace(p, status=STATUS_OK)
        changed = self._async_handle_due_tasks()
        resuming = self.reminders.get("vacation_until") and not self.vacation_active
        for key, progress in self._state.progress.items():
            task = self._state.tasks[key]
            prior = task.token
            changed |= await reminders.deliver(
                self, key, progress, self._state.tasks[key]
            )
            if resuming and task.token and not prior:
                # Spread pending notifications over successive refreshes.
                break
        else:
            hour = self.reminders.get("hour")
            if resuming and (hour is None or dt_util.now().hour >= hour):
                self.reminders["vacation_until"] = None
                changed = True
        if changed:
            # Remember that the alert was raised, so a restart does not repeat it.
            await self._async_save()
        return self._state

    @staticmethod
    def _can_wait(progress, now):
        """Keep minute-level precision near local warning and due boundaries."""
        if not progress.last_service:
            return False
        limits = progress.limits
        days = limits.days
        if progress.status not in (STATUS_DUE_SOON, STATUS_OVERDUE):
            days = (
                days - limits.warn_days
                if limits.warn_days is not None
                else days * limits.warn_ratio
            )
        # Recompute throughout the boundary day (including DST changes).
        return (
            dt_util.as_local(now).date()
            - dt_util.as_local(progress.last_service).date()
        ).days < int(days)

    def _async_handle_due_tasks(self) -> bool:
        """Fire events and notifications on entering the overdue state.

        Returns whether any alert flag changed, and therefore needs persisting.
        """
        changed = False
        for subentry_id, progress in self._state.progress.items():
            task = self._state.tasks[subentry_id]
            if task.usage_due != progress.usage_due:
                task.usage_due = progress.usage_due
                changed = True
            if progress.status == STATUS_OVERDUE and not task.notified:
                task.notified = True
                changed = True
                self._async_notify_due(subentry_id, progress.ratio)
            elif progress.status != STATUS_OVERDUE and task.notified:
                # Raising the limit clears the alert without a service entry.
                self._async_dismiss_notification(subentry_id)
                task.notified = False
                changed = True
        return changed

    def _async_notify_due(self, subentry_id: str, ratio: float) -> None:
        """Announce that a task has reached its limit."""
        title = self.task_title(subentry_id)
        self.hass.bus.async_fire(
            EVENT_MAINTENANCE_DUE,
            {
                "entry_id": self.config_entry.entry_id,
                "appliance": self.config_entry.title,
                "subentry_id": subentry_id,
                "task": title,
                "ratio": round(ratio, 3),
            },
        )

    async def async_restore(self, appliance, tasks, options):
        """Apply a validated snapshot to a newly created entry only."""
        self._journal_dirty = True
        self._journal_index = None
        self._rates = self._calendar_refresh = None
        self._state.appliance = appliance
        self.reminders.update(options)
        for key, task in zip(self.config_entry.subentries, tasks, strict=True):
            self._async_dismiss_notification(key)
            if task is None:
                task = self._state.tasks[key]
                task.baseline_cycles = appliance.cycles
                task.baseline_runtime = appliance.runtime
            self._state.tasks[key] = task
        if self.detection_mode == "counter":
            self._read_counter(self.hass.states.get(self.source_entity_id))
        await self._async_save(immediate=True)
        await self.async_refresh()

    def archived(self, key):
        """Return effective visibility, preserving individual archive flags."""
        return self._state.appliance.archived or self._state.tasks[key].archived

    async def async_archive(self, key, archived):
        """Keep all meter references and service records intact."""
        target = self._state.appliance if key is None else self._state.tasks[key]
        target.archived = archived
        self._calendar_refresh = None
        await self._async_commit()

    @property
    def vacation_active(self) -> bool:
        """Pause delivery up to the start of the selected local day."""
        until = self.reminders.get("vacation_until")
        return bool(until and dt_util.now().date() < date.fromisoformat(until))

    async def async_settings(self, options):
        """Apply and persist notification preferences."""
        if self.reminders["prealert"] and options.get("prealert") is False:
            for key, task in self._state.tasks.items():
                if task.alert == STATUS_DUE_SOON:
                    self.clear_alert(key)
        if "targets" in options and set(self.reminders["targets"]).difference(
            options["targets"]
        ):
            # Revoke buttons on devices removed from the recipient list.
            for key, task in self._state.tasks.items():
                if task.alert:
                    self.clear_alert(key)
        if (
            self.reminders.get("vacation_until")
            and options.get("vacation_until", True) is None
        ):
            # Pace early returns just like scheduled returns.
            options = {**options, "vacation_until": dt_util.now().date().isoformat()}
        if any(
            options.get(k, self.reminders[k]) != self.reminders[k]
            for k in ("frequency", "weekday")
        ):
            self.digest_since = dt_util.now().date().isoformat()
        self.reminders.update(options)
        if self.vacation_active:
            for key, task in self._state.tasks.items():
                if task.alert:
                    self.clear_alert(key)
        if not self.reminders["persistent"]:
            for key in self._state.tasks:
                self._async_dismiss_notification(key)
        await self._async_commit()

    def clear_alert(self, key):
        """Invalidate old buttons when completing or postponing an alert."""
        task = self._state.tasks[key]
        task.sent_targets.clear()
        task.token = task.alert = ""
        task.snooze_until = None
        self._async_dismiss_notification(key)

    async def async_snooze(self, key, until: datetime | None = None):
        """Postpone the reminder in local time, defaulting to tomorrow at nine."""
        if until is None:
            tomorrow = dt_util.now().date() + timedelta(days=1)
            until = dt_util.start_of_local_day(tomorrow).replace(hour=9)
        target = dt_util.as_utc(until)
        if target <= dt_util.utcnow() or (
            until.tzinfo is None
            and dt_util.as_local(target).replace(tzinfo=None) != until
        ):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="invalid_snooze"
            )
        self.clear_alert(key)
        self._state.tasks[key].snooze_until = target
        await self._async_commit()

    async def _mobile_action(self, event):
        action = event.data.get("action")
        if not isinstance(action, str) or not action.startswith(f"{DOMAIN}_"):
            return
        user_id = event.context.user_id
        user = await self.hass.auth.async_get_user(user_id) if user_id else None
        for key, task in self._state.tasks.items():
            if not task.token or key not in self.config_entry.subentries:
                continue
            prefix = f"{DOMAIN}_{task.token}_"
            if not action.startswith(prefix):
                continue
            if user_id:
                sensor = er.async_get(self.hass).async_get_entity_id(
                    "sensor", DOMAIN, f"{self.config_entry.entry_id}_{key}_task_status"
                )
                if (
                    not user
                    or not sensor
                    or not user.permissions.check_entity(sensor, POLICY_CONTROL)
                ):
                    return
            if action == prefix + "done":
                await self.async_mark_serviced(key)
                return
            if action == prefix + "later":
                await self.async_snooze(key)
                return

    def _async_dismiss_notification(self, subentry_id: str) -> None:
        """Clear the notification raised for a task, if any."""
        self.persistent_alerts.discard(subentry_id)
        persistent_notification.async_dismiss(self.hass, f"{DOMAIN}_{subentry_id}")

    # -- Public actions ------------------------------------------------------

    def _record_usage(
        self, cycles: int = 0, seconds: float = 0, *, ended_at: datetime | None = None
    ) -> None:
        """Aggregate completed cycles and explicit adjustments by local date."""
        self._rates = None
        daily = self._state.appliance.daily
        today = dt_util.now().date()
        key = (dt_util.as_local(ended_at).date() if ended_at else today).isoformat()
        prev = daily.get(key, [0, 0])
        daily[key] = [max(0, prev[0] + cycles), max(0, prev[1] + seconds)]
        cutoff = (today - timedelta(days=3 * 366)).isoformat()
        for old in list(daily):
            if old < cutoff:
                del daily[old]

    def statistics(self, days: int = 30) -> list[dict[str, Any]]:
        """Return local daily totals, including days with no activity."""
        today = dt_util.now().date()
        start = today - timedelta(days=days - 1)
        result = {}
        for index in range(days):
            key = (start + timedelta(days=index)).isoformat()
            cycles, seconds = self._state.appliance.daily.get(key, [0, 0])
            result[key] = {
                "date": key,
                "cycles": cycles,
                "hours": round(seconds / SECONDS_PER_HOUR, 4),
                "services": 0,
                "overdue": 0,
                "cost": 0.0,
                "categories": {},
            }
        for task_id, task in self._state.tasks.items():
            entry = self.config_entry.subentries.get(task_id)
            if not entry:
                continue
            category = entry.data.get("category") or ""
            for row in task.history:
                key = (
                    dt_util.as_local(datetime.fromisoformat(row["date"]))
                    .date()
                    .isoformat()
                )
                if key in result:
                    day = result[key]
                    day["services"] += 1
                    day["overdue"] += int(row["overdue"])
                    if row["currency"] == self.hass.config.currency:
                        day["cost"] = round(day["cost"] + row["cost"], 2)
                        groups = day["categories"]
                        groups[category] = round(
                            groups.get(category, 0) + row["cost"], 2
                        )
        return list(result.values())

    def comparisons(self, yearly: bool):
        """Compare local calendar periods through the same day of each."""
        import calendar

        today = dt_util.now().date()
        start = today.replace(day=1, month=1 if yearly else today.month)
        prior = (start - timedelta(days=1)).replace(
            day=1, month=1 if yearly else (start - timedelta(days=1)).month
        )
        month = today.month if yearly else prior.month
        end = prior.replace(
            month=month, day=min(today.day, calendar.monthrange(prior.year, month)[1])
        )
        rows = self.statistics((today - prior).days + 1)
        tracked = date.fromisoformat(self._state.appliance.tracking_since)
        tracked = max(tracked, date.fromisoformat(self._state.appliance.retained_since))
        periods = []
        for first, last in ((start, today), (prior, end)):
            window = [
                r for r in rows if first.isoformat() <= r["date"] <= last.isoformat()
            ]
            totals = {
                k: round(sum(r[k] for r in window), 4)
                for k in ("cycles", "hours", "cost", "services", "overdue")
            }
            categories = {}
            for row in window:
                for category, cost in row["categories"].items():
                    categories[category] = round(categories.get(category, 0) + cost, 2)
            periods.append(
                {
                    **totals,
                    "categories": categories,
                    "start": first.isoformat(),
                    "end": last.isoformat(),
                    "partial": tracked > first,
                }
            )
        return {"name": self.config_entry.title, "periods": periods}

    def usage_rates(self) -> tuple[float, float]:
        """Estimate per-day usage over the last 30 observed calendar days."""
        appliance = self._state.appliance
        today = dt_util.now().date()
        if self._rates is None or self._rates[0] != today:
            self._rates = (today, self._compute_rates(appliance, today))
        return self._rates[1]

    @staticmethod
    def _compute_rates(appliance, today):
        count = min(30, (today - date.fromisoformat(appliance.tracking_since)).days + 1)
        if count < 7:
            return 0, 0
        rows = [
            appliance.daily.get((today - timedelta(days=i)).isoformat(), [0, 0])
            for i in range(count)
        ]
        # A recent week reacts to routine changes but keeps all weekdays.
        weight = count + 7
        recent = rows + rows[:7]
        return sum(r[0] for r in recent) / weight, sum(
            r[1] for r in recent
        ) / weight / SECONDS_PER_HOUR

    def _check_manual(self) -> None:
        if self.detection_mode == "counter":
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="read_only_counter"
            )

    async def async_add_cycles(self, count: int = 1) -> None:
        """Add (or subtract) cycles to the appliance counter."""
        self._check_manual()
        self._record_usage(cycles=count)
        await self.async_set_cycles(self._state.appliance.cycles + count)

    async def async_set_cycles(self, count: int) -> None:
        """Set the lifetime cycle counter to an absolute value."""
        self._check_manual()
        self._state.appliance.cycles = max(count, 0)
        await self._async_commit()

    async def async_add_runtime_hours(self, hours: float) -> None:
        """Add (or subtract) runtime to the appliance counter."""
        appliance = self._state.appliance
        self._record_usage(seconds=hours * SECONDS_PER_HOUR)
        appliance.runtime = max(appliance.runtime + hours * SECONDS_PER_HOUR, 0.0)
        await self._async_commit()

    async def async_mark_serviced(
        self,
        subentry_id: str,
        *,
        note: str | None = None,
        serviced_at: datetime | None = None,
        cost: float = 0,
        part: str | None = None,
    ) -> None:
        """Record a task as serviced: rebase its counters and clear the alert."""
        task = self._state.tasks.get(subentry_id)
        if task is None or self.archived(subentry_id):
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="invalid_task"
            )

        when = dt_util.as_utc(serviced_at) if serviced_at else dt_util.utcnow()
        if when > dt_util.utcnow() or not 0 <= cost <= 1e9:
            raise ServiceValidationError(
                translation_domain=DOMAIN, translation_key="invalid_service"
            )
        progress = self.data.progress[subentry_id]
        if not task.history and not task.service_count and task.last_service:
            task.original = {
                "date": task.last_service.isoformat(),
                "cycles": task.baseline_cycles,
                "seconds": task.baseline_runtime,
            }
        self._journal_dirty = True
        self._journal_index = None
        task.history.append(
            {
                "record_id": uuid4().hex,
                "seconds": self._state.appliance.runtime,
                "date": when.isoformat(),
                "note": note,
                "part": part,
                "cost": round(cost, 2),
                "currency": self.hass.config.currency,
                "cycles": self._state.appliance.cycles,
                "hours": round(self._state.appliance.runtime / SECONDS_PER_HOUR, 3),
                "overdue": progress.is_overdue,
            }
        )
        task.service_count += 1
        if len(task.history) > 1 and task.last_service and when < task.last_service:
            # A historical entry must not rebase current usage or clear alerts.
            await self._async_commit()
            return
        task.baseline_cycles = self._state.appliance.cycles
        task.baseline_runtime = self._state.appliance.runtime
        task.usage_due = None
        task.last_service = when
        task.last_note = note
        task.notified = False

        self.clear_alert(subentry_id)
        self.hass.bus.async_fire(
            EVENT_MAINTENANCE_COMPLETED,
            {
                "entry_id": self.config_entry.entry_id,
                "appliance": self.config_entry.title,
                "subentry_id": subentry_id,
                "task": self.task_title(subentry_id),
                "service_count": task.service_count,
                "note": note,
            },
        )
        await self._async_commit()

    async def async_correct_record(self, key, record_id, changes):
        """Edit or remove one record and restore the latest active baseline."""
        task = self._state.tasks[key]
        rows = list(task.history)
        index = next(
            (i for i, row in enumerate(rows) if row["record_id"] == record_id), None
        )
        if index is None:
            raise ValueError("Unknown record")

        def latest(items):
            return max(
                reversed(items),
                key=lambda r: datetime.fromisoformat(r["date"]),
                default=None,
            )

        # Legacy backdated entries could set a reference older than max(date).
        active = next(
            (
                r
                for r in reversed(rows)
                if datetime.fromisoformat(r["date"]) == task.last_service
            ),
            None,
        )
        before = active or latest(rows)
        edited = rows[index]
        if changes is None:
            rows.pop(index)
        else:
            rows[index] = {**rows[index], **changes}
        if (changes is None and edited is before) or (
            changes is not None and rows[index]["date"] != edited["date"]
        ):
            current = latest(rows)
        else:
            current = next(r for r in rows if r["record_id"] == before["record_id"])
        if current is None and not task.original:
            raise ValueError("No previous meter reference")
        if current is None or (before["record_id"], before["date"]) != (
            current["record_id"],
            current["date"],
        ):
            ref = current or task.original
            task.last_service = dt_util.as_utc(datetime.fromisoformat(ref["date"]))
            task.baseline_cycles = ref["cycles"]
            task.baseline_runtime = (
                ref["seconds"] if "seconds" in ref else ref["hours"] * SECONDS_PER_HOUR
            )
            task.usage_due = None
            task.notified = False
            self.clear_alert(key)
        task.last_note = current["note"] if current else None
        self._journal_dirty = True
        self._journal_index = None
        task.history = rows
        if changes is None:
            task.service_count = max(0, task.service_count - 1)
        await self._async_commit()

    def journal(
        self, query: str = "", offset: int = 0, limit: int = 30
    ) -> dict[str, Any]:
        """Filter before pagination, keeping the complete journal out of HA states."""
        if self._journal_index is None:
            self._journal_index = sorted(
                (
                    (key, record)
                    for key, task in self._state.tasks.items()
                    for record in task.history
                ),
                key=lambda pair: pair[1]["date"],
                reverse=True,
            )
        needle = query.casefold()
        records = self._journal_index
        if needle or self._state.tasks.keys() != self.config_entry.subentries.keys():
            records = [
                (key, row)
                for key, row in records
                if key in self.config_entry.subentries
                and (
                    not needle
                    or needle
                    in " ".join(
                        [
                            self.task_title(key),
                            row.get("note") or "",
                            row.get("part") or "",
                            row["date"],
                        ]
                    ).casefold()
                )
            ]
        rows = [
            {**row, "task": self.task_title(key), "subentry_id": key}
            for key, row in records[offset : offset + limit]
        ]
        return {"total": len(records), "rows": rows}

    async def _async_commit(self) -> None:
        """Persist and publish the new state to the entities."""
        await self._async_save()
        await self.async_refresh()

    # -- Cycle detection -----------------------------------------------------

    def _check_source_health(self, now):
        """Check availability, never infer failure from an unchanged value."""
        source = self.source_entity_id
        delay = self.reminders["source_timeout"]
        tag = f"{DOMAIN}_source_{self.config_entry.entry_id}"
        state = self.hass.states.get(source) if source else None
        valid = state is not None and state.state not in _IGNORED_STATES
        if valid and self.detection_mode != DETECTION_MODE_STATE:
            try:
                value = float(state.state)
                valid = isfinite(value) and (
                    self.detection_mode != "counter"
                    or (value >= 0 and value.is_integer())
                )
            except ValueError:
                valid = False
        if valid:
            self.last_good_reading = now
        if valid or not delay or not source:
            self.source_missing_since = None
            if self.source_warning:
                persistent_notification.async_dismiss(self.hass, tag)
                self.source_warning = False
            return
        self.source_missing_since = self.source_missing_since or now
        if not self.source_warning and now - self.source_missing_since >= timedelta(
            minutes=delay
        ):
            self.source_warning = True
            last = (
                dt_util.as_local(self.last_good_reading).isoformat()
                if self.last_good_reading
                else self.messages["never"]
            )
            persistent_notification.async_create(
                self.hass,
                self.messages["source_warning"].format(source=source, last=last),
                title=self.config_entry.title,
                notification_id=tag,
            )

    def _is_active(self, state: Any) -> bool | None:
        """Return whether the source reads as running.

        ``None`` means "no usable reading": unavailable sources are ignored
        rather than treated as idle, so a flaky sensor cannot cut a cycle short.
        """
        if state is None or state.state in _IGNORED_STATES:
            return None

        if self.detection_mode == DETECTION_MODE_STATE:
            active_states = self._options.get(CONF_ACTIVE_STATES) or []
            return state.state in active_states

        if self.detection_mode == DETECTION_MODE_THRESHOLD:
            try:
                value = float(state.state)
            except (TypeError, ValueError):
                return None
            if not isfinite(value):
                return None
            threshold = float(
                self._options.get(CONF_POWER_THRESHOLD, DEFAULT_POWER_THRESHOLD)
            )
            return value > threshold

        return None

    async def _async_restore_in_flight_cycle(self) -> None:
        """Resume or close a cycle that was running when Home Assistant stopped."""
        appliance = self._state.appliance
        if appliance.active_since is None:
            source = self.source_entity_id
            if source and self._is_active(self.hass.states.get(source)):
                # Observe from now, never credit the interval before startup.
                appliance.active_since = appliance.last_tick = dt_util.utcnow()
                appliance.cycle_runtime = 0.0
                self._async_schedule_tick()
                await self._async_save()
            return

        source = self.source_entity_id
        if source is None:
            # Detection was turned off mid-cycle; drop the in-flight state.
            self._discard_cycle()
            return

        active = self._is_active(self.hass.states.get(source))
        if active is None:
            # Wait for the first reliable reading without counting downtime.
            return
        if active:
            # Still running. The downtime itself is not credited as runtime,
            # since there is no way to know the appliance stayed on.
            appliance.last_tick = dt_util.utcnow()
            self._async_schedule_tick()
            return

        # It stopped while we were down: close it at the last accounted instant.
        await self._async_finish_cycle(ended_at=appliance.last_tick)

    def _read_counter(self, state: Any) -> bool:
        """Track positive deltas separately from the machine's lifetime total."""
        appliance = self._state.appliance
        if appliance.counter_source != self.source_entity_id:
            appliance.counter_source = self.source_entity_id
            appliance.counter_reading = None
            appliance.counter_reset = False
        was_available = self.counter_available
        self.counter_available = False
        if not state or appliance.counter_reset:
            return was_available
        try:
            value = Decimal(state.state)
        except InvalidOperation:
            return was_available
        if not value.is_finite() or not 0 <= value < 2**63 or value != int(value):
            return was_available
        self.counter_available = True
        reading = int(value)
        previous = appliance.counter_reading
        if reading == previous:
            return not was_available
        if previous is not None:
            if reading < previous:
                # A replacement or reset needs an explicit new baseline.
                self.counter_available = False
                appliance.counter_reset = True
                return True
            delta = reading - previous
            appliance.cycles += delta
            self._record_usage(cycles=delta)
        appliance.counter_reading = reading
        return True

    async def _async_source_changed(self, event: Event[EventStateChangedData]) -> None:
        """React to the source entity, driving the cycle state machine."""
        if self.detection_mode == "counter":
            if self._read_counter(event.data["new_state"]):
                await self._async_commit()
            return
        prior = (self.source_warning, self.source_missing_since)
        self._check_source_health(dt_util.utcnow())
        if prior != (self.source_warning, self.source_missing_since):
            self.async_update_listeners()
        active = self._is_active(event.data["new_state"])
        if active is None:
            if self._cancel_tick is not None:
                self._async_accumulate_runtime()
            self._async_stop_timers()
            await self._async_save()
            return

        if active:
            await self._async_on_active()
        else:
            await self._async_on_inactive()

    async def _async_on_active(self) -> None:
        """Start a cycle, or cancel a pending end of cycle."""
        if self._cancel_idle is not None:
            # The appliance dipped below the threshold and came back: same cycle.
            self._cancel_idle()
            self._cancel_idle = None

        appliance = self._state.appliance
        if appliance.active_since is None:
            now = dt_util.utcnow()
            appliance.active_since = now
            appliance.last_tick = now
            appliance.cycle_runtime = 0.0
            _LOGGER.debug("%s: cycle started", self.config_entry.title)

        if self._cancel_tick is None:
            appliance.last_tick = dt_util.utcnow()
            self._async_schedule_tick()
            await self._async_commit()

    async def _async_on_inactive(self) -> None:
        """Account the runtime so far and arm the end-of-cycle debounce."""
        if self._state.appliance.active_since is None or self._cancel_idle is not None:
            return

        if self._cancel_tick is not None:
            self._async_accumulate_runtime()
            self._cancel_tick()
            self._cancel_tick = None

        await self._async_save()
        self._cancel_idle = async_call_later(
            self.hass, self._idle_debounce, self._async_idle_elapsed
        )

    async def _async_idle_elapsed(self, _now: datetime) -> None:
        """Close the cycle: the source stayed idle for the whole debounce."""
        self._cancel_idle = None
        await self._async_finish_cycle(ended_at=self._state.appliance.last_tick)

    def _async_schedule_tick(self) -> None:
        """Flush runtime regularly, so a crash costs at most one interval."""
        if self._cancel_tick is not None:
            return
        self._cancel_tick = async_track_time_interval(
            self.hass, self._async_tick, timedelta(seconds=RUNTIME_TICK_SECONDS)
        )

    async def _async_tick(self, _now: datetime) -> None:
        """Credit the runtime elapsed since the previous tick."""
        self._async_accumulate_runtime()
        await self._async_commit()

    def _async_accumulate_runtime(self) -> None:
        """Move the wall clock elapsed since ``last_tick`` into the counters."""
        appliance = self._state.appliance
        if appliance.active_since is None or appliance.last_tick is None:
            return

        now = dt_util.utcnow()
        elapsed = (now - appliance.last_tick).total_seconds()
        appliance.last_tick = now
        if elapsed <= 0:
            return

        appliance.runtime += elapsed
        appliance.cycle_runtime += elapsed

    def _discard_cycle(self) -> None:
        """Roll back an in-flight cycle without counting it."""
        appliance = self._state.appliance
        appliance.runtime = max(appliance.runtime - appliance.cycle_runtime, 0.0)
        self._clear_cycle()

    def _clear_cycle(self) -> None:
        """Reset the in-flight cycle bookkeeping."""
        appliance = self._state.appliance
        appliance.active_since = None
        appliance.last_tick = None
        appliance.cycle_runtime = 0.0

    async def _async_finish_cycle(self, *, ended_at: datetime | None) -> None:
        """Count or discard the cycle that just ended."""
        self._async_stop_timers()

        appliance = self._state.appliance
        started_at = appliance.active_since
        if started_at is None:
            return

        ended_at = ended_at or dt_util.utcnow()
        duration = appliance.cycle_runtime

        if duration < self._min_active_duration:
            _LOGGER.debug(
                "%s: ignoring %.0f s of activity, below the %.0f s minimum",
                self.config_entry.title,
                duration,
                self._min_active_duration,
            )
            self._discard_cycle()
            await self._async_commit()
            return

        appliance.cycles += 1
        cycle_runtime = appliance.cycle_runtime
        self._record_usage(1, cycle_runtime, ended_at=ended_at)
        self._clear_cycle()

        _LOGGER.debug(
            "%s: cycle #%d completed after %.0f s",
            self.config_entry.title,
            appliance.cycles,
            duration,
        )
        self.hass.bus.async_fire(
            EVENT_CYCLE_COMPLETED,
            {
                "entry_id": self.config_entry.entry_id,
                "appliance": self.config_entry.title,
                "cycles": appliance.cycles,
                "duration": round(cycle_runtime, 1),
                "started_at": started_at.isoformat(),
                "ended_at": ended_at.isoformat(),
            },
        )
        await self._async_commit()

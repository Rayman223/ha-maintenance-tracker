"""Read-only deadlines for each appliance."""

from datetime import timedelta

from homeassistant.components.calendar import CalendarEntity, CalendarEvent
from homeassistant.util import dt as dt_util

from .entity import MaintenanceEntity
from .models import next_due


async def async_setup_entry(hass, config_entry, async_add_entities):
    """Expose the next deadline for each task."""
    async_add_entities([MaintenanceCalendar(config_entry.runtime_data, "schedule")])


class MaintenanceCalendar(MaintenanceEntity, CalendarEntity):
    """Calendar with one event per predictable task."""

    def _events(self):
        now = dt_util.utcnow()
        rates = self.coordinator.usage_rates()
        events = []
        for key, progress in self.coordinator.data.progress.items():
            if self.coordinator.archived(key):
                continue
            deadline, estimated = next_due(progress, rates, now)
            if deadline and key in self.coordinator.config_entry.subentries:
                start = dt_util.as_local(deadline).date()
                events.append(
                    CalendarEvent(
                        start=start,
                        end=start + timedelta(days=1),
                        summary=("≈ " if estimated else "")
                        + self.coordinator.task_title(key),
                        uid=key,
                    )
                )
        return sorted(events, key=lambda e: e.start)

    @property
    def event(self):
        """Return the first current or upcoming event."""
        return next((e for e in self._events() if e.end > dt_util.now().date()), None)

    async def async_get_events(self, hass, start_date, end_date):
        """Return ordered events overlapping the requested local range."""
        return [
            e
            for e in self._events()
            if dt_util.start_of_local_day(e.end) > start_date
            and dt_util.start_of_local_day(e.start) < end_date
        ]

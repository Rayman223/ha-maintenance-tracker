"""Apply a validated intervention to a single task."""

from .const import SECONDS_PER_HOUR


def record_service(task, appliance, when, note, part, cost, currency, overdue):
    """Capture readings before rebasing this task only."""
    task.history.append(
        {
            "date": when.isoformat(),
            "note": note,
            "part": part,
            "cost": round(cost, 2),
            "currency": currency,
            "cycles": appliance.cycles,
            "hours": round(appliance.runtime / SECONDS_PER_HOUR, 3),
            "overdue": overdue,
        }
    )
    task.baseline_cycles = appliance.cycles
    task.baseline_runtime = appliance.runtime
    task.usage_due = None
    task.last_service = when
    task.service_count += 1
    task.last_note = note
    task.notified = False

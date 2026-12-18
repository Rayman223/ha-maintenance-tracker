"""Apply a validated intervention to a single task."""

from uuid import uuid4

from .const import SECONDS_PER_HOUR


def record_service(task, appliance, when, note, part, cost, currency, overdue):
    """Capture readings before rebasing this task only."""
    if not task.history and not task.service_count and task.last_service:
        task.original = {
            "date": task.last_service.isoformat(),
            "cycles": task.baseline_cycles,
            "seconds": task.baseline_runtime,
        }
    task.history.append(
        {
            "record_id": uuid4().hex,
            "seconds": appliance.runtime,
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
    task.service_count += 1
    if len(task.history) > 1 and task.last_service and when < task.last_service:
        # A historical entry must not rebase current usage or clear alerts.
        return False
    task.baseline_cycles = appliance.cycles
    task.baseline_runtime = appliance.runtime
    task.usage_due = None
    task.last_service = when
    task.last_note = note
    task.notified = False
    return True

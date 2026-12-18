"""Local usage projections and daily service totals."""

from datetime import date, datetime, timedelta

from homeassistant.util import dt as dt_util

from .const import SECONDS_PER_HOUR


def statistics(state, entries, currency, today, days):
    """Build daily totals for a selected period without mutating counters."""
    start = today - timedelta(days=days - 1)
    result = {}
    for index in range(days):
        key = (start + timedelta(days=index)).isoformat()
        cycles, seconds = state.appliance.daily.get(key, [0, 0])
        result[key] = {
            "date": key,
            "cycles": cycles,
            "hours": round(seconds / SECONDS_PER_HOUR, 4),
            "services": 0,
            "overdue": 0,
            "cost": 0.0,
            "categories": {},
        }
    for task_id, task in state.tasks.items():
        entry = entries.get(task_id)
        if not entry:
            continue
        category = entry.data.get("category") or ""
        for row in task.history:
            key = (
                dt_util.as_local(datetime.fromisoformat(row["date"])).date().isoformat()
            )
            if key in result:
                day = result[key]
                day["services"] += 1
                day["overdue"] += int(row["overdue"])
                if row["currency"] == currency:
                    day["cost"] = round(day["cost"] + row["cost"], 2)
                    groups = day["categories"]
                    groups[category] = round(groups.get(category, 0) + row["cost"], 2)
    return list(result.values())


def usage_rates(appliance, today):
    """Estimate daily usage from completed local days and today."""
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

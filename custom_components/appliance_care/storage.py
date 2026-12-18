"""Migrate private appliance snapshots independently of portable exports."""

from typing import Any

from homeassistant.helpers.storage import Store

from .transfer import parse_state


class MaintenanceStore(Store[dict[str, Any]]):
    """Keep the original file until the entire migration validates."""

    async def _async_migrate_func(self, old_major_version, old_minor_version, old_data):
        """Give version one journals an explicit inline storage marker."""
        if (old_major_version, old_minor_version) != (1, 1):
            raise ValueError("Unsupported maintenance storage version")
        appliance = old_data["appliance"]
        tasks = old_data["tasks"]
        if not {"cycles", "runtime"} <= appliance.keys():
            raise ValueError("Incomplete appliance")
        if type(appliance["cycles"]) is not int:
            raise ValueError("Invalid cycle count")
        if not isinstance(old_data.get("reminders", {}), dict):
            raise ValueError("Invalid reminder settings")
        if old_data.get("journal_slot") is not None:
            raise ValueError("Unexpected external journal")
        for task in tasks.values():
            if (
                not {
                    "baseline_cycles",
                    "baseline_runtime",
                    "last_service",
                    "service_count",
                    "history",
                }
                <= task.keys()
            ):
                raise ValueError("Incomplete task")
            if not isinstance(task["history"], list) or any(
                type(task[key]) is not int
                for key in ("baseline_cycles", "service_count")
            ):
                raise ValueError("Invalid task state")
        # Validate a projection only. Keep live cycle state and alert tokens.
        parse_state(
            {"state": appliance, "tasks": [{"state": t} for t in tasks.values()]}
        )
        return {**old_data, "journal_slot": None}

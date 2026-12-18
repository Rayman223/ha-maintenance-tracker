"""Migrate private appliance snapshots independently of portable exports."""

from typing import Any

from homeassistant.helpers.storage import Store

from .transfer import parse_state


class MaintenanceStore(Store[dict[str, Any]]):
    """Keep the original file until the entire migration validates."""

    async def _async_migrate_func(self, old_major_version, old_minor_version, old_data):
        """Validate legacy journals before switching to separate storage."""
        if (old_major_version, old_minor_version) not in ((1, 1), (2, 1)):
            raise ValueError("Unsupported maintenance storage version")
        # Early builds of this feature already wrote external journals as v1.
        if old_major_version == 1 and old_data.get("journal_slot") is not None:
            slot = old_data["journal_slot"]
            if type(slot) is not int or slot not in (0, 1):
                raise ValueError("Invalid journal slot")
            journal = await Store(
                self.hass, 1, f"{self.key}.journal_{slot}"
            ).async_load()
            if (
                not isinstance(journal, dict)
                or journal.keys() != old_data["tasks"].keys()
                or any(not isinstance(rows, list) for rows in journal.values())
            ):
                raise ValueError("Missing or incomplete maintenance journal")
            return old_data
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

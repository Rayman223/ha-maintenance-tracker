"""Export only Rayman223 appliance entries from a local HA backup."""

import json
import sys
from pathlib import Path


def convert(root: Path) -> dict:
    """Extract the old config and reconciled counters without editing HA."""
    entries = json.loads((root / "core.config_entries").read_text())["data"]["entries"]
    appliances = []
    for entry in entries:
        data = entry["data"]
        if entry["domain"] != "maintenance_tracker" or "detection_mode" not in data:
            continue
        entry_id = entry["entry_id"]
        if not entry_id.isalnum():
            raise ValueError("Invalid entry identifier")
        store = root / f"maintenance_tracker.{entry_id}"
        state = json.loads(store.read_text())["data"] if store.exists() else {}
        tasks = [
            {
                "name": task["title"],
                "config": task["data"],
                "state": state.get("tasks", {}).get(task["subentry_id"]),
            }
            for task in entry.get("subentries", [])
            if task["subentry_type"] == "task"
        ]
        appliances.append(
            {
                "name": entry["title"],
                "config": data | entry.get("options", {}),
                "state": state.get("appliance", {}),
                "tasks": tasks,
            }
        )
    return {"format": "appliance_care", "version": 1, "appliances": appliances}


if __name__ == "__main__":
    print(json.dumps(convert(Path(sys.argv[1])), indent=2))

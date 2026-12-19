# Appliance Care for Home Assistant

<img src="custom_components/appliance_care/brand/icon.png" width="96" height="96" alt="Appliance Care icon">

[Français](README.fr.md) · [Backups and imports](#backups-and-imports) · [Contributing](CONTRIBUTING.md)

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz)
[![Validate](https://github.com/rayman223/ha-maintenance-tracker/actions/workflows/validate.yml/badge.svg)](https://github.com/rayman223/ha-maintenance-tracker/actions/workflows/validate.yml)
[![Lint & Tests](https://github.com/rayman223/ha-maintenance-tracker/actions/workflows/tests.yml/badge.svg)](https://github.com/rayman223/ha-maintenance-tracker/actions/workflows/tests.yml)
[![Home Assistant compatibility](https://github.com/Rayman223/ha-maintenance-tracker/actions/workflows/compatibility.yml/badge.svg?branch=main)](https://github.com/Rayman223/ha-maintenance-tracker/actions/workflows/compatibility.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Track when your appliances need servicing — by **usage count**, **runtime hours**
or **calendar interval** — and see it on your dashboard before it becomes a
problem.

> Clean the washing machine drum every 30 cycles, descale it every 6 months,
> replace the filter every 100 cycles. One appliance, three tasks, one card.

> **Pre-release 0.2.0-beta.2** · Back up Home Assistant before upgrading. After the storage v3 migration, restore that backup if you need to roll back.

| Compact view | Dark theme |
| --- | --- |
| ![Next maintenance](docs/images/compact.png) | ![Compact view in dark mode](docs/images/dark.png) |

## Features

- **One appliance, many maintenance tasks.** Each task has its own limits, its
  own progress and its own reset, all driven by shared appliance counters.
- **Three kinds of limits**, combinable per task: number of cycles, cumulated
  runtime hours, and calendar interval. The task falls due on whichever comes
  first.
- **Manual or automatic counting.** Press a button, call a service, or attach a
  source entity — a smart plug's power, the appliance's own state — and let
  cycles be counted for you.
- **Pre-alert before it is due.** A task turns *due soon* at 90 % of its limit
  (configurable) and *due* past it.
- **Notifications and events** when a task falls due, so automations can react.
- **Service log and statistics** with notes, parts, meter readings, costs by category and daily totals over 7, 30 or 365 days. Costs are aggregated in the current Home Assistant currency.
- **Calendar** with one event per predictable task. An ≈ marks a projection based on up to 30 days of usage, available after seven days of observation.
- **Reminders** with optional pre-alerts, a local delivery hour, persistent notifications and Companion App actions. Snoozing defers the reminder until 09:00 the following day.
- **Backups** with JSON preview, selective restore by appliance and a CSV service log. Existing appliance names are skipped. Automatic backups are opt-in. Keep 1–30 private local snapshots of loaded appliances every 1, 7 or 30 days. The scheduler checks every 15 minutes. Download a snapshot and restore through Import. Keep separate off-device backups.

Keep exported files private.
- **A bundled Lovelace card**, registered automatically — no Lovelace resource
  to add by hand.

## Installation

### HACS (custom repository)

1. HACS → ⋮ → **Custom repositories**
2. Add `https://github.com/rayman223/ha-maintenance-tracker`, category
   **Integration**
3. Install **Appliance Care**, then restart Home Assistant
4. **Settings → Devices & services → Add integration → Appliance Care**

### Manual

Copy `custom_components/appliance_care` into your Home Assistant
`config/custom_components/` directory and restart.

Requires Home Assistant **2025.12.0** or newer. To try an unreleased branch, use the manual installation method with that branch’s files.

Administrators can manage or exchange JSON presets in **My templates**, or save one from a task menu. Review instructions before sharing. Names must be unique. Editing a template leaves existing tasks untouched.

## Setting it up

### 1. Add the appliance

Each integration entry is one appliance, and becomes one device. You give it a
name and choose how its cycles are counted:

| Mode | What it does |
| --- | --- |
| **Manual only** | Nothing is watched. You press a button or call a service after each use. |
| **Numeric threshold** | The appliance counts as running while a source entity reads above a value — typically a smart plug's power in watts. |
| **Entity state** | The appliance counts as running while a source entity sits in one of the states you list, for example `run` or `washing`. |

For the automatic modes you also set two guards, which are what make detection
reliable in practice:

- **Minimum cycle duration** (default 5 min) — bursts shorter than this are
  discarded, so standby draw is never mistaken for a wash.
- **Grace period before end of cycle** (default 3 min) — the appliance must stay
  idle this long before the cycle is closed. This absorbs the pauses inside a
  programme, such as a soak between the wash and the spin.

A source entity going `unavailable` is ignored rather than treated as idle, so a
flaky sensor cannot cut a running cycle short.

### 2. Add maintenance tasks

Refresh the browser and choose **Edit dashboard → Add card → Appliance Care**.
In the default manager, select **Add maintenance** as an administrator.
Pick an appliance, create another one or use the general group. Select one or
more suggested tasks, or name your own. Review any suggested sensor and adjust
the limits to the manufacturer's guidance. Enter the last service date and save.
An empty or zero limit is ignored. You can also add tasks on the integration page.

For standalone tasks, choose **General · Set up** the first time. If you have
manual appliances, select the one that already holds those tasks or choose
**Create a separate group**. The group keeps its history and stays linked
when you rename it or switch languages.

| Manager | Add a task |
| --- | --- |
| ![Manager in French](docs/images/manager.png) | ![Task form with two limits](docs/images/add.png) |

For a washing machine, for example:

| Task | Cycles | Hours | Days |
| --- | --- | --- | --- |
| Clean the drum | 30 | — | — |
| Replace the filter | 100 | — | — |
| Descale | — | — | 180 |

Use the row menu to edit, duplicate or delete a task. Deletion also removes
its history. Download a JSON backup first if you need to keep those records.

Use **Archives** to hide an appliance or task and suspend reminders. Counters continue and history stays available. Reactivate from the same menu.

## Entities

For an appliance named *Washing machine* with a task named *Clean the drum*:

| Entity | Description |
| --- | --- |
| `calendar.washing_machine_schedule` | Read-only maintenance calendar. |
| `sensor.washing_machine_cycles` | Lifetime cycle count. |
| `sensor.washing_machine_runtime` | Lifetime running time, in hours. |
| `binary_sensor.washing_machine_maintenance_required` | On when **any** task is due. Attributes list which ones. |
| `binary_sensor.washing_machine_cycle_running` | On while a cycle is in progress (automatic modes only). |
| `button.washing_machine_register_a_cycle` | Adds one cycle. |
| `sensor.washing_machine_clean_the_drum` | Task status: `ok`, `due_soon` or `overdue`. Carries every detail as attributes. |
| `sensor.washing_machine_clean_the_drum_progress` | Progress towards the nearest limit, 0–100 %. |
| `sensor.washing_machine_clean_the_drum_last_service` | When it was last serviced. |
| `binary_sensor.washing_machine_clean_the_drum_due` | On when this task is due. |
| `button.washing_machine_clean_the_drum_serviced` | Resets the task and records the service. |

The task status sensor carries everything a dashboard needs in one place:
`progress`, `cycles_since_service`, `cycles_limit`, `cycles_remaining`, the same
three for `hours` and `days`, plus `last_service`, `service_count` and
`last_note`, `task_ref`, `category`, `instructions`, `task_icon`, `next_due` and `estimated`.

## The dashboard card

The integration serves and registers `custom:appliance-care-card` itself,
so it is available as soon as the integration is installed. Add it from the card
picker, or in YAML:

```yaml
type: custom:appliance-care-card
device: 1f2e3d4c5b6a79889900112233445566
```

| Option | Default | Description |
| --- | --- | --- |
| `preference_id` | automatic | Distinguish identical cards when remembering groups and filters locally per user. |
| `device` | — | Appliance to show. Omit to show every tracked task. |
| `entities` | — | Explicit list of task status sensors, instead of `device`. |
| `title` | device name | Card heading. |
| `counter_entity` | auto | Cycle counter shown in the footer. |
| `show_progress` | `true` | Show the progress bars. |
| `show_counter` | `true` | Show the footer with the counter and the **+1 cycle** button. |
| `mode` | `manager` | Use `compact` for tiles or `badge` for a narrow row. |
| `before` / `after` | 3 / unlimited | Days to display before and after the deadline in compact and badge modes. |
| `only_due` | false | Show only due tasks in those views. Unavailable entities remain visible for diagnosis. |
| `count` | 8 | Display up to 1–8 tiles or badges. |
| `accent` | HA theme | Hex color such as `#117566`. |
| `circular` / `dial_background` | true / false | Switch between dials and bars, and tint dial faces. |
| `show_name` / `show_age` / `show_summary` | true | Compact tile name, usage and remaining interval. |
| `show_notes` / `show_urgency` | false | Compact instructions and priority. |
| `tile_background` | true | Tint compact tiles and badges. |

![Badge mode](docs/images/badge.png)

The manager displays the next deadline and a usage bar per active threshold. It labels projected dates separately. The manager lists the most urgent tasks first. Select a status or priority to filter,
then select it again to clear. Priority is low below 60%, medium from 60%, high
from 80% and critical when due. Compact and badge cards hide when empty.
Tasks without a predictable date appear when the warning threshold is reached.
Choose **Select tasks** to review and confirm multiple services or defer active reminders. Each task has its own result. Select a task name or tile icon for entity details. Confirm completion with the
date, note, part and cost. Backdating changes the recorded date and uses current
meter readings. An entry older than the latest recorded service only updates the journal, costs and intervention count. A common cycle counter appears only for one device or an
explicitly configured counter.

Select **Appliance details** to inspect counters and deadlines. Administrators can also see the last five services and costs.

Global Statistics compares the current month or year with the preceding period through the equivalent day. Only current-currency costs count. Daily totals are retained for three years going forward.

## Backups and imports

Configuration and portable backups remain at version 1. Internal storage version 3 separates histories from counters and reads versions 1 and 2. Validation precedes atomic replacement. Keep a backup before upgrading. An older installation cannot read version 3 directly.

Administrators can export a JSON backup from the manager. To restore it, choose
**Import**, preview the file and select the appliances to create. Existing names
are skipped. A task keeps its automation reference when available. Check the
task menu for any new references. Running cycles and old notification buttons
are discarded. CSV files are for spreadsheets only.

You can also import the calendar registry from thanhn062’s Maintenance Tracker.
The importer reads a `trackers` list at the top level or under `data`. Each item
needs `title`, `lifespan_days` and `last_done`. It also accepts category, icon and
notes. These tasks go into the general group with no usage counters. If that group
already exists under any name, or an appliance uses the same name, the preview
flags a duplicate and skips the import.

Keep exported files private. Never upload full Home Assistant backups or
`core.config_entries` through the card.

In Notifications choose immediate delivery (default), a daily digest or a weekly digest by local weekday. Summaries use the selected hour or 09:00 and combine due items per recipient.

## Services

| Service | Target | Description |
| --- | --- | --- |
| `appliance_care.add_cycles` | the appliance's *Cycles* sensor | Adds `count` cycles (negative to correct a miscount). |
| `appliance_care.set_cycles` | the appliance's *Cycles* sensor | Sets the counter to an absolute value. |
| `appliance_care.add_runtime` | runtime sensor | Adds or corrects `hours`. |
| `appliance_care.mark_serviced` | task sensor or `task` reference | Records completion with optional `serviced_at`, `note`, `part` and `cost`. |
| `appliance_care.snooze` | task sensor or `task` reference | Accepts an optional future `until` datetime, defaulting to tomorrow at 09:00 local time. Set card option `snooze_hours: [1, 24, 72]` for custom durations. |
| `appliance_care.create_task` | `entry_id` | Requires a name and a positive `limit_cycles`, `limit_hours` or `limit_days`. |
| `appliance_care.update_task` | `task` | Changes selected fields while retaining history. |
| `appliance_care.duplicate_task` | `task` and `name` | Starts a new history for the copy. |
| `appliance_care.delete_task` | `task` | Deletes the task and its history. |
| `appliance_care.reload` | none | Reloads all active appliances. |

Task management and reload require administrator access. Completion and snooze
require control of the corresponding task sensor. The admin WebSocket command
`appliance_care/manage` takes an `op` and a `data` object. Supported operations
are `list`, `create`, `batch`, `journal`, `statistics`, `settings`, `export`, `preview` and `restore`.

An NFC automation can use the stable reference shown in the task menu.
Replace the example IDs with your own.

```yaml
triggers:
  - trigger: tag
    tag_id: washer_filter
actions:
  - action: appliance_care.mark_serviced
    data:
      task: washing_machine_replace_the_filter
```

You can also use an entity target.

```yaml
action: appliance_care.mark_serviced
target:
  entity_id: sensor.washing_machine_replace_the_filter
data:
  note: Filter reference 481248058106
```

Administrators can edit or undo services in the journal. Undoing the last remaining legacy record is blocked if no earlier reference exists.

## Events

| Event | Fired when |
| --- | --- |
| `appliance_care_cycle_completed` | A cycle finishes. Includes `cycles`, `duration`, `started_at`, `ended_at`. |
| `appliance_care_maintenance_due` | A task reaches a limit. Includes `task` and `ratio`. |
| `appliance_care_maintenance_completed` | A task is marked as serviced. |

Counting a cycle from an appliance that reports its own end-of-programme:

```yaml
triggers:
  - trigger: state
    entity_id: sensor.washer_programme
    to: finished
actions:
  - action: appliance_care.add_cycles
    target:
      entity_id: sensor.washing_machine_cycles
```

Announcing a due task on a speaker:

```yaml
triggers:
  - trigger: event
    event_type: appliance_care_maintenance_due
actions:
  - action: tts.speak
    target:
      entity_id: tts.piper
    data:
      message: "{{ trigger.event.data.appliance }} needs servicing: {{ trigger.event.data.task }}"
```

Usage forecasts require seven days of observations. The latest week has double weight in the last 30 observed days, including idle days. Two cycles per day for the latest week after 23 idle days gives 0.76 instead of 0.47 cycles per day. Constant use is unaffected. Calendar deadlines and actual service thresholds remain unchanged.

In Notifications, pause reminders until a local date or clear it to resume early. Apply vacation dates to all devices without changing any other preferences.

In Notifications, set a source warning delay in minutes (60 by default, 0 to disable). A stable numeric reading remains valid. The local warning clears on recovery.

## How the counters work

Counters are stored **once per appliance**, as lifetime totals. Each task
records the totals it was last serviced at, and its progress is simply
`total − baseline`. Marking a task as serviced moves its baseline rather than
resetting a counter, which means a single writer per counter, no drift between
tasks, and a lifetime history that is never destroyed.

Runtime is credited every minute while a cycle runs, so an unexpected restart
costs at most one minute. If Home Assistant stops mid-cycle, the cycle is
resumed when it comes back — or closed at the last accounted instant if the
appliance finished in the meantime. Downtime itself is never credited as
runtime, since there is no way to know whether the appliance kept running.

## Diagnostics

Under **Settings → Devices & services → Appliance Care**, open an entry menu and download diagnostics. The integration reports versions, detection mode, source availability, timer status and aggregate counts. It excludes names, identifiers, notes, readings, costs, recipients and action tokens. Review the complete file before sharing.

## Contributing

See the [Home Assistant compatibility checks](CONTRIBUTING.md#home-assistant-compatibility) for the release matrix and upgrade tests.
CI also runs the suite against Home Assistant 2025.12.0 with Python 3.13 and `requirements-minimum.txt` in a separate environment.

Use Python 3.14 for the development checks, as in the GitHub Actions workflow.

```bash
pip install -r requirements-dev.txt
ruff check . && ruff format --check .
python scripts/build_translations.py --check   # keeps translations/en.json in sync
pytest
node --check custom_components/appliance_care/frontend/appliance-care-card.js
node --test tests/*.mjs
```

English wording lives in `strings.json`; `translations/en.json` is generated
from it by `scripts/build_translations.py`. Other languages, such as
`translations/fr.json`, are written by hand.

To regenerate the brand icon at both required sizes, run these commands in a
separate virtual environment. Home Assistant manages the Pillow version in the
test environment.

```bash
python -m pip install -r requirements-brand.txt
python scripts/build_brand_assets.py
```

## License

[MIT](LICENSE)

[HACS release checklist](docs/HACS.md) · [Implementation plan](docs/plan/appliance-care.md)

## Built-in cycle counter

Select **Cycle counter** and a cumulative numeric sensor. The first valid reading sets the reference. The card displays the machine total (`counter_reading`), while the integration accumulates increases in its own cycle sensor. Each task tracks its own `cycles_since_service`. Manual cycle changes are disabled. Runtime cannot be inferred. If the total decreases (`counter_reset`), counting pauses. To resynchronize, save manual mode in the options, then select the counter again. This preserves existing progress.

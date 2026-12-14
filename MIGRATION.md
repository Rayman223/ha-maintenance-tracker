# Moving to Appliance Care

**Back up before updating.** This project moved from `maintenance_tracker` to `appliance_care` because another project uses the same domain. Home Assistant creates new device and entity IDs.

## From Rayman223 Maintenance Tracker

1. Finish any running cycle and take a full Home Assistant backup. Extract a copy of the Home Assistant configuration on a trusted local machine.
2. From this repository, run `python3 scripts/export_legacy.py /path/to/config/.storage > appliances.json` against the extracted copy. The script reads the old entries and counter files. Protect the exported file, which can include notes and entity names. If a counter file is missing, verify the original backup before continuing.
3. Disable the old integration. Install Appliance Care, restart and add a manual appliance with a temporary name distinct from every appliance in the backup. This loads the bundled card. Refresh the browser.
4. Add the Appliance Care card in manager mode. As an administrator, choose **Import**, select `appliances.json`, review the names and task counts, and restore the desired appliances. Already configured names are skipped. Verify the dates, lifetime counters, thresholds, sources and notes. Remove the empty temporary appliance afterwards.
5. Update old cards to `custom:appliance-care-card`. Select the new devices and remap entity IDs, services and events in automations. Use the task menu to look up new stable references. Keep the original backup until every automation is verified.
6. For rollback, disable Appliance Care and restore the original backup. Avoid running two components that claim the same domain.

## From thanhn062 Maintenance Tracker

Use its calendar registry JSON in **Import**. The importer accepts a `trackers` list at the top level or under `data` with `title`, `lifespan_days` and `last_done`. It copies the optional category, icon and notes. These tasks have no usage counters. They are placed in the general group. If this name already exists, preview marks it as a duplicate.

## From an Appliance Care export

Import the exported JSON directly. The preview validates the document before writing. Restoration creates selected appliances and skips duplicate names. A task keeps its automation reference when available. Resolve collisions by checking the new reference in the task menu. Running cycles and outdated notification buttons are discarded. CSV exports are intended for spreadsheets.

Never upload a full Home Assistant backup or `core.config_entries` through the card.

# Moving from Rayman223 Maintenance Tracker

1. Stop counting, finish any running cycle and take a full Home Assistant backup. Keep it until the new entries have been verified.
2. On a trusted local machine, extract the Home Assistant configuration. Run `python3 scripts/export_legacy.py /path/to/config/.storage > appliances.json` against the extracted copy. The script reads only configuration and appliance counters. Keep the output private.
3. Disable the old integration before installing Appliance Care. Add the integration, select Import and review the appliances. Verify dates, totals, notes, sources and thresholds before removing old entries.
4. Replace the old card type with `custom:appliance-care-card`, select the new device in the editor and remap entity IDs, services and event names in automations. The domain is now `appliance_care`. Existing IDs cannot be retained across the domain change.
5. For rollback, disable Appliance Care and restore the original backup. Never install two components sharing the old domain.

For the unrelated thanhn062 project, use its exported registry JSON directly. Its calendar tasks have no usage counters. Do not upload a full HA backup or core.config_entries to the card.

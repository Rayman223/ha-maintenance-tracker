# Contributing to Appliance Care

Use Python 3.14 and Node 22. Run the checks listed in the README and `node --test tests/*.mjs`.

## Browser checks

Install Playwright with `npm install --no-save --ignore-scripts playwright@1.66.0` and `npx playwright install chromium`. Run `node tests/browser/card.mjs` from the repository root. Set `CHROMIUM` to use an installed browser. The fixture intercepts requests, serves the bundled card and dictionaries and uses simulated Home Assistant states. Failures capture `card-failure.png`.

## Translating

Copy both English JSON files under the component, in `translations` and `frontend/translations`, to the same directories with the new language code, e.g. `es.json`. Translate values, preserving all keys and placeholders in braces. Keep user-supplied names and notes unchanged. The browser requests the base language on demand and falls back to English for missing strings. Home Assistant uses its own language for server notifications.

Edit backend English in `strings.json` and regenerate with `python scripts/build_translations.py`. Run `pytest tests/test_translations.py` and test a regional locale, unknown language, light and dark themes and keyboard navigation. New language packs need no code changes.

## Home Assistant compatibility

[Home Assistant compatibility](https://github.com/Rayman223/ha-maintenance-tracker/actions/workflows/compatibility.yml)
runs on pull requests, pushes to main and at 05:17 UTC. Use **Run workflow**
for the full matrix on demand. Only scheduled runs can write issues.

| Channel | First boot → second boot | When | Failure |
| --- | --- | --- | --- |
| Minimum from `hacs.json` | Minimum → minimum | PR, main, Monday | Fails the workflow |
| Stable | Previous monthly series → stable | PR, main, daily | Fails the workflow |
| Previous | Previous → previous | Monday | Fails the workflow |
| Beta | Stable → beta | Daily when distinct | Advisory |
| Dev | Stable → dev | Monday | Advisory |

The stable and beta tags come from the Home Assistant version service. The
previous version is the last available stable patch on PyPI before the current
monthly series. The development image moves daily. Check the actual version
printed by the browser test. The badge shows workflow status, so check the job
summary for advisory channels and pytest availability.

Each job uses the same integration revision on both boots. Chromium creates
a washer with three tasks, adds 15 cycles and records a service in English.
After a graceful stop the next container mounts the same isolated volume.
The test compares exported data and registry IDs, checks the French dashboard,
adds one cycle and reads the service note. It also checks for exceptions in
the card and annotates deprecation messages in the container logs.

To reproduce the upgrade locally, use Docker and a fresh Python environment
from the repository root. Replace the sample versions with those in the job.
Port 18123 on localhost must be free. The script creates and removes its
own Docker volume. It never uses your Home Assistant configuration.

```bash
python -m pip install 'playwright>=1.56,<2'
python -m playwright install --with-deps chromium
python scripts/compatibility/upgrade.py 2026.11.3 2026.12.2
```

The Python suite uses the exact Core release and its matching
`pytest-homeassistant-custom-component` in a separate environment. Development
requirements track newer tooling and are independent of the HACS minimum.
If the plugin lags a release, the workflow reports the gap and still runs the
browser test. A missing plugin for the minimum fails the job. Dev uses only
the container test.

Scheduled failures create or update a bot-owned issue for the affected
channel and check. Setup failures are tracked separately. A passing rerun
on the latest schedule closes the matching issue. Skipped checks and reruns
of older schedules leave it open.
The stable check name for branch protection is **Home Assistant compatibility checks**.
Repository rules control whether GitHub requires it to merge.

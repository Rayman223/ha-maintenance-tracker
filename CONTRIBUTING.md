# Contributing to Appliance Care

Use Python 3.14 and Node 22. Run the checks listed in the README and `node --test tests/*.mjs`.

## Browser checks

Install Playwright with `npm install --no-save --ignore-scripts playwright@1.66.0` and `npx playwright install chromium`. Run `node tests/browser/card.mjs` from the repository root. Set `CHROMIUM` to use an installed browser. The fixture intercepts requests, serves the bundled card and dictionaries and uses simulated Home Assistant states. Failures capture `card-failure.png`.

## Translating

Copy both English JSON files under the component, in `translations` and `frontend/translations`, to the same directories with the new language code, e.g. `es.json`. Translate values, preserving all keys and placeholders in braces. Keep user-supplied names and notes unchanged. The browser requests the base language on demand and falls back to English for missing strings. Home Assistant uses its own language for server notifications.

Edit backend English in `strings.json` and regenerate with `python scripts/build_translations.py`. Run `pytest tests/test_translations.py` and test a regional locale, unknown language, light and dark themes and keyboard navigation. New language packs need no code changes.

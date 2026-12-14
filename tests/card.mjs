import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
const tags = new Map();
const context = {
  HTMLElement: class {},
  window: {},
  customElements: {
    get: (key) => tags.get(key),
    define: (key, value) => tags.set(key, value),
  },
  Intl,
};
vm.runInNewContext(
  readFileSync(
    "custom_components/appliance_care/frontend/appliance-care-card.js",
    "utf8",
  ),
  context,
);
const Card = tags.get("appliance-care-card");
test("global counter is never inferred from the most urgent appliance", () => {
  const card = new Card();
  card._hass = { entities: { a: { device_id: "A" }, b: { device_id: "B" } } };
  assert.equal(card._deviceId([{ entity_id: "a" }, { entity_id: "b" }]), null);
  assert.equal(card._deviceId([{ entity_id: "a" }]), "A");
});
test("localization follows runtime language and falls back by key", async () => {
  context.fetch = async (url) => ({
    ok: true,
    json: async () =>
      url.includes("/es.")
        ? { tasks: "Tareas" }
        : { tasks: "Tasks", name: "Name" },
  });
  const card = new Card();
  card._render = () => {};
  await card.localize({ language: "es-MX" });
  assert.equal(card.t("tasks"), "Tareas");
  assert.equal(card.t("name"), "Name");
  await card.localize({ language: "zz" });
  assert.equal(card.t("tasks"), "Tasks");
});
test("locally filters user text without treating it as markup", () => {
  const card = new Card();
  card._hass = {
    entities: {},
    devices: {},
    config: { time_zone: "Europe/Brussels" },
  };
  card.locale = "fr-BE";
  card._strings = JSON.parse(
    readFileSync(
      "custom_components/appliance_care/frontend/translations/fr.json",
      "utf8",
    ),
  );
  const task = {
    entity_id: "sensor.x",
    state: "ok",
    attributes: {
      task: "<img> Filtre",
      category: "Cuisine",
      days_remaining: 2,
      days_limit: 30,
    },
  };
  card.filters = { search: "filtre", category: "Cuisine" };
  assert.equal(card.selected([task]).length, 1);
  assert.ok(card.row(task).includes("&lt;img&gt;"));
  assert.equal(card.hint(task), "Encore 2 jours");
});
test("compact tiles escape names and preserve the chosen item count", () => {
  const c = new Card();
  c.setConfig({ mode: "compact", count: 1 });
  c.locale = "en";
  c._strings = {};
  const t = {
    entity_id: "sensor.x",
    state: "due_soon",
    attributes: { task: "<tag>", progress: 40 },
  };
  assert.equal(c.visible([t, t]).length, 1);
  assert.ok(c.mini(t).includes("&lt;tag&gt;"));
});
test("overdue stays visible by default and user-configured windows work", () => {
  const c = new Card();
  c.setConfig({ mode: "badge" });
  const future = {
    state: "ok",
    attributes: { next_due: "2099-01-01", progress: 70 },
  };
  const old = {
    state: "overdue",
    attributes: { next_due: "2020-01-01", progress: 100 },
  };
  assert.equal(c.visible([future, old]).length, 1);
  assert.equal(c.priority(future), "medium");
  c.setConfig({ after: 14 });
  assert.equal(c.visible([old]).length, 0);
});
test("an empty dashboard always renders its summary and admin creation action", () => {
  const c = new Card();
  c.setConfig({});
  c._hass = { user: { is_admin: true }, states: {}, entities: {} };
  c.locale = "fr";
  c._strings = JSON.parse(
    readFileSync(
      "custom_components/appliance_care/frontend/translations/fr.json",
      "utf8",
    ),
  );
  assert.match(c.headerAction(), /Ajouter un entretien/);
  assert.match(c.content([]), /Aucun entretien/);
});
test("editing uses the registered update service and stable reference", async () => {
  const card = new Card();
  const calls = [];
  card._hass = { callService: (...args) => calls.push(args) };
  card.readTask = () => ({ name: "New name", limit_days: 30 });
  card.close = (saved) => assert.equal(saved, true);
  context.FormData = class {};
  await card.taskSubmit({ dataset: { kind: "edit", id: "dryer_filter" } });
  assert.deepEqual(JSON.parse(JSON.stringify(calls)), [
    [
      "appliance_care",
      "update_task",
      { task: "dryer_filter", name: "New name", limit_days: 30 },
    ],
  ]);
});
test("calendar uses the configured timezone at month boundaries", () => {
  const c = new Card();
  c._hass = { config: { time_zone: "Europe/Brussels" } };
  c.dateInput = () => "2026-04-01";
  c.locale = "en";
  const event = {
    attributes: { next_due: "2026-03-31T22:30:00Z", task: "Filter" },
  };
  assert.match(c.calendar([event]), /Filter/);
  c.month = -1;
  assert.doesNotMatch(c.calendar([event]), /Filter/);
});
test("an unreachable translation server falls back to English", async () => {
  context.fetch = async (url) => {
    if (url.includes("/it.")) throw Error("offline");
    return { ok: true, json: async () => ({ tasks: "Tasks" }) };
  };
  const c = new Card();
  await c.localize({ language: "it-IT" });
  assert.equal(c.t("tasks"), "Tasks");
});

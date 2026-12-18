import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const tags = new Map();
const context = globalThis;
Object.assign(context, {
  HTMLElement: class {},
  window: {},
  customElements: {
    get: (key) => tags.get(key),
    define: (key, value) => tags.set(key, value),
  },
  Intl,
});
await import("../custom_components/appliance_care/frontend/appliance-care-card.js");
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
test("snooze falls back for non-list settings and filters custom durations", async () => {
  const card = new Card();
  card._render = () => {};
  const defaults = ["", "1", "24", "72", "168"];
  for (const [setting, expected] of [
    [24, defaults],
    ["24", defaults],
    [{ hours: 24 }, defaults],
    [undefined, defaults],
    [[2, 0, "4", 1.5, 8760, 8761], ["", "2", "8760"]],
    [[], [""]],
  ]) {
    card.setConfig({ snooze_hours: setting });
    await card.taskAction("later", "sensor.filter");
    const options = card.panel().matchAll(/<option value="([^"]*)"/g);
    assert.deepEqual(Array.from(options, (match) => match[1]), expected);
  }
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

test("only task sensors can be actionable and statuses are plain text", () => {
  const card = new Card();
  const id = "sensor.counter";
  card.setConfig({ entities: [id] });
  const state = { entity_id: id, state: "<b>other</b>", attributes: {} };
  card._hass = {
    entities: {
      [id]: { platform: "appliance_care", translation_key: "cycles" },
    },
    states: { [id]: state },
    config: { time_zone: "Europe/Brussels" },
  };
  assert.equal(card.tasks().length, 0);
  assert.doesNotMatch(card.row(state), /<b>other/);
  card._hass.entities[id].translation_key = "task_status";
  state.state = "unavailable";
  assert.equal(card.tasks().length, 1);
});

test("a failed file selection invalidates the previously approved import", async () => {
  const card = new Card();
  card._render = () => {};
  card.rpc = async () => [{ name: "First" }];
  await card.previewImport({ text: async () => "{}" });
  assert.equal(card.previewRows.length, 1);
  await assert.rejects(card.previewImport({ text: async () => "invalid" }));
  assert.equal(card.previewRows, null);
  assert.equal(card.documentData, null);
});

test("losing admin rights clears the open journal and backup", () => {
  const c = new Card();
  c.setConfig({});
  c._render = () => {};
  c.localize = () => {};
  c._hass = { user: { id: "user", is_admin: true } };
  c.tab = "journal";
  c.result = { rows: [{}] };
  c.documentData = { appliances: [] };
  c.panel = () => "private";
  c.hass = { user: { id: "user", is_admin: false }, entities: {}, states: {} };
  assert.equal(c.result, null);
  assert.equal(c.panel, null);
  assert.equal(c.documentData, null);
  assert.equal(c.tab, "tasks");
});

test("an old admin response cannot repopulate a different session", async () => {
  const c = new Card();
  c._hass = {
    user: { id: "first", is_admin: true },
    callWS: async () => ({ appliances: [] }),
  };
  const pending = c.rpc("export");
  c._hass = { user: { id: "next", is_admin: true } };
  await assert.rejects(pending);
});

test("the translated General option targets the same entry in both languages", async () => {
  const card = new Card();
  card.catalog = [
    { id: "ordinary", name: "General", can_link_general: true },
    { id: "stable", name: "Général", general: true },
  ];
  for (const language of ["fr", "en"]) {
    card._strings = JSON.parse(
      readFileSync(
        "custom_components/appliance_care/frontend/translations/" +
          language +
          ".json",
        "utf8",
      ),
    );
    const html = card.groupOptions(card.catalog);
    assert.equal(html.match(/value="stable"/g).length, 1);
    assert.match(html, /value="ordinary"/);
    assert.doesNotMatch(html, /general_target|value="general"/);
    assert.match(
      html,
      language === "en"
        ? /value="stable"[^>]*>General · Général/
        : /value="stable"[^>]*>Général/,
    );
  }
  card.readTask = () => ({ name: "Filter", limit_days: 10 });
  card.close = () => {};
  let target;
  card._hass = {
    callService: async (_, service, data) => {
      assert.equal(service, "create_task");
      target = data.entry_id;
    },
  };
  await card.submit({
    dataset: { kind: "create" },
    elements: { entry: { value: "stable" } },
    querySelectorAll: () => [{}],
  });
  assert.equal(target, "stable");
});

test("an unmarked namesake is linked only by explicit selection", async () => {
  const card = new Card();
  card._strings = { general: "General" };
  card.catalog = [{ id: "legacy", name: "General", can_link_general: true }];
  assert.match(
    card.groupOptions(card.catalog),
    /name="general_target" required/,
  );
  const elements = {
    entry: { value: "general" },
    general_target: { value: "" },
  };
  const form = {
    dataset: { kind: "create" },
    elements,
    querySelectorAll: () => [{}],
  };
  card.readTask = () => ({ name: "Clean", limit_days: 14 });
  card.close = () => {};
  const calls = [];
  card.rpc = async (op, data) => calls.push([op, data]);
  await assert.rejects(card.submit(form));
  assert.equal(calls.length, 0);
  elements.general_target.value = "new";
  await card.submit(form);
  assert.equal(calls[0][0], "create");
  assert.equal(calls[0][1].general, true);
  elements.general_target.value = "legacy";
  await card.submit(form);
  assert.equal(calls[1][0], "batch");
  assert.equal(calls[1][1].entry_id, "legacy");
  assert.equal(calls[1][1].general, true);
});


test("pagination reuses the catalog", async () => {
  const c = new Card(), calls = [];
  c._hass = {user:{is_admin:true},callWS:async ({op}) => {calls.push(op);return [{id:"washer"}];}};
  c.tab="journal";
  c._render=()=>{};
  await c.details(true);
  await c.act("page","30");
  assert.deepEqual(calls,["list","journal","journal"]);
});

test("reuses formatters within a locale and respects timezone changes", () => {
  const card = new Card();
  card.locale="fr";
  card._hass={config:{time_zone:"UTC"}};
  const day=card.date("2026-04-01T23:00:00Z");
  card.date("2026-04-01T23:00:00Z");
  assert.equal(card.formats.size,1);
  card._hass.config.time_zone="Europe/Brussels";
  assert.notEqual(card.date("2026-04-01T23:00:00Z"),day);
});


test("reconfiguring a mounted manager rebuilds its header and filters", () => {
  const c = new Card();
  let renders = 0;
  c.localize = () => {};
  c._render = () => { renders++; };
  c.hass = {entities:{}, states:{}, user:{id:"u"}};
  c.shadowRoot = {querySelector: () => true};
  c.patchList = () => assert.fail("stale config");
  c.setConfig({title:"Changed"});
  assert.equal(renders, 2);
});

test("manager shows every active threshold and labels estimates",()=>{
  const c=new Card();
  c.setConfig({});
  c.locale="fr";
  c._hass={config:{time_zone:"Europe/Brussels"}};
  const task={state:"overdue",attributes:{next_due:"2026-03-03",estimated:true,days_limit:30,days_since_service:35,cycles_limit:5,cycles_since_service:3,hours_limit:8,hours_since_service:2}};
  const html=c.thresholds(task);
  assert.equal(html.match(/class="meter"/g).length,3);
  assert.match(html,/estimated/);
  c._strings = {hour_other:"{n} heures",hour_one:"{n} heure"};
  task.attributes.hours_limit = 0.01;
  task.attributes.hours_since_service = 0.005;
  assert.match(c.thresholds(task), /0,005 heure \/ 0,01 heure/);
  assert.match(html,/width:100%/);
  assert.equal(c.thresholds({state:"unavailable"}),"");
});

test("groups by area and isolates stored filters", () => {
  const values = new Map();
  context.localStorage = {getItem:k=>values.get(k),setItem:(k,v)=>values.set(k,v)};
  const c = new Card();
  c._render=()=>{};
  c.setConfig({preference_id:"a"});
  c._hass={user:{id:"A"},entities:{},areas:{},states:{}};
  c.loadFilters();
  c.filters={group:"area",search:"filter"};
  c.content([]);
  c._hass.user.id="B";
  c.loadFilters();
  assert.equal(c.filters.search,undefined);
  c._hass.user.id="A";
  c.loadFilters();
  assert.equal(c.filters.search,"filter");
  c.row=()=>"test";
  assert.match(c.grouped([{attributes:{}}]),/ungrouped/);
  c.filters.group = "appliance";
  c.device = t => t.id;
  c.deviceName = () => "Washer";
  assert.equal(c.grouped([{id:1},{id:2}]), "<h3>Washer</h3>test<h3>Washer</h3>test");
  c.setConfig({preference_id:"b"});
  assert.equal(c.filters.search,undefined);
});

test("device view never fetches history for non admins",async()=>{
  const c=new Card();
  c._hass={user:{is_admin:false},devices:{a:{name:"Washer"}},entities:{one:{device_id:"a"}},states:{}};
  c.tasks=()=>[{entity_id:"one",attributes:{task:"Filter"}},{entity_id:"two",attributes:{task:"Other"}}];
  c._render=()=>{};
  await c.applianceView("a");
  assert.match(c.panel(),/Filter/);
  assert.doesNotMatch(c.panel(),/Other|journal/);
  c._hass.entities.counter = {entity_id:"counter",device_id:"a",platform:"appliance_care",translation_key:"cycles"};
  c._hass.states.counter = {state:"4",attributes:{detection_mode:"threshold",cycle_in_progress:true}};
  await c.applianceView("a");
  assert.match(c.panel(),/running/);
  assert.doesNotMatch(c.panel(),/manual/);
});

test("batch handles failures, duplicates and offline tasks independently",async()=>{
  const c=new Card(), calls=[];
  const task=key=>({entity_id:key,state:"overdue",attributes:{task:key,task_ref:key}});
  c._hass={user:{id:"a"},states:{a:task("a"),b:task("b")},callService:async (_,action,d,{entity_id})=>{
    calls.push(entity_id);
    if(entity_id==="a") throw Error();
  }};
  c._render=()=>{};
  c.tasks = () => Object.values(c._hass.states);
  c.selected = rows => rows;
  c._hass.states.reused = task("reused");
  await c.batchAction("select_tasks");
  c._hass.states.reused.attributes.task_uid = "replacement";
  c.batchIds=["a","a","b","gone","reused"];
  await c.batchAction("apply_tasks","mark_serviced");
  assert.deepEqual(calls,["a","b"]);
  assert.match(c.panel(),/error.*saved.*unavailable.*unavailable/);
});

test("actionable errors preserve the form and focus the missing field",async()=>{
  const c=new Card();
  let focused=false;
  const status={isConnected:true,classList:{add(){},remove(){}}};
  c.shadowRoot={querySelector:()=>status};
  await c.run(()=>{throw {code:"missing_limit",field:{focus:()=>focused=true}};});
  assert.equal(focused,true);
  assert.equal(status.textContent,"missing_limit");
  assert.equal(c.errorLabel({code:"unauthorized"}),"denied");
  assert.equal(c.errorLabel({code:"connection_lost"}),"offline");
  await c.run(async()=>{});
  assert.equal(status.textContent,"");
});

test("new tasks cannot target archived appliances", () => {
  const c = new Card();
  c.catalog = [{id:"old",name:"Washer",archived:true,can_link_general:true},
    {id:"group",name:"Retired",archived:true,general:true}];
  const html = c.groupOptions(c.catalog);
  assert.doesNotMatch(html, /Washer|Retired|value="general"/);
  assert.match(html, /value="new"/);
});

test("grouping templates preserves an empty category", () => {
  const c = new Card();
  c.library = [{name:"Test filter",category:"",limit_days:5}];
  assert.match(c.templates(), /Test filter/);
  assert.equal(c.presets.at(-1).category,"");
});

test("editor and manager load through the same module graph", () => {
  const Editor = tags.get("appliance-care-card-editor");
  const editor = new Editor();
  editor.setConfig({ mode: "compact" });
  assert.equal(editor.config.mode, "compact");
  assert.equal(typeof Card.prototype.templates, "function");
});

/**
 * Appliance Care card.
 *
 * Shipped and registered by the `appliance_care` integration, so there is
 * no Lovelace resource to add by hand. Written as a plain custom element on
 * purpose: no build step, no bundled dependencies, and the file you read is the
 * file Home Assistant serves.
 */

const CARD_TAG = "appliance-care-card";
const EDITOR_TAG = "appliance-care-card-editor";
const VERSION = "0.2.0-beta.2";

const PLATFORM = "appliance_care";
const TASK_KEY = "task_status";
const COUNTER_KEY = "cycles";

const STATUS_ORDER = { overdue: 0, due_soon: 1, ok: 2 };
const isUnavailable = (state) =>
  !state || state.state === "unavailable" || state.state === "unknown";

/**
 * Entities are found through the registry rather than by sniffing attributes:
 * an unavailable entity keeps its registry entry but loses every attribute, and
 * a card that vanishes exactly when something is wrong is the opposite of
 * useful.
 */
const registryIds = (hass, translationKey) =>
  Object.values(hass.entities || {})
    .filter(
      (entry) =>
        entry.platform === PLATFORM && entry.translation_key === translationKey,
    )
    .map((entry) => entry.entity_id);

/** Fallback for the rare case where the registry is not exposed to the card. */
const sniffedTaskIds = (hass) =>
  Object.values(hass.states)
    .filter(
      (state) =>
        state.entity_id.startsWith("sensor.") &&
        state.attributes &&
        typeof state.attributes.task === "string" &&
        typeof state.attributes.progress === "number",
    )
    .map((state) => state.entity_id);

// Keep all module URLs tied to the integration release.
const [{ localization }, { api }, { forms }, { views }, { createEditor }] =
  await Promise.all(
    ["localization", "api", "forms", "views", "editor"].map(
      (name) => import(`./modules/${name}.js?v=${VERSION}`),
    ),
  );

// Home Assistant may replace the native registry while booting. Define the
// classes only after its root has registered with the final registry.
function registerCards() {
  const esc = (value) =>
    String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#39;");
  const icon = (name) => `<ha-icon icon="${esc(name)}"></ha-icon>`;
  const option = (value, label, selected) =>
    `<option value="${esc(value)}" ${value === selected ? "selected" : ""}>${esc(label)}</option>`;
  const button = (action, label, id = "", cls = "") =>
    `<button type="button" class="${cls}" data-action="${action}" data-id="${esc(id)}"${action === "priority" || action === "tab" ? ' aria-pressed="' + (cls === "active") + '"' : ""}>${label}</button>`;
  const unique = (values) => [...new Set(values.filter(Boolean))];
  const download = (name, content, type) => {
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([content], { type }));
    a.download = name;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 1000);
  };
  const csvCell = (value) =>
    '"' +
    String(value ?? "")
      .replace(/^[\s]*[=+@-]/, (m) => "'" + m)
      .replaceAll('"', '""') +
    '"';
  const css = `
 .tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(126px,100%),1fr));gap:10px}
 .tile{display:flex;flex-direction:column;align-items:center;text-align:center;gap:6px;border-radius:16px;padding:12px;overflow-wrap:anywhere;min-width:0}
 .tile>*{max-width:100%}.tile .meter{width:100%}
 .tile.badge{flex-direction:row;gap:6px;padding:3px 8px;border-radius:30px}
 .tile .plain{color:var(--tone);text-align:center;min-width:36px}
 .dial{display:inline-grid;place-items:center;width:58px;aspect-ratio:1;border-radius:100%;background:conic-gradient(var(--tone) var(--pct),var(--line) 0)}
 .dial>span{display:grid;place-items:center;background:var(--face);width:calc(100% - 9px);aspect-ratio:1;border-radius:50%}
 .badge .dial{width:38px}.badge .dial>span{width:calc(100% - 6px)}
 .sr{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
 :host{display:block;--accent:var(--primary-color,#00796b);--ink:var(--primary-text-color,#20292b);--line:var(--divider-color,#dce1e0);--sub:var(--secondary-text-color,#627173);--paper:var(--card-background-color,#fff);--soft:color-mix(in srgb,var(--accent) 7%,var(--paper))}
 *{box-sizing:border-box}
 ha-card{display:block;padding:18px;color:var(--ink);font:inherit;container-type:inline-size}
 :host([hidden]),[hidden],.message:empty{display:none!important}.stack,form,fieldset{display:grid;gap:12px;min-width:0}
 .line,nav,header,footer{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
 header,footer{justify-content:space-between}
 h2,h3,p{margin:0;overflow-wrap:anywhere}h2{font-size:1.28rem;font-weight:600;letter-spacing:-.03em}h3{font-size:1rem}
 button,input,select,textarea{font:inherit;color:inherit;min-width:0;border:1px solid var(--line);border-radius:11px;padding:10px;background:var(--paper)}
 button{font-weight:550;cursor:pointer;min-height:40px;line-height:1.3}
 button:hover,button.active,.summary{background:var(--soft);color:var(--accent)}
 button:focus-visible,input:focus,select:focus{outline:2px solid var(--accent);outline-offset:1px}
 button.primary{color:var(--text-primary-color,#fff);background:var(--accent);border-color:transparent}
 button:disabled{opacity:.55;cursor:default}
 button.plain{background:none;border:none;padding:4px;text-align:left;overflow-wrap:anywhere}
 nav{gap:4px;border-bottom:1px solid var(--line);padding-bottom:8px}
 nav button{border:0;font-size:.86em;padding:8px;flex:1}
 input:not([type=checkbox]),textarea,select{width:100%;max-width:100%}
 input[type=checkbox]{accent-color:var(--accent);width:18px;height:18px;vertical-align:middle}
 label{font-size:.92em;display:block}label input,label select,label textarea{margin-top:5px}
 fieldset{border:1px solid var(--line);border-radius:12px}
 .grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(126px,100%),1fr));gap:8px}
 .filters{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}
 .filters input{grid-column:1/-1}
 .priorities{display:flex;flex-wrap:wrap;gap:4px;justify-content:space-between}
 .priorities button{padding:4px 6px;font-size:.85em;border:none;background:transparent;color:var(--sub)}
 .priorities button:is(.active,:hover){background:var(--soft);color:var(--accent);box-shadow:inset 0 0 0 1px var(--accent)}
 button[data-action=done]:not(.plain){background:var(--soft);color:var(--accent);border-color:transparent}
 details>summary{cursor:pointer;padding:9px 0}
 .summary{display:grid;grid-template-columns:repeat(3,1fr);padding:10px;border-radius:14px;gap:4px}
 .summary button{color:var(--ink);font-size:.85em;background:none;border:1px solid transparent;padding:4px}
 .summary .active{border-color:var(--accent)}
 .summary strong{font-size:1.6em;display:block;color:var(--tone)}
 article{padding:14px 0;border-bottom:1px solid var(--line);display:grid;gap:7px;overflow-wrap:anywhere}
 .grow{flex:1;min-width:100px}
 .label,small,summary{font-size:.86em;color:var(--sub)}
 .pill{color:var(--tone);font-weight:600;font-size:.84em}
 .meter{height:6px;border-radius:6px;background:var(--line);overflow:hidden}
 .meter i{height:100%;display:block;background:var(--tone)}
 .message{color:var(--accent);font-weight:600}
 .error{color:var(--error-color,#b42720)}
 .bars{display:flex;align-items:end;gap:2px;height:100px}
 .bars span{background:var(--accent);flex:1;min-height:2px;border-radius:3px}
 .muted{color:var(--sub);padding:16px 0}
 .actions{display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end}
 .actions button{font-size:.9em}
 @container (max-width:350px){.summary{padding:5px}nav button{font-size:.8em}button{padding:8px}.actions{justify-content:start}}
`;

  const defaults = {
    before: 3,
    mode: "manager",
    count: 8,
    show_counter: true,
    show_progress: true,
    show_name: true,
    show_age: true,
    show_summary: true,
    tile_background: true,
    circular: true,
  };
  const Localized = localization(VERSION);
  const helpers = {
    esc,
    icon,
    button,
    option,
    unique,
    PLATFORM,
    isUnavailable,
    STATUS_ORDER,
  };
  const Editor = createEditor(Localized, defaults, PLATFORM);
  const CardViews = views(forms(api(Localized), helpers), helpers);
  class ApplianceCard extends CardViews {
    static getConfigElement() {
      return document.createElement(EDITOR_TAG);
    }
    static getStubConfig() {
      return { type: "custom:" + CARD_TAG };
    }
    _config = {};
    filters = {};
    tab = "tasks";
    offset = 0;
    period = 30;
    month = 0;
    catalog = [];
    getCardSize() {
      return 3 + (this.visibleCount || 1);
    }
    setConfig(config) {
      if (config.entities && !Array.isArray(config.entities))
        throw new TypeError("entities");
      this._config = { ...defaults, ...config };
      this.preferenceKey = null;
      this.registry = null;
      this.filters = {};
      this.panel = null;
      this.tab = "tasks";
      this.result = null;
      this.appliance = null;
      if (this._hass) this.hass = this._hass;
    }
    set hass(hass) {
      const old = this._hass;
      if (
        old &&
        (old.user?.id !== hass.user?.id ||
          (old.user?.is_admin && !hass.user?.is_admin))
      ) {
        this.panel = null;
        this.library = this.presets = [];
        this.pendingRecord = null;
        this.catalog = [];
        this.result =
          this.documentData =
          this.previewRows =
          this.settingsEntry =
            null;
        this.tab = "tasks";
        this.message = this.query = "";
      }

      this._hass = hass;
      this.loadFilters();
      this.localize(hass);
      if (old?.entities !== hass.entities || old?.devices !== hass.devices) this.catalog = [];
      const rebuild = this.registry !== hass.entities || !this.ids;
      if (rebuild) {
        this.registry = hass.entities;
        this.ids = registryIds(hass, TASK_KEY);
        this.counters = registryIds(hass, COUNTER_KEY);
        this.related = Object.values(hass.entities || {})
          .filter(
            (e) => e.platform === PLATFORM && e.entity_id.startsWith("sensor."),
          )
          .map((e) => e.entity_id);
      } else if (
        old?.devices === hass.devices &&
        (this.filters.group !== "area" || old.areas === hass.areas) &&
        old.user === hass.user &&
        this.related.length &&
        [
          ...this.related,
          ...(this._config.entities || []),
          this._config.counter_entity,
        ].every((id) => old.states[id] === hass.states[id])
      )
        return;
      if (!rebuild && old && old.entities === hass.entities && old.devices === hass.devices &&
          old.user === hass.user && old.config === hass.config &&
          this.shadowRoot?.querySelector("[data-rows]") && this.patchList()) {
        const tasks = this.tasks();
        const heading = this.shadowRoot.querySelector("header h2");
        heading.textContent = this._config.title ?? (this.deviceName(this._deviceId(tasks)) || this.t("tasks"));
        const template = document.createElement("template");
        template.innerHTML = this.controls(tasks);
        for (const selector of [".summary", ".priorities", "[data-filter=device]", "[data-filter=category]"]) {
          const next = template.content.querySelector(selector);
          const prior = this.shadowRoot.querySelector(selector);
          if (prior && next && prior.outerHTML !== next.outerHTML) prior.replaceWith(next);
        }
        const footer = this.shadowRoot.querySelector("footer");
        if (footer) footer.outerHTML = this.footer(tasks);
        else this.shadowRoot.querySelector(".stack > .actions:last-child")?.insertAdjacentHTML("beforebegin", this.footer(tasks));
        return;
      }
      if (!this.panel) this._render();
    }
    _deviceId(tasks) {
      if (this._config.device) return this._config.device;
      const ids = tasks.map(
        (t) => this._hass.entities?.[t.entity_id]?.device_id,
      );
      return ids.length && ids.every((id) => id === ids[0]) ? ids[0] : null;
    }
    deviceName(id) {
      const d = this._hass.devices?.[id];
      return d?.name_by_user || d?.name || "";
    }
    device(t) {
      return this._hass.entities?.[t.entity_id]?.device_id;
    }
    isTask(state) {
      const entry = this._hass.entities?.[state.entity_id];
      if (entry?.platform && entry.platform !== PLATFORM) return false;
      if (entry?.translation_key) return entry.translation_key === TASK_KEY;
      return (
        Boolean(state.attributes.task_ref) ||
        (typeof state.attributes.task === "string" &&
          typeof state.attributes.progress === "number")
      );
    }
    tasks() {
      const h = this._hass;
      const ids = this._config.entities?.length
        ? unique(this._config.entities)
        : this.ids.length
          ? this.ids
          : this.related.length
            ? this.related.filter((id) => h.states[id]?.attributes?.task_ref)
            : sniffedTaskIds(h);
      return ids
        .map((id) => h.states[id])
        .filter(
          (t) =>
            t &&
            this.isTask(t) && !t.attributes.archived &&
            (!this._config.device || this.device(t) === this._config.device),
        )
        .sort(
          (a, b) =>
            (STATUS_ORDER[a.state] ?? 9) - (STATUS_ORDER[b.state] ?? 9) ||
            (b.attributes.progress || 0) - (a.attributes.progress || 0),
        );
    }
    loadFilters() {
      const user = this._hass.user?.id;
      const key = user ? "appliance_care:" + JSON.stringify([
        user, globalThis.location?.pathname, this._config.preference_id || this._config
      ]) : null;
      if (key === this.preferenceKey) return;
      this.preferenceKey = key;
      this.filters = {};
      if (!key) return;
      try {
        const saved = JSON.parse(localStorage.getItem(key));
        for (const k of ["device","category","priority","state","search","group"])
          if (typeof saved?.[k] === "string") this.filters[k] = saved[k];
      } catch { /* Storage is optional in private browsing. */ }
    }
    grouped(rows) {
      const groups = new Map();
      for (const t of rows) {
        const id = this.device(t);
        const area = this._hass.entities?.[t.entity_id]?.area_id ||
          this._hass.devices?.[id]?.area_id;
        const key = this.filters.group;
        const label = key === "appliance" ? this.deviceName(id) :
          key === "category" ? t.attributes.category :
          key === "area" ? this._hass.areas?.[area]?.name :
          key === "urgency" ? this.t(this.priority(t)) : "";
        const group = key ? label || this.t("ungrouped") : "";
        const identity = key === "appliance" ? id : key === "area" ? area : group;
        if (!groups.has(identity)) groups.set(identity, {label: group, items: []});
        groups.get(identity).items.push(this.row(t));
      }
      return [...groups.values()].map(({label, items}) =>
        (label ? `<h3>${esc(label)}</h3>` : "") + items.join("")).join("");
    }
    selected(tasks) {
      const f = this.filters;
      return tasks.filter(
        (t) =>
          (!f.priority || this.priority(t) === f.priority) &&
          (!f.device || this.device(t) === f.device) &&
          (!f.category || t.attributes.category === f.category) &&
          (!f.state || t.state === f.state) &&
          [
            t.attributes.task,
            this.deviceName(this.device(t)),
            t.attributes.category,
            t.attributes.instructions,
          ]
            .join(" ")
            .toLowerCase()
            .includes((f.search || "").toLowerCase()),
      );
    }
    saveFilters(tasks) {
      const f = this.filters;
      if (tasks.length && !tasks.some(isUnavailable)) {
        if (f.device && !tasks.some(t => this.device(t) === f.device)) delete f.device;
        if (f.category && !tasks.some(t => t.attributes.category === f.category)) delete f.category;
      }
      if (this.preferenceKey) {
        try { localStorage.setItem(this.preferenceKey, JSON.stringify(f)); }
        catch { /* The current session can still use filters. */ }
      }
    }
    patchList() {
      const root = this.shadowRoot;
      const list = root?.querySelector("[data-rows]");
      if (!list || this.mode !== "manager" || this.tab !== "tasks" || this.panel)
        return false;
      const tasks = this.tasks();
      this.saveFilters(tasks);
      const rows = this.selected(tasks);
      this.visibleCount = rows.length;
      const selection = root.querySelector("[data-selection]");
      if (selection) selection.hidden = !rows.length;
      if (this.filters.group) {
        const html = this.grouped(rows) || `<p class="muted">${this.t("empty")}</p>`;
        if (list.rendered !== html) list.innerHTML = list.rendered = html;
        return true;
      }
      const old = new Map([...list.children].map(el => [el.dataset.id, el]));
      const keep = new Set(rows.map(t => t.entity_id));
      for (const [id, el] of old) if (!keep.has(id)) el.remove();
      for (const [i,t] of rows.entries()) {
        const html = this.row(t);
        let el = old.get(t.entity_id);
        if (!el || el.rendered !== html) {
          const template = document.createElement("template");
          template.innerHTML = html;
          el?.remove();
          el = template.content.firstElementChild;
          el.dataset.id = t.entity_id;
          el.rendered = html;
        }
        if (list.children[i] !== el)
          list.insertBefore(el, list.children[i] || null);
      }
      if (!rows.length) list.innerHTML = `<p class="muted">${this.t("empty")}</p>`;
      return true;
    }
    _render() {
      if (!this._hass || !this._strings.tasks) return;
      if (/^#[0-9a-f]{6}$/i.test(this._config.accent))
        this.style.setProperty("--accent", this._config.accent);
      else this.style.removeProperty("--accent");
      if (!this.shadowRoot) {
        const root = this.attachShadow({ mode: "open" });
        root.addEventListener("click", (event) => {
          const b = event.target.closest("[data-action]");
          if (b) this.run(() => this.act(b.dataset.action, b.dataset.id));
        });
        root.addEventListener("input", (e) => this.onInput(e.target));
        root.addEventListener("change", (e) => this.onChange(e.target));
        root.addEventListener("submit", (e) => {
          e.preventDefault();
          this.run(() => this.submit(e.target));
        });
        root.addEventListener("keydown", (e) => {
          if (e.key === "Escape" && this.panel) this.close();
        });
      }
      const tasks = this.tasks(),
        root = this.shadowRoot;
      if (this.panel || this.mode === "manager") {
        this.hidden = false;
        root.innerHTML = `<style>${css}</style><ha-card><div class="stack"><header><h2>${esc(this._config.title ?? (this.deviceName(this._deviceId(tasks)) || this.t("tasks")))}</h2>${this.panel ? "" : this.headerAction()}</header><div role="status" class="message">${esc(this.message)}</div>${this.panel ? this.panel() : this.navigation() + this.content(tasks)}</div></ha-card>`;
      } else {
        const visible = this.visible(tasks);
        this.visibleCount = visible.length;
        this.hidden = !visible.length && !this.preview;
        root.innerHTML = `<style>${css}</style><ha-card><div role="status" class="message">${esc(this.message)}</div><div class="${this.mode === "badge" ? "line" : "tiles"}">${visible.map((t) => this.mini(t)).join("") || this.t("empty")}</div></ha-card>`;
      }
      this.patchList();
      this.bindFields();
    }
    onInput(el) {
      const draft = el.closest("[data-task]");
      if (draft) draft.dataset.modified = "1";
      if (el.dataset.filter === "search") {
        this.filters.search = el.value;
        this.patchList();
      }
      if (el.dataset.view === "query") {
        this.query = el.value;
        this.offset = 0;
      }
      this.taskPreview(el);
    }
    onChange(el) {
      if (el.name === "batch") {
        const root = this.shadowRoot;
        root.querySelector("[data-count]").textContent =
          root.querySelectorAll("[name=batch]:checked").length + " / " + root.querySelectorAll("[name=batch]").length;
        return;
      }
      if (el.name === "settingsDevice")
        return this.run(() => this.taskAction("settings", el.value));
      if (el.dataset.filter && el.dataset.filter !== "search") {
        this.filters[el.dataset.filter] = el.value;
        this._render();
      }
      if (el.dataset.view === "appliance") {
        this.appliance = el.value;
        this.offset = 0;
        this.run(() => this.details());
      }
      if (el.name === "templates_file" && el.files[0])
        return this.run(async () => {
          const doc = JSON.parse(await el.files[0].text());
          if (doc.format !== "appliance_care_templates" || doc.version !== 1 ||
              !Array.isArray(doc.templates)) throw Error();
          await this.rpc("templates",{templates:doc.templates});
          return this.act("library");
        });
      if (el.type === "file" && el.files[0])
        return this.run(() => this.previewImport(el.files[0]));
      this.changedField(el);
    }
    async previewImport(file) {
      this.documentData = null;
      this.previewRows = null;
      this._render();
      let document;
      try {
        document = JSON.parse(await file.text());
      } catch {
        throw Object.assign(Error(), {code:"invalid_backup"});
      }
      const rows = await this.rpc("preview", {
        document,
        group: this.t("general"),
      });
      this.documentData = document;
      this.previewRows = rows;
      this._render();
    }
    errorLabel(error) {
      if (this._hass?.connected === false) return "offline";
      const code = error?.code;
      if (["missing_name","missing_limit","invalid_backup","future_date"].includes(code))
        return code;
      if (["unauthorized","forbidden","unauthorized_user"].includes(code)) return "denied";
      if (["connection_lost","disconnected","timeout"].includes(code)) return "offline";
      return code === "invalid_data" ? "invalid" : "error";
    }
    async run(fn) {
      if (this.busy) return;
      this.busy = true;
      this.message = "";
      const status = this.shadowRoot.querySelector("[role=status]");
      status.classList.remove("error");
      status.textContent = this.t("loading");
      try {
        await fn();
        if (status.isConnected) status.textContent = this.message || "";
      } catch (error) {
        const target = this.shadowRoot.querySelector("[role=status]");
        target.classList.add("error");
        target.textContent = this.t(this.errorLabel(error));
        error?.field?.focus?.();
      } finally {
        this.busy = false;
      }
    }
    close(saved = false) {
      this.panel = null;
      this.message = saved ? this.t("saved") : "";
      this._render();
    }
    async act(action, id) {
      switch (action) {
        case "library": {
          const items = this.library = await this.rpc("templates");
          this.panel = () => `<h3>${this.t("library")}</h3>
            ${button("new_template",this.t("save_template"))}
            ${items.map((t,i)=>`<header>${esc(t.name)} ${button("edit_template",this.t("edit"),i)} ${button("remove_template",this.t("delete"),i)}</header>`).join("")}
            ${button("download_templates",this.t("download"))}
            <label>${this.t("import")}<input type="file" name="templates_file" accept=".json"></label>
            ${button("cancel",this.t("back"))}`;
          return this._render();
        }
        case "download_templates":
          return download("templates.json",JSON.stringify({format:"appliance_care_templates",version:1,templates:this.library}),"application/json");
        case "remove_template":
        case "new_template":
        case "save_template":
        case "edit_template": {
          const t = action === "save_template" ?
            this.catalog.flatMap(e=>e.tasks).find(t=>t.sensor===id).config :
            action === "new_template" ? {} : this.library[+id];
          const prior = action === "edit_template" ? t.name : "";
          this.panel = () => `<form data-kind="template" data-id="${esc(prior)}">
            ${action === "remove_template" ? this.t("delete")+" · "+esc(t.name)+
            `<input type="hidden" name="remove" value="${esc(t.name)}">` : this.taskFields(t,true)}
            ${this.submitButtons()}</form>`;
          return this._render();
        }
        case "appliance_view":
          return this.applianceView(id);
        case "info":
          this.dispatchEvent(
            new CustomEvent("hass-more-info", {
              detail: { entityId: id },
              bubbles: true,
              composed: true,
            }),
          );
          return;
        case "reset_filters":
          this.filters = {};
          break;
        case "priority":
          this.filters.state = "";
          this.filters.priority = this.filters.priority === id ? "" : id;
          break;
        case "state":
          this.filters.priority = "";
          this.filters.state = this.filters.state === id ? "" : id;
          break;
        case "tab":
          this.tab = id;
          this.offset = 0;
          this.result = null;
          if (["statistics", "journal"].includes(id)) return this.details(true);
          break;
        case "compare":
          this.result = await this.rpc("comparisons",{period:id});
          this.tab="comparisons";
          break;
        case "period":
          this.period = +id;
          return this.details();
        case "undo_record":
        case "edit_record":
          return this.editRecord(+id,action === "undo_record");
        case "refresh":
          this.offset = 0;
          return this.details();
        case "page":
          this.offset += Number(id);
          return this.details();
        case "vacation_all": {
          const until = this.shadowRoot.querySelector("[name=vacation_until]").value;
          await this.rpc("settings",{entry_id:this.settingsEntry.id,all:true,
            settings:{vacation_until:until || null}});
          return this.close(true);
        }
        case "month":
          this.month += Number(id);
          break;
        case "cancel":
          return this.close();
        case "select_tasks":
        case "review_tasks":
        case "apply_tasks":
          return this.batchAction(action,id);
        case "cycle":
          await this._hass.callService(
            PLATFORM,
            "add_cycles",
            { count: 1 },
            { entity_id: id },
          );
          return this.close(true);
        case "done":
          return this.serviceDialog(id);
        case "archives": {
          if (id) {
            const [entry_id,key,archived] = JSON.parse(id);
            await this.rpc("archive",{entry_id,key,archived});
          }
          const entries = await this.refreshCatalog();
          const toggle = (a, t) => {
            const archived = t ? t.archived : a.archived;
            return button("archives",this.t(archived ? "reactivate" : "archive"),
              JSON.stringify([a.id,t?.key ?? null,!archived]));
          };
          this.panel = () => `<h3>${this.t("archives")}</h3>` + entries.map(a =>
            `<header><b>${esc(a.name)}</b>${toggle(a)}</header>` +
            a.tasks.map(t => `<div class="line">${esc(t.config.name)} ${toggle(a,t)}</div>`).join("")
          ).join("") + button("cancel",this.t("back"));
          return this._render();
        }
        case "download":
        case "csv": {
          const data = await this.rpc("export");
          if (action === "download")
            download(
              "appliance-care.json",
              JSON.stringify(data, null, 2),
              "application/json",
            );
          else {
            const cols = [
              "appliance",
              "name",
              "date",
              "cycles",
              "hours",
              "part",
              "note",
              "cost",
              "currency",
            ];
            const rows = [cols];
            for (const a of data.appliances)
              for (const task of a.tasks)
                for (const record of task.state.history)
                  rows.push([
                    a.name,
                    task.name,
                    ...cols.slice(2).map((k) => record[k]),
                  ]);
            download(
              "appliance-care.csv",
              rows.map((r) => r.map(csvCell).join(",")).join("\r\n"),
              "text/csv",
            );
          }
          return;
        }
        case "backups": {
          if (id) {
            const data = await this.rpc("backups",{id});
            return download("appliance-care-"+id+".json",JSON.stringify(data),"application/json");
          }
          const s = await this.rpc("backups");
          this.panel = () => `<form data-kind="backups"><h3>${this.t("backups")}</h3>
            ${s.failed ? this.t("backup_failed") : ""}
            <select name="days" aria-label="${this.t("backups")}">
              ${[0,1,7,30].map(n=>option(n,n?this.unit(n,"day"):this.t("off"),s.days)).join("")}
            </select>
            ${this.field("keep",s.keep,"number","min=1 max=30 required")}
            ${s.files.map(v=>button("backups",this.t("download")+" · "+this.date(v.date),v.id)).join("")}
            ${this.submitButtons()}</form>`;
          return this._render();
        }
        case "import":
          this.previewRows = null;
          this.panel = () =>
            `<input type="file" accept=".json">${(this.previewRows || []).map((a, i) => `<label><input type="checkbox" data-index="${i}" ${a.duplicate ? "disabled" : "checked"}>${esc(a.name)} (${a.count}) ${a.duplicate ? this.t("exists") : ""}</label>`).join("")}<footer>${button("cancel", this.t("cancel"))}${this.previewRows ? button("restore", this.t("restore")) : ""}</footer>`;
          break;
        case "restore": {
          const selected = [
            ...this.shadowRoot.querySelectorAll("[data-index]:checked"),
          ].map((e) => this.previewRows[e.dataset.index].name);
          if (!selected.length) throw Error();
          const restored = await this.rpc("restore", {
            selected,
            document: this.documentData,
            group: this.t("general"),
          });
          if (restored !== selected.length) throw Error();
          return this.close(true);
        }
        default:
          return this.extra(action, id);
      }
      this._render();
    }
  }
  if (!customElements.get(CARD_TAG))
    customElements.define(CARD_TAG, ApplianceCard);
  if (!customElements.get(EDITOR_TAG))
    customElements.define(EDITOR_TAG, Editor);
  window.customCards = window.customCards || [];
  if (!window.customCards.some((card) => card.type === CARD_TAG))
    window.customCards.push({
      type: CARD_TAG,
      name: "Appliance Care",
      preview: true,
      documentationURL: "https://github.com/Rayman223/ha-maintenance-tracker",
    });
}
if (typeof document === "undefined" || customElements.get("home-assistant"))
  registerCards();
else {
  const started = Date.now();
  const wait = () => {
    if (customElements.get("home-assistant") || Date.now() - started > 10000)
      registerCards();
    else setTimeout(wait, 30);
  };
  wait();
}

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
const VERSION = "0.2.0-beta.1";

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

const languages = new Map();
function dictionary(language) {
  if (!languages.has(language)) {
    const url =
      "/appliance_care/translations/" +
      encodeURIComponent(language) +
      ".json?v=" +
      VERSION;
    languages.set(
      language,
      fetch(url)
        .then((response) => {
          if (response.ok) return response.json();
          if (language === "en") throw Error("Missing English dictionary");
          return {};
        })
        .catch((error) => {
          languages.delete(language);
          if (language === "en") throw error;
          return {};
        }),
    );
  }
  return languages.get(language);
}
// Home Assistant may replace the native registry while booting. Define the
// classes only after its root has registered with the final registry.
function registerCards() {
  class Localized extends HTMLElement {
    _strings = {};
    async localize(hass) {
      const locale = hass.selectedLanguage || hass.language || "en";
      if (this.locale === locale) return;
      this.locale = locale;
      const base = locale.toLowerCase().split("-")[0];
      try {
        const [english, translated] = await Promise.all([
          dictionary("en"),
          dictionary(base),
        ]);
        if (this.locale !== locale) return;
        this._strings = { ...english, ...translated };
      } catch {
        languages.clear();
        this.locale = null;
        return;
      }
      this._render();
    }
    t(key, vars = {}) {
      return (
        Object.hasOwn(this._strings, key) ? this._strings[key] : key
      ).replace(/{(\w+)}/g, (_, k) => vars[k] ?? "");
    }
    formats = new Map();
    formatter(kind, locale, options) {
      const key = JSON.stringify([kind, locale, options]);
      if (!this.formats.has(key)) {
        if (this.formats.size >= 32) this.formats.clear();
        this.formats.set(key, new Intl[kind](locale, options));
      }
      return this.formats.get(key);
    }
    unit(value, kind, precision = 1) {
      const scale = 10 ** precision;
      const n = Math.round(Math.abs(value) * scale) / scale;
      const suffix = this.formatter("PluralRules", this.locale).select(n);
      const key = kind + "_" + suffix;
      return this.t(this._strings[key] ? key : kind + "_other", {
        n: n.toLocaleString(this.locale),
      });
    }
  }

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
  class ApplianceCard extends Localized {
    priority(t) {
      if (isUnavailable(t)) return "unavailable";
      const p = t.attributes.progress || 0;
      return t.state === "overdue"
        ? "critical"
        : p >= 80
          ? "high"
          : p >= 60
            ? "medium"
            : "low";
    }
    tone(t) {
      return (
        {
          low: "var(--success-color,#168456)",
          medium: "#aa8200",
          high: "#ce6600",
          critical: "var(--error-color,#c34234)",
        }[this.priority(t)] || "var(--sub)"
      );
    }
    visible(tasks) {
      const c = this._config;
      return tasks
        .filter((t) => {
          if (isUnavailable(t)) return true;
          const due = t.attributes.next_due;
          if (t.state === "overdue") {
            if (!due || c.after == null || c.after === "") return true;
            return this.daysTo(due) >= -Number(c.after);
          }
          if (c.only_due) return false;
          return due ? this.daysTo(due) <= c.before : t.state === "due_soon";
        })
        .slice(0, Math.max(1, Math.min(8, c.count)));
    }
    daysTo(value) {
      const date = this.formatter("DateTimeFormat", "sv-SE", {
        timeZone: this._hass?.config?.time_zone,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
      });
      return (
        (Date.parse(date.format(new Date(value))) -
          Date.parse(date.format(new Date()))) /
        86400000
      );
    }
    get mode() {
      return this._config.mode || "manager";
    }
    dial(t) {
      const n = Math.max(0, Math.min(100, Number(t.attributes.progress) || 0));
      return `<span class="dial" style="--pct:${n}%;--face:${this._config.dial_background ? "var(--soft)" : "var(--paper)"}" role="img" aria-label="${n}%"><span>${icon(t.attributes.task_icon || "mdi:wrench")}</span></span>`;
    }
    mini(t) {
      const c = this._config,
        a = t.attributes,
        id = t.entity_id,
        badge = this.mode === "badge";
      const n = Math.round(a.progress || 0);
      const usage = ["cycles", "hours", "days"]
        .filter((k) => a[k + "_limit"])
        .map(
          (k) =>
            this.unit(a[k + "_since_service"] || 0, k.slice(0, -1)) +
            " / " +
            a[k + "_limit"],
        )
        .join(" · ");
      const label = a.task || a.friendly_name || id;
      const title = esc(label + " · " + this.hint(t));
      const symbol =
        c.circular && c.show_progress
          ? this.dial(t)
          : icon(a.task_icon || "mdi:wrench");
      const controls = isUnavailable(t)
        ? ""
        : button(
            "done",
            icon("mdi:check") +
              `<span class="sr">${this.t("done")} ${esc(label)}</span>`,
            id,
            "plain",
          );
      return `<div class="tile ${badge ? "badge" : ""}" style="--tone:${this.tone(t)};background:${c.tile_background ? "var(--soft)" : "transparent"}">
   <button class="plain" type="button" title="${title}" aria-label="${title}" data-action="info" data-id="${esc(id)}">${symbol}</button>
   ${c.show_progress ? `<b style="color:var(--tone)">${isUnavailable(t) ? this.t("unavailable") : n + "%"}</b>` : ""}
   ${!c.circular && c.show_progress ? `<div class="meter"><i style="width:${n}%"></i></div>` : ""}
   ${!badge && c.show_name ? `<strong>${esc(label)}</strong>` : ""}
   ${!badge && c.show_age ? `<small>${esc(usage)}</small>` : ""}
   ${!badge && c.show_summary ? `<small>${esc(this.hint(t))}</small>` : ""}
   ${!badge && c.show_notes ? `<small>${esc(a.instructions)}</small>` : ""}
   ${!badge && c.show_urgency ? `<span class="pill">${this.t(this.priority(t))}</span>` : ""}${controls}</div>`;
    }
    async batchAction(action, id) {
      if (action === "select_tasks") {
        const rows = this.selected(this.tasks()).filter(t => !isUnavailable(t));
        this.batchSelection = new Map(rows.map(t => [t.entity_id, {
          uid: t.attributes.task_uid, ref: t.attributes.task_ref, device: this.device(t), label: this.batchLabel(t.entity_id),
        }]));
        this.panel = () => `<h3>${this.t("select_tasks")}</h3>` + rows.map(t =>
          `<label><input type="checkbox" name="batch" value="${esc(t.entity_id)}">
          ${esc(this.deviceName(this.device(t)))} · ${esc(t.attributes.task)}</label>`).join("") +
          `<output data-count>0 / ${rows.length}</output>` +
          button("review_tasks",this.t("done"),"mark_serviced") +
          button("review_tasks",this.t("later"),"snooze") + button("cancel",this.t("cancel"));
      } else if (action === "review_tasks") {
        const ids = [...this.shadowRoot.querySelectorAll("[name=batch]:checked")].map(e=>e.value);
        if (!ids.length) throw Error();
        this.batchIds = ids;
        this.panel = () => `<h3>${this.t(id === "snooze" ? "later" : "done")} · ${ids.length}</h3>` +
          ids.map(key => `<p>${esc(this.batchSelection.get(key)?.label || key)}</p>`).join("") +
          button("apply_tasks",this.t("confirm"),id) + button("cancel",this.t("cancel"));
      } else {
        const results = [];
        const user = this._hass.user;
        for (const key of new Set(this.batchIds)) {
          if (user?.id !== this._hass.user?.id) return;
          const state = this._hass.states[key];
          const selected = this.batchSelection.get(key);
          let outcome = "unavailable";
          if (selected && !isUnavailable(state) && this.isTask(state) && !state.attributes.archived &&
              selected.uid === state.attributes.task_uid &&
              selected.ref === state.attributes.task_ref && selected.device === this.device(state) &&
              (id !== "snooze" || ["due_soon","overdue"].includes(state.state))) {
            try {
              await this._hass.callService(PLATFORM, id, {}, {entity_id:key});
              outcome = "saved";
            } catch (error) {
              outcome = error?.code === "unauthorized" ? "batch_denied" : "error";
            }
          }
          results.push([key, outcome]);
        }
        if (user?.id !== this._hass.user?.id) return;
        this.batchIds = [];
        this.panel = () => results.map(([key,result]) =>
          `<p>${esc(this.batchSelection.get(key)?.label || key)} · ${this.t(result)}</p>`).join("") +
          button("cancel",this.t("back"));
      }
      this._render();
    }
    batchLabel(key) {
      const t = this._hass.states[key];
      return t ? [this.deviceName(this.device(t)),t.attributes.task || key].filter(Boolean).join(" · ") : key;
    }
    serviceDialog(id) {
      const task = this._hass.states[id];
      this.panel =
        () => `<form data-kind="done" data-id="${esc(id)}"><h3>${esc(task.attributes.task)}</h3>
   <small>${this.t("ref")} · ${esc(task.attributes.task_ref)}</small>
   ${this.field("date", this.dateInput(), "date", `required max="${this.dateInput()}"`)}
   ${this.field("note")}${this.field("part")}${this.field("cost", "", "number", "min=0 max=1000000 step=0.01")}
   <footer>${button("cancel", this.t("cancel"))}<button class="primary">${this.t("confirm")}</button></footer></form>`;
      this._render();
    }
    async taskAction(action, id) {
      if (action === "later") {
        const hours = Array.isArray(this._config.snooze_hours)
          ? this._config.snooze_hours
          : [1, 24, 72, 168];
        this.panel = () => `<form data-kind="postpone" data-id="${esc(id)}">
          <h3>${this.t("postpone")}</h3>
          <select name="duration" aria-label="${this.t("postpone")}">
            ${option("",this.t("later"))}
            ${hours.filter(n => Number.isInteger(n) && n > 0 && n <= 8760).map(n =>
              option(n,this.unit(n,"hour"))).join("")}
          </select>
          ${this.field("until","","datetime-local")}
          ${this.submitButtons()}</form>`;
        return this._render();
      }
      const list = await this.refreshCatalog();
      if (action === "settings") {
        this.settingsEntry = list.find((e) => e.id === id) || list[0];
        if (!this.settingsEntry) throw Error();
        this.panel = () => this.settingsPanel(list);
      } else {
        const t = list.flatMap((a) => a.tasks).find((t) => t.sensor === id);
        if (!t) throw Error();
        const ref = esc(t.ref),
          name = esc(t.config.name);
        if (action === "options") {
          this.panel = () =>
            `<h3>${name}</h3><small>${this.t("ref")} · ${ref}</small>${["edit", "duplicate", "save_template", "delete"].map((k) => button(k, this.t(k), id)).join("")}${button("cancel", this.t("cancel"))}`;
        } else {
          this.panel =
            () => `<form data-kind="${action}" data-id="${ref}"><h3>${name}</h3>
       ${action === "edit" ? this.taskFields(t.config, true) : action === "duplicate" ? this.field("name", t.config.name + " · " + this.t("copy"), "text", "required") : this.t("remove_warning")}
       <footer>${button("cancel", this.t("cancel"))}<button class="primary">${this.t(action)}</button></footer></form>`;
        }
      }
      this._render();
    }
    settingsPanel(list) {
      const a = this.settingsEntry,
        s = a.settings;
      const targets = unique([
        ...Object.keys(this._hass.services.notify || {}).filter(
          (n) => n === "notify" || n.startsWith("mobile_app_"),
        ),
        ...s.targets,
      ]);
      return `<form data-kind="settings" data-id="${esc(a.id)}"><h3>${this.t("notifications")}</h3>
  <select name="settingsDevice">${list.map((e) => option(e.id, e.name, a.id)).join("")}</select>
  <label>${this.t("digest")}<select name="frequency">${["instant","daily","weekly"].map(k=>option(k,this.t(k),s.frequency)).join("")}</select></label>
  <label>${this.t("weekday")}<select name="weekday">${Array.from({length:7},(_,i)=>option(i,new Intl.DateTimeFormat(this.locale,{weekday:"long",timeZone:"UTC"}).format(Date.UTC(2024,0,i+1)),s.weekday)).join("")}</select></label>
  ${this.checkbox("enabled", s.enabled, "notify")}${this.checkbox("persistent", s.persistent)}${this.checkbox("prealert", s.prealert)}
  <label>${this.t("hour")}<select name="hour">${option("", this.t("instant"))}${Array.from({ length: 24 }, (_, i) => option(i, String(i).padStart(2, "0") + ":00", s.hour)).join("")}</select></label>
  ${this.field("source_timeout",s.source_timeout ?? 60,"number","required min=0 max=525600")}
  <fieldset><legend>${this.t("targets")}</legend>${targets.map((k) => `<label><input type="checkbox" name="targets" value="${esc(k)}" ${s.targets.includes(k) ? "checked" : ""}>${esc(k)}</label>`).join("")}</fieldset>
  ${this.field("vacation_until",s.vacation_until || "","date")}
  ${button("vacation_all",this.t("vacation_all"))}
  ${this.checkbox("every_device", false)}${this.submitButtons()}</form>`;
    }
    async taskSubmit(form) {
      const kind = form.dataset.kind,
        id = form.dataset.id,
        d = new FormData(form);
      if (kind === "template") {
        await this.rpc("templates", d.has("remove") ? {remove:d.get("remove")} :
          {templates:[this.readTask(form)],...(id ? {replace:id} : {})});
        return this.act("library");
      }
      if (kind === "record") {
        const {row, date, remove} = this.pendingRecord;
        const changes = Object.fromEntries(d);
        if (changes.date === date) delete changes.date;
        await this.rpc("correct_record",{entry_id:this.appliance,
          subentry_id:row.subentry_id,record_id:row.record_id,remove,changes});
        this.panel = this.pendingRecord = null;
        this.offset = 0;
        return this.details();
      }
      if (kind === "postpone") {
        const payload = {};
        if (d.get("until")) payload.until = d.get("until").replace("T", " ") + ":00";
        else if (d.get("duration")) payload.until = new Date(Date.now() + Number(d.get("duration")) * 3600000).toISOString();
        await this._hass.callService(PLATFORM,"snooze",payload,{entity_id:id});
      } else if (kind === "backups") {
        await this.rpc("backups",{days:+d.get("days"),keep:+d.get("keep")});
      } else if (kind === "settings") {
        await this.rpc("settings", {
          entry_id: id,
          all: d.has("every_device"),
          settings: {
            frequency:d.get("frequency"), weekday:+d.get("weekday"),
            enabled: d.has("enabled"),
            vacation_until: d.get("vacation_until") || null,
            persistent: d.has("persistent"),
            prealert: d.has("prealert"),
            hour: d.get("hour") === "" ? null : +d.get("hour"),
            source_timeout:Number(d.get("source_timeout")),
            targets: d.getAll("targets"),
          },
        });
      } else if (kind === "done") {
        const payload = {
          note: d.get("note"),
          part: d.get("part"),
          cost: Number(d.get("cost")),
        };
        if (d.get("date") !== this.dateInput())
          payload.serviced_at = d.get("date") + " 00:00:00";
        await this._hass.callService(PLATFORM, "mark_serviced", payload, {
          entity_id: id,
        });
      } else {
        const payload =
          kind === "edit"
            ? this.readTask(form)
            : kind === "duplicate"
              ? { name: d.get("name") }
              : {};
        await this._hass.callService(
          PLATFORM,
          kind === "edit" ? "update_task" : kind + "_task",
          { task: id, ...payload },
        );
      }
      this.close(true);
    }
    devicePicker() {
      const devices = Object.entries(this._hass.devices || {}).filter(
        ([, d]) => d.name || d.name_by_user,
      );
      return `<label>${this.t("device_source")}<select name="existing">${option("", this.t("custom"))}${devices.map(([key]) => option(key, this.deviceName(key))).join("")}</select></label>`;
    }
    suggest(el, form) {
      if (el.name === "existing" && el.value) {
        const f = form.elements;
        f.appliance.value = this.deviceName(el.value);
        const sources = Object.values(this._hass.entities || {}).filter(
          (e) => e.device_id === el.value && this._hass.states[e.entity_id],
        );
        const power = sources.find(
          (e) =>
            e.entity_id.startsWith("sensor.") &&
            this._hass.states[e.entity_id].attributes.device_class === "power",
        );
        const binary = sources.find((e) =>
          /^(binary_sensor|switch)\./.test(e.entity_id),
        );
        f.detection.value = power ? "threshold" : binary ? "state" : "none";
        f.source.value = (power || binary)?.entity_id || "";
        this.changedField(f.detection);
      }
      if (el.name !== "preset") return;
      const container = form.querySelector("[data-fields]");
      if (el.checked) {
        const draft = container.querySelector("[data-task]:not([data-preset])");
        if (draft && !draft.dataset.modified) draft.remove();
        const data = this.presets.find((x) => x.key === el.value);
        container.insertAdjacentHTML("beforeend", this.taskFields(data));
        container.lastElementChild.dataset.preset = el.value;
      } else {
        container.querySelector(`[data-preset="${el.value}"]`)?.remove();
        if (!container.children.length) container.innerHTML = this.taskFields();
      }
      this.bindFields();
    }
    templates() {
      this.presets = [
        ["washer", "drum", "cycles", 30, "washing-machine"],
        ["washer", "drain", "cycles", 100, "filter"],
        ["washer", "scale", "days", 180, "water"],
        ["dryer", "lint", "cycles", 1, "tumble-dryer"],
        ["dryer", "condenser", "cycles", 30, "tumble-dryer"],
        ["kitchen", "coffee", "days", 90, "coffee-maker"],
        ["kitchen", "oven", "days", 30, "stove"],
        ["kitchen", "fridge", "days", 30, "fridge"],
        ["kitchen", "dishwasher", "cycles", 30, "dishwasher"],
        ["cleaning", "brush", "hours", 20, "robot-vacuum"],
        ["cleaning", "vacuum", "days", 90, "vacuum"],
        ["climate", "air", "days", 90, "air-filter"],
        ["climate", "vent", "days", 60, "fan"],
        ["garden", "mower", "hours", 25, "robot-mower"],
        ["garden", "pool", "days", 7, "pool"],
        ["garden", "irrigation", "days", 30, "sprinkler"],
        ["office", "pc", "days", 180, "desktop-tower"],
        ["auto", "tires", "days", 30, "car-tire-alert"],
        ["auto", "vehicle", "days", 365, "car-wrench"],
        ["house", "linen", "days", 14, "bed"],
        ["house", "water", "days", 90, "water"],
      ].map(([category, key, type, n, symbol]) => ({
        key,
        category: this.t(category),
        name: this.t(key),
        icon: "mdi:" + symbol,
        ["limit_" + type]: n,
      }));
      for (const [i,t] of (this.library || []).entries())
        this.presets.push({...t,key:"custom_"+i});
      return `<details><summary>${this.t("templates")}</summary><small>${this.t("template_help")}</small>${unique(
        this.presets.map((t) => t.category || this.t("general")),
      )
        .map(
          (c) =>
            `<h3>${esc(c)}</h3>${this.presets
              .filter((t) => (t.category || this.t("general")) === c)
              .map(
                (t) =>
                  `<label><input type="checkbox" name="preset" value="${t.key}"> ${icon(t.icon)} ${esc(t.name)}</label>`,
              )
              .join("")}`,
        )
        .join("")}</details>`;
    }
    headerAction() {
      return this.admin
        ? button("add", icon("mdi:plus") + " " + this.t("add"), "", "primary")
        : "";
    }
    dateInput() {
      return this.formatter("DateTimeFormat", "sv-SE", {
        timeZone: this._hass.config.time_zone,
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
      }).format(new Date());
    }
    field(key, value = "", type = "text", attrs = "", label = key) {
      return `<label>${this.t(label)}<input name="${key}" type="${type}" value="${esc(value)}" ${attrs}></label>`;
    }
    checkbox(key, checked, label = key) {
      return `<label><input type="checkbox" name="${key}" ${checked ? "checked" : ""}> ${this.t(label)}</label>`;
    }
    submitButtons() {
      return `<footer>${button("cancel", this.t("cancel"))}<button class="primary" type="submit">${this.t("save")}</button></footer>`;
    }
    taskFields(data = {}, edit = false) {
      return `<fieldset data-task><legend>${this.t("tasks")}</legend>
  <div class="line"><ha-icon data-symbol icon="${esc(data.icon || "mdi:wrench")}"></ha-icon><strong data-preview>${esc(data.name)}</strong></div>
  ${this.field("name", data.name, "text", "required maxlength=150")}
  <div class="grid">${this.field("category", data.category)}<label>${this.t("icon")}
  <input name="icon" value="${esc(data.icon || "mdi:wrench")}" pattern="mdi:[a-z0-9]+(-[a-z0-9]+)*" required>
  <ha-icon-picker></ha-icon-picker></label></div>
  <small>${this.t("limits")}</small><div class="grid">
  ${["cycles", "hours", "days"].map((k) => this.field("limit_" + k, data["limit_" + k] || "", "number", `min="${k === "hours" ? 0.01 : 1}" step="${k === "hours" ? 0.01 : 1}" max="1000000"`)).join("")}
  </div><small data-runtime hidden>${this.t("limit_warning")}</small>
  ${edit ? "" : this.field("initial_date", data.initial_date || this.dateInput(), "date", `max="${this.dateInput()}"`, "last")}
  <label>${this.t("instructions")}<textarea name="instructions">${esc(data.instructions)}</textarea></label>
  <details><summary>${this.t("advanced")}</summary><div class="stack">
  ${this.checkbox("notify", data.notify !== false)}
  <label>${this.t("warn_mode")}<select name="warn_mode">${option("ratio", this.t("by_ratio"))}${option("days", this.t("by_days"), data.warn_days == null ? "" : "days")}</select></label>
  ${this.field("warn_ratio", data.warn_ratio ?? 90, "number", "min=50 max=100 required")}
  ${this.field("warn_days", data.warn_days ?? 2, "number", "min=0 max=1000000")}
  </div></details></fieldset>`;
    }
    bindFields() {
      for (const picker of this.shadowRoot.querySelectorAll("ha-icon-picker")) {
        if (picker.dataset.bound) continue;
        picker.dataset.bound = "1";
        const input = picker.previousElementSibling;
        picker.hass = this._hass;
        picker.value = input.value;
        if (customElements.get("ha-icon-picker")) input.hidden = true;
        picker.addEventListener("value-changed", (e) => {
          input.value = e.detail.value || "mdi:wrench";
          this.onInput(input);
        });
      }
      for (const set of this.shadowRoot.querySelectorAll("[data-task]"))
        this.taskPreview(set.querySelector("input"));
      const select = this.shadowRoot.querySelector("[name=entry]");
      if (select) this.changedField(select);
    }
    taskPreview(el) {
      const set = el.closest("[data-task]");
      if (!set) return;
      const get = (k) => set.querySelector(`[name="${k}"]`);
      set
        .querySelector("[data-symbol]")
        .setAttribute("icon", get("icon").value);
      const summary = ["cycle", "hour", "day"].flatMap((k) =>
        get("limit_" + k + "s").value
          ? [this.unit(+get("limit_" + k + "s").value, k)]
          : [],
      );
      set.querySelector("[data-preview]").textContent = [
        get("name").value,
        ...summary,
      ]
        .filter(Boolean)
        .join(" · ");
      set.querySelector("[data-runtime]").hidden = !get("limit_hours").value;
      get("warn_days").parentNode.hidden = get("warn_mode").value !== "days";
    }
    changedField(el) {
      const form = el.closest("form");
      if (!form?.elements.entry) return;
      const fresh = form.elements.entry.value === "new";
      const link = form.elements.general_target;
      if (link) {
        link.disabled = form.elements.entry.value !== "general";
        link.parentElement.hidden = link.disabled;
      }
      form.querySelector("[data-appliance]").hidden = !fresh;
      form.querySelector("[data-appliance]").disabled = !fresh;
      const mode = form.elements.detection.value;
      for (const key of ["source", "power", "states"]) {
        const field = form.elements[key];
        field.disabled =
          mode === "none" ||
          (key === "power" && mode !== "threshold") ||
          (key === "states" && mode !== "state");
        field.parentElement.hidden = field.disabled;
      }
      form.elements.source.pattern = mode === "counter" ? "sensor[.][a-z0-9_]+" : ".+";
      for (const opt of form.querySelectorAll("#entities option"))
        opt.disabled = mode === "counter" && !opt.value.startsWith("sensor.");
      this.suggest(el, form);
    }
    readTask(set) {
      const get = (k) => set.querySelector(`[name="${k}"]`);
      const data = {};
      for (const k of ["name", "instructions", "category", "icon"])
        data[k] = get(k).value.trim();
      for (const k of [
        "limit_cycles",
        "limit_hours",
        "limit_days",
        "warn_ratio",
      ])
        data[k] = Number(get(k).value);
      data.notify = get("notify").checked;
      data.warn_days =
        get("warn_mode").value === "days"
          ? Number(get("warn_days").value)
          : null;
      if (get("initial_date")?.value)
        data.initial_date = get("initial_date").value;
      if (!data.name)
        throw Object.assign(Error(), { code: "missing_name", field: get("name") });
      if (!(data.limit_cycles || data.limit_hours || data.limit_days))
        throw Object.assign(Error(), { code: "missing_limit", field: get("limit_cycles") });
      if (data.initial_date && data.initial_date > this.dateInput())
        throw Object.assign(Error(), { code: "future_date", field: get("initial_date") });
      return data;
    }
    groupOptions(list) {
      const group = this.catalog.find((a) => a.general);
      const devices = list.filter((a) => !a.general && !a.archived);
      const candidates = this.catalog.filter((a) => a.can_link_general && !a.archived);
      const label = group
        ? group.name === this.t("general")
          ? this.t("general")
          : this.t("general_group", { name: group.name })
        : this.t("general_setup");
      const choose =
        !group && candidates.length
          ? `<label hidden>${this.t("general_target")}<select name="general_target" required disabled>
            ${option("", this.t("general_choose"))}
            ${option("new", this.t("general_new"))}
            ${candidates.map((a) => option(a.id, a.name)).join("")}
          </select></label>`
          : "";
      return `<label>${this.t("new_hint")}<select name="entry">
        ${devices.map((a) => option(a.id, a.name)).join("")}
        ${group?.archived ? "" : option(group?.id || "general", label)}
        ${option("new", this.t("new_device"))}
      </select></label>${choose}`;
    }
    async extra(action, id) {
      if (action !== "add") return this.taskAction(action, id);
      const list = await this.refreshCatalog();
      this.library = await this.rpc("templates");
      this.panel = () => `<form data-kind="create">
   <h3>${this.t("add")}</h3>
   ${this.groupOptions(list)}
   <fieldset data-appliance>
   ${this.devicePicker()}
   ${this.field("appliance", "", "text", "required maxlength=150", "empty_name")}
   <label>${this.t("detection")}<select name="detection">${["none", "threshold", "state", "counter"].map((m) => option(m, this.t(m === "none" ? "manual" : m))).join("")}</select></label>
   ${this.field("source", "", "text", "list=entities required")}
   <datalist id="entities">${Object.keys(this._hass.states)
     .filter((k) => /^(sensor|binary_sensor|switch)\./.test(k))
     .map((k) => option(k, k))
     .join("")}</datalist>
   ${this.field("power", 10, "number", "min=0 step=any required")}
   ${this.field("states", "on", "text", "required")}
   </fieldset>
   ${this.templates()}
   <div data-fields class="stack">${this.taskFields()}</div>
   ${this.submitButtons()}</form>`;
      this._render();
    }
    async submit(form) {
      if (form.dataset.kind !== "create") return this.taskSubmit(form);
      const tasks = [...form.querySelectorAll("[data-task]")].map((s) =>
        this.readTask(s),
      );
      const fields = form.elements;
      const entry = fields.entry.value;
      if (entry === "general") {
        const target = fields.general_target?.value ?? "new";
        if (!target) throw Error();
        if (target === "new")
          await this.rpc("create", {
            general: true,
            config: { name: this.t("general") },
            tasks,
          });
        else
          await this.rpc("batch", { entry_id: target, general: true, tasks });
      } else if (entry === "new") {
        const config = {
          name: fields.appliance.value.trim(),
          detection_mode: fields.detection.value,
        };
        if (config.detection_mode !== "none")
          config.source_entity = fields.source.value.trim();
        if (config.detection_mode === "threshold")
          config.power_threshold = +fields.power.value;
        if (config.detection_mode === "state")
          config.active_states = fields.states.value
            .split(",")
            .map((s) => s.trim())
            .filter(Boolean);
        await this.rpc("create", { config, tasks });
      } else if (tasks.length === 1)
        await this._hass.callService(PLATFORM, "create_task", {
          entry_id: entry,
          ...tasks[0],
        });
      else await this.rpc("batch", { entry_id: entry, tasks });
      this.filters = {};
      this.tab = "tasks";
      this.close(true);
    }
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
    async rpc(op, data = {}) {
      const userId = this._hass.user?.id;
      if (!this.admin) throw Error();
      const result = await this._hass.callWS({
        type: "appliance_care/manage",
        op,
        data,
      });
      if (!this.admin || this._hass.user?.id !== userId) throw Error();
      return result;
    }
    get admin() {
      return this._hass.user?.is_admin === true;
    }
    async refreshCatalog() {
      this.catalog = this.admin ? await this.rpc("list") : [];
      return this.catalog.filter(
        (a) => !this._config.device || this._config.device === a.device,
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
    date(value) {
      if (!value) return this.t("never");
      return this.formatter("DateTimeFormat", this.locale, {
        dateStyle: "medium",
        timeZone: this._hass.config.time_zone,
      }).format(new Date(value));
    }
    money(value, currency = this._hass.config.currency) {
      return /^[a-z]{3}$/i.test(currency || "")
        ? this.formatter("NumberFormat", this.locale, {
            style: "currency",
            currency,
          }).format(value)
        : String(value);
    }
    hint(t) {
      const a = t.attributes;
      if (isUnavailable(t)) return this.t("unavailable");
      const key = ["cycles", "hours", "days"]
        .filter((k) => a[k + "_limit"] > 0 && a[k + "_remaining"] != null)
        .sort(
          (a1, b) =>
            a[a1 + "_remaining"] / a[a1 + "_limit"] -
            a[b + "_remaining"] / a[b + "_limit"],
        )[0];
      if (!key) return "";
      const n = a[key + "_remaining"];
      return this.t(n < 0 ? "late" : "remaining", {
        duration: this.unit(n, key.slice(0, -1)),
      });
    }
    statusKey(t) {
      return Object.hasOwn(STATUS_ORDER, t.state) ? t.state : "unavailable";
    }
    thresholds(t) {
      if (isUnavailable(t)) return "";
      const a = t.attributes;
      const due = a.next_due
        ? (a.estimated ? this.t("estimated") : this.t("deadline")) + " · " + this.date(a.next_due)
        : this.t("no_forecast");
      const limits = ["cycles", "hours", "days"].filter(k => a[k + "_limit"] > 0);
      const bars = !this._config.show_progress ? "" : limits.map(k => {
        const used = a[k + "_since_service"];
        const limit = a[k + "_limit"];
        const unit = k.slice(0, -1);
        const label = (used == null ? this.t("unavailable") : this.unit(used, unit, 3)) +
          " / " + this.unit(limit, unit, 3);
        const pct = Math.max(0, Math.min(100, 100 * (Number(used) || 0) / limit));
        return `<div><small>${esc(label)}</small><div class="meter" role="img" aria-label="${esc(label)}"><i style="width:${pct}%"></i></div></div>`;
      }).join("");
      return `<small>${esc(due)}</small>${bars}`;
    }
    row(t) {
      const a = t.attributes,
        id = t.entity_id;
      const p = Math.min(100, Math.max(0, Number(a.progress) || 0));
      return `<article style="--tone:${this.tone(t)}">
  <div class="line">${this._config.circular && this._config.show_progress ? this.dial(t) : icon(a.task_icon || "mdi:wrench-outline")}<div class="grow">
  <small>${esc(unique([this.deviceName(this.device(t)), a.category]).join(" · "))}</small>
  <h3>${button("info", esc(a.task || a.friendly_name || id), id, "plain")}</h3></div>
  <span class="pill">${this.t(t.state === "overdue" && a.next_due && this.daysTo(a.next_due) === 0 && a.days_remaining <= 0 && a.days_limit ? "due_today" : this.statusKey(t))} · ${p}%</span></div>
  ${this.thresholds(t)}
  <div class="line"><small>${esc(this.hint(t))}</small><small>${this.t("last")} · ${this.date(a.last_service)}</small></div>
  ${a.instructions ? `<p>${esc(a.instructions)}</p>` : ""}
  <div class="actions">${this.actions(t)}</div></article>`;
    }
    async applianceView(id) {
      const tasks = this.tasks().filter(t => this.device(t) === id);
      if (!id || !tasks.length) return;
      const find = key => Object.values(this._hass.entities || {}).find(e =>
        e.platform === PLATFORM && e.device_id === id && e.translation_key === key);
      const state = key => this._hass.states[find(key)?.entity_id];
      const counter = state("cycles"), runtime = state("runtime");
      const a = counter?.attributes || {};
      const values = [];
      if (!isUnavailable(counter) && (!a.counter_source || a.counter_reading != null))
        values.push(this.unit(+(a.counter_reading ?? counter.state), "cycle"));
      if (!isUnavailable(runtime)) values.push(this.unit(+runtime.state, "hour"));
      if (a.counter_source) values.push(a.counter_reset ? this.t("counter_reset") : a.counter_reading == null ? this.t("unavailable") : a.counter_source);
      else if (a.detection_mode === "none") values.push(this.t("manual"));
      else {
        const running = state("cycle_running");
        const active = !isUnavailable(running) ? running.state === "on" :
          a.detection_mode && !isUnavailable(counter) ? a.cycle_in_progress : null;
        values.push(this.t(active == null ? "unavailable" : active ? "running" : "idle"));
      }
      let history = [];
      if (this.admin) {
        const entry = (await this.refreshCatalog()).find(e => e.device === id);
        if (entry) history = (await this.rpc("journal", {entry_id:entry.id})).rows.slice(0,5);
      }
      this.panel = () => `<h3>${esc(this.deviceName(id))}</h3>
        <p>${esc(values.join(" · "))}</p>
        ${tasks.map(t => `<article><b>${esc(t.attributes.task || t.entity_id)}</b>
          ${esc(this.hint(t))} ${t.attributes.next_due ?
            (t.attributes.estimated ? this.t("estimated")+" · " : "") + this.date(t.attributes.next_due) : ""}</article>`).join("")}
        ${this.admin ? `<h3>${this.t("journal")}</h3>` +
          (history.map(r => `<p>${esc(r.task)} · ${this.date(r.date)} · ${esc(this.money(r.cost,r.currency))}</p>`).join("") || this.t("empty")) : ""}
        ${button("cancel",this.t("back"))}`;
      this._render();
    }
    actions(t) {
      if (isUnavailable(t)) return "";
      const id = t.entity_id;
      return (
        (this.device(t) ? button("appliance_view", this.t("appliance_view"), this.device(t)) : "") +
        button("done", this.t("done"), id) +
        (["due_soon", "overdue"].includes(t.state)
          ? button("later", this.t("postpone"), id)
          : "") +
        (this.admin ? button("options", this.t("tools"), id) : "")
      );
    }
    footer(tasks) {
      const d = this._deviceId(tasks);
      const c =
        this._config.counter_entity ||
        (d &&
          this.counters.find((id) => this._hass.entities[id]?.device_id === d));
      const counter = this._hass.states[c];
      if (!this._config.show_counter || isUnavailable(counter)) return "";
      const a = counter.attributes;
      if (a.counter_source)
        return `<footer><small>${a.counter_reset ? this.t("counter_reset") : a.counter_reading == null ? this.t("unavailable") : this.unit(a.counter_reading, "cycle")}</small></footer>`;
      return `<footer><small>${this.unit(+counter.state, "cycle")} ${counter.attributes.cycle_in_progress ? this.t("running") : ""}</small>${button("cycle", this.t("add_cycle"), c)}</footer>`;
    }
    navigation() {
      const tabs = [
        "tasks",
        "calendar",
        ...(this.admin ? ["journal", "statistics"] : []),
      ];
      return `<nav>${tabs.map((k) => button("tab", this.t(k), k, this.tab === k ? "active" : "")).join("")}</nav>`;
    }
    controls(tasks) {
      const select = (key, label, values, display = (v) => v) =>
        `<select aria-label="${this.t(label)}" data-filter="${key}">${option("", this.t(label))}${unique(
          values,
        )
          .map((v) => option(v, display(v), this.filters[key]))
          .join("")}</select>`;
      return `<div class="summary">${["overdue", "due_soon", "ok"].map((k) => `<button data-action="state" aria-pressed="${this.filters.state === k}" data-id="${k}" class="${this.filters.state === k ? "active" : ""}" style="--tone:${this.tone({ state: k, attributes: { progress: k === "due_soon" ? 90 : 0 } })}"><strong>${tasks.filter((t) => t.state === k).length}</strong>${this.t(k)}</button>`).join("")}</div>
  <div class="priorities">${["critical", "high", "medium", "low"].map((k) => button("priority", this.t(k) + " · " + tasks.filter((t) => this.priority(t) === k).length, k, this.filters.priority === k ? "active" : "")).join("")}</div>
  <div class="filters"><input data-filter="search" type="search" aria-label="${this.t("search")}" placeholder="${this.t("search")}" value="${esc(this.filters.search)}">
  ${
    this._config.device
      ? ""
      : select(
          "device",
          "appliance",
          tasks.map((t) => this.device(t)),
          (d) => this.deviceName(d),
        )
  }
  ${select(
    "category",
    "category",
    tasks.map((t) => t.attributes.category),
  )}
  ${select("group", "group_by", ["appliance","category","area","urgency"], k => this.t(k))}
  ${button("reset_filters", this.t("reset_filters"))}</div>`;
    }
    calendar(tasks) {
      const month = new Date(this.dateInput());
      month.setUTCDate(1);
      month.setUTCMonth(month.getUTCMonth() + this.month);
      const fmt = this.formatter("DateTimeFormat", this.locale, {
        month: "long",
        year: "numeric",
        timeZone: "UTC",
      });
      const local = this.formatter("DateTimeFormat", this.locale, {
        month: "long",
        year: "numeric",
        timeZone: this._hass.config.time_zone,
      });
      const events = tasks
        .filter(
          (t) =>
            t.attributes.next_due &&
            local.format(new Date(t.attributes.next_due)) === fmt.format(month),
        )
        .sort(
          (a, b) =>
            Date.parse(a.attributes.next_due) -
            Date.parse(b.attributes.next_due),
        );
      return (
        `<header>${button("month", "‹" + `<span class="sr">${this.t("back")}</span>`, "-1")}${fmt.format(month)}${button("month", "›" + `<span class="sr">${this.t("next")}</span>`, "1")}</header>` +
        events
          .map(
            (t) =>
              `<article>${t.attributes.estimated ? this.t("estimated") + " · " : ""}${this.date(t.attributes.next_due)}<b>${esc(t.attributes.task)}</b>${esc(this.deviceName(this.device(t)))}</article>`,
          )
          .join("")
      );
    }
    async details(reload = false) {
      const list = reload || !this.catalog.length
        ? await this.refreshCatalog()
        : this.catalog.filter(a => !this._config.device || this._config.device === a.device);
      const entry = list.find((a) => a.id === this.appliance) || list[0];
      if (!entry) return;
      this.appliance = entry.id;
      this.result = await this.rpc(this.tab, {
        entry_id: entry.id,
        days: this.period,
        query: this.query || "",
        offset: this.offset,
      });
      this._render();
    }
    editRecord(index, remove) {
      const row = this.result.rows[index];
      const date = new Intl.DateTimeFormat("sv-SE", {timeZone:this._hass.config.time_zone})
        .format(new Date(row.date));
      this.pendingRecord = {row, date, remove};
      this.panel = () => `<form data-kind="record"><h3>${esc(row.task)}</h3>
        ${remove ? this.t("undo_warning") : this.field("date",date,"date",`required max="${this.dateInput()}"`) +
          this.field("note",row.note) + this.field("part",row.part) +
          this.field("cost",row.cost,"number","min=0 step=0.01 required")}
        ${this.submitButtons()}</form>`;
      this._render();
    }
    comparisons() {
      const rows = this.result;
      const metrics = ["cycles","hours","services","overdue","cost"];
      const summary = (title, items) => `<article><b>${esc(title)}</b>` +
        [0,1].map(i => {
          const bucket=items.map(d => d.periods[i]);
          const categories=Object.create(null);
          for (const v of bucket) for (const [k,c] of Object.entries(v.categories))
            categories[k]=(categories[k]||0)+c;
          return `<small>${esc(bucket[0].start)} — ${esc(bucket[0].end)}
            ${bucket.some(v=>v.partial) ? this.t("partial") : ""}</small>` +
            metrics.map(k => {
              const sum=bucket.reduce((n,r)=>n+r[k],0);
              return `<p>${this.t(k)} · ${k==="cost" ? this.money(sum) : sum.toLocaleString(this.locale,{maximumFractionDigits:2})}</p>`;
            }).join("") + Object.entries(categories).map(([k,v]) =>
              `<small>${esc(k||this.t("general"))} · ${this.money(v)}</small>`).join("");
        }).join("") + "</article>";
      return button("tab",this.t("back"),"statistics") +
        (rows.length ? summary(this.t("all"),rows) + rows.map(d=>summary(d.name,[d])).join("") : this.t("empty"));
    }
    detailsView() {
      const r = this.result;
      if (!r) return this.t("empty");
      if (this.tab==="comparisons") return this.comparisons();
      const selector = `<select data-view="appliance" aria-label="${this.t("appliance")}">${this.catalog
        .filter((a) => !this._config.device || a.device === this._config.device)
        .map((a) => option(a.id, a.name, this.appliance))
        .join("")}</select>`;
      if (this.tab === "journal")
        return (
          selector +
          `<div class="line"><input class="grow" data-view="query" type="search" value="${esc(this.query)}" placeholder="${this.t("search")}">${button("refresh", this.t("search"))}</div>` +
          r.rows
            .map(
              (v,i) =>
                `<article><header><b>${esc(v.task)}</b>${this.money(v.cost, v.currency)}</header><small>${this.date(v.date)} · ${this.unit(v.cycles, "cycle")} · ${this.unit(v.hours, "hour")}</small>${esc([v.part, v.note].filter(Boolean).join(" · "))}<div class="actions">${button("edit_record",this.t("edit"),i)}${button("undo_record",this.t("undo_record"),i)}</div></article>`,
            )
            .join("") +
          `<footer>${this.offset ? button("page", this.t("back"), "-30") : ""}${r.total}${this.offset + 30 < r.total ? button("page", this.t("next"), "30") : ""}</footer>`
        );
      const groups = Object.create(null);
      for (const row of r)
        for (const [k, v] of Object.entries(row.categories))
          groups[k] = (groups[k] || 0) + v;
      return (
        selector +
          (this._config.device || this._config.entities?.length ? "" :
            button("compare",this.t("monthly"),"monthly")+button("compare",this.t("yearly"),"yearly")) +
          `<div class="line">${[7, 30, 365].map((d) => button("period", this.unit(d, "day"), d, this.period === d ? "active" : "")).join("")}</div>` +
        ["cycles", "hours", "services", "overdue", "cost"]
          .map((k) => {
            const values = r.map((v) => v[k]),
              sum = values.reduce((a, b) => a + b, 0),
              max = Math.max(...values, 1);
            return `<article><header>${this.t(k)}<b>${k === "cost" ? this.money(sum) : sum.toLocaleString(this.locale, { maximumFractionDigits: 2 })}</b></header>
    <div class="bars" style="gap:${r.length > 30 ? 0 : 2}px">${values.map((v, i) => `<span title="${r[i].date} · ${v}" style="height:${(v / max) * 100}%"></span>`).join("")}</div></article>`;
          })
          .join("") +
        Object.entries(groups)
          .map(
            ([k, v]) =>
              `<p>${esc(k || this.t("general"))} · ${this.money(v)}</p>`,
          )
          .join("")
      );
    }
    menu() {
      return this.admin
        ? ["settings", "library", "archives", "backups", "download", "csv", "import"]
            .map((k) => button(k, this.t(k)))
            .join("")
        : "";
    }
    content(tasks) {
      if (this.tab === "calendar") return this.calendar(tasks);
      if (this.tab !== "tasks" && this.admin) return this.detailsView();
      this.saveFilters(tasks);
      const rows = this.selected(tasks);
      this.visibleCount = rows.length;
      return (
        this.controls(tasks) +
        `<div data-selection ${rows.length ? "" : "hidden"}>${button("select_tasks",this.t("select_tasks"))}</div>` +
        '<div data-rows>' + (rows.length ? '' : this.t('empty')) + '</div>' +
        this.footer(tasks) +
        `<div class="actions">${this.menu()}</div>`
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
  class Editor extends Localized {
    setConfig(config) {
      this.config = config;
      this._render();
    }
    set hass(hass) {
      this._hass = hass;
      this.localize(hass);
      if (this.form) this.form.hass = hass;
    }
    _render() {
      if (!this._hass || !this.config || !this._strings.tasks) return;
      if (!this.form) {
        this.form = document.createElement("ha-form");
        this.form.addEventListener("value-changed", (e) =>
          this.dispatchEvent(
            new CustomEvent("config-changed", {
              detail: { config: { ...this.config, ...e.detail.value } },
              bubbles: true,
              composed: true,
            }),
          ),
        );
        this.append(this.form);
      }
      this.form.computeLabel = (field) =>
        this.t(field.name === "device" ? "appliance" : field.name);
      this.form.hass = this._hass;
      this.form.data = { ...defaults, ...this.config };
      this.form.schema = [
        { name: "preference_id", selector: { text: {} } },
        { name: "title", selector: { text: {} } },
        { name: "device", selector: { device: { integration: PLATFORM } } },
        {
          name: "mode",
          selector: {
            select: {
              options: ["manager", "compact", "badge"].map((value) => ({
                value,
                label: this.t(value),
              })),
            },
          },
        },
        {
          name: "entities",
          selector: {
            entity: { domain: "sensor", integration: PLATFORM, multiple: true },
          },
        },
        {
          name: "before",
          selector: { number: { min: 0, max: 3650, mode: "box" } },
        },
        {
          name: "after",
          selector: { number: { min: 0, max: 3650, mode: "box" } },
        },
        { name: "only_due", selector: { boolean: {} } },
        { name: "count", selector: { number: { min: 1, max: 8, step: 1 } } },
        { name: "accent", selector: { text: {} } },
        ...[
          "show_progress",
          "show_counter",
          "circular",
          "show_name",
          "show_age",
          "show_summary",
          "show_notes",
          "show_urgency",
          "tile_background",
          "dial_background",
        ].map((name) => ({ name, selector: { boolean: {} } })),
      ];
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

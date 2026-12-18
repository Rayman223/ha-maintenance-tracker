export function forms(Base, { esc, icon, button, option, unique, isUnavailable, PLATFORM }) {
  return class extends Base {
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
  };
}

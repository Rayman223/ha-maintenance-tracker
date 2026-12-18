export function views(
  Base,
  { esc, icon, button, option, unique, PLATFORM, isUnavailable, STATUS_ORDER },
) {
  return class extends Base {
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
  };
}

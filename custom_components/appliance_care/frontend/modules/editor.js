export function createEditor(Localized, defaults, PLATFORM) {
  return class Editor extends Localized {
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
  };
}

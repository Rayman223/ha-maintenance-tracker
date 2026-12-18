export function localization(VERSION) {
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
  return class Localized extends HTMLElement {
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
  };
}

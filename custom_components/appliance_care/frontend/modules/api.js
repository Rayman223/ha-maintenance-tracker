export function api(Base) {
  return class extends Base {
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
  };
}

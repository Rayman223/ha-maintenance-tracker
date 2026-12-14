import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
const tags = new Map();
const context = { HTMLElement: class {}, window:{}, customElements:{get:key=>tags.get(key), define:(key,value)=>tags.set(key,value)},Intl};
vm.runInNewContext(readFileSync("custom_components/maintenance_tracker/frontend/maintenance-tracker-card.js","utf8"),context);
const Card = tags.get("maintenance-tracker-card");
test("global counter is never inferred from the most urgent appliance",()=>{
  const card=new Card();
  card._hass={entities:{a:{device_id:"A"},b:{device_id:"B"}}};
  assert.equal(card._deviceId([{entity_id:"a"},{entity_id:"b"}]),null);
  assert.equal(card._deviceId([{entity_id:"a"}]),"A");
});

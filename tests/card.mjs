import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import vm from "node:vm";
const tags = new Map();
const context = { HTMLElement: class {}, window:{}, customElements:{get:key=>tags.get(key), define:(key,value)=>tags.set(key,value)},Intl};
vm.runInNewContext(readFileSync("custom_components/appliance_care/frontend/appliance-care-card.js","utf8"),context);
const Card = tags.get("appliance-care-card");
test("global counter is never inferred from the most urgent appliance",()=>{
  const card=new Card();
  card._hass={entities:{a:{device_id:"A"},b:{device_id:"B"}}};
  assert.equal(card._deviceId([{entity_id:"a"},{entity_id:"b"}]),null);
  assert.equal(card._deviceId([{entity_id:"a"}]),"A");
});
test("localization follows runtime language and falls back by key",async()=>{
  context.fetch=async url=>({ok:true,json:async()=>url.includes("/es.")?{tasks:"Tareas"}:{tasks:"Tasks",name:"Name"}});
  const card=new Card();
  card._render=()=>{};
  await card.localize({language:"es-MX"});
  assert.equal(card.t("tasks"),"Tareas");
  assert.equal(card.t("name"),"Name");
  await card.localize({language:"zz"});
  assert.equal(card.t("tasks"),"Tasks");
});
test("locally filters user text without treating it as markup",()=>{
 const card=new Card();
 card._hass={entities:{},devices:{},config:{time_zone:"Europe/Brussels"}};
 card.locale="fr-BE";
 card._strings=JSON.parse(readFileSync("custom_components/appliance_care/frontend/translations/fr.json","utf8"));
 const task={entity_id:"sensor.x",state:"ok",attributes:{task:"<img> Filtre",category:"Cuisine",days_remaining:2,days_limit:30}};
 card.filters={search:"filtre",category:"Cuisine"};
 assert.equal(card.selected([task]).length,1);
 assert.ok(card.row(task).includes("&lt;img&gt;"));
 assert.equal(card.hint(task),"Encore 2 jours");
});
test("compact tiles escape names and preserve the chosen item count",()=>{
 const c=new Card();c.setConfig({mode:"compact",count:1});
 c.locale="en"; c._strings={};
 const t={entity_id:"sensor.x",state:"ok",attributes:{task:"<tag>",progress:40}};
 assert.equal(c.visible([t,t]).length,1);
 assert.ok(c.mini(t).includes("&lt;tag&gt;"));
});

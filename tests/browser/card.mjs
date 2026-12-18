import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { chromium } from "playwright";

let current;
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM });
try {
  for (const [width, language, admin, theme] of [
    [390, "fr", true, "dark"],
    [1280, "en", false, "light"],
  ]) {
    const page = await browser.newPage({
      viewport: { width, height: 800 },
      colorScheme: theme,
      hasTouch: width < 500,
    });
    current = page;
    const errors = [];
    page.on("pageerror", (e) => errors.push(String(e)));
    page.setDefaultTimeout(4000);
    await page.route("**/*", async (route) => {
      const path = new URL(route.request().url()).pathname;
      if (path === "/")
        return route.fulfill({
          contentType: "text/html",
          body: `<style>body{color-scheme:light dark;--card-background-color:Canvas;--primary-text-color:CanvasText}</style><script>customElements.define("home-assistant",class extends HTMLElement{});</script><script type="module" src="/appliance_care/appliance-care-card.js"></script>`,
        });
      if (
        !/^\/appliance_care\/(modules\/|translations\/)?[\w-]+\.(js|json)$/.test(
          path,
        )
      )
        return route.abort();
      await route.fulfill({
        body: await readFile(
          "custom_components/appliance_care/frontend/" +
            path.split("/appliance_care/")[1],
        ),
        contentType: path.endsWith(".js")
          ? "text/javascript"
          : "application/json",
      });
    });
    await page.goto("http://fixture.test/");
    await page.evaluate(
      async ({ admin, language }) => {
        await customElements.whenDefined("appliance-care-card");
        const c = (window.card = document.createElement("appliance-care-card"));
        document.body.append(c);
        c.setConfig({});
        const id = "sensor.filter";
        window.calls = [];
        c.hass = {
          selectedLanguage: language,
          user: { id: "u", is_admin: admin },
          config: { time_zone: "Europe/Brussels", currency: "EUR" },
          entities: {
            [id]: {
              platform: "appliance_care",
              translation_key: "task_status",
              entity_id: id,
              device_id: "a",
            },
          },
          states: {
            [id]: {
              entity_id: id,
              state: "overdue",
              attributes: {
                task: "Filter",
                task_ref: "filter",
                progress: 100,
                days_limit: 30,
                days_remaining: -2,
                days_since_service: 32,
              },
            },
          },
          devices: { a: { name: "Washer" } },
          services: {},
          callService: async (_, action, data) => calls.push({ action, data }),
          callWS: async () => [
            {
              id: "washer",
              name: "Washer",
              device: "a",
              tasks: [
                {
                  ref: "filter",
                  sensor: id,
                  config: { name: "Filter", limit_days: 30 },
                },
              ],
            },
          ],
        };
      },
      { admin, language },
    );
    const action = (name) =>
      page.locator('[data-action="' + name + '"]').first();
    const search = page.locator("[data-filter=search]");
    await search.fill("missing");
    assert.equal(await page.locator("article").count(), 0);
    await page.locator("[data-filter=search]").fill("Filter");
    assert.equal(await page.locator("article").count(), 1);
    assert.equal(await action("add").count(), Number(admin));
    if (admin) {
      await action("add").click();
      await page.locator("[data-task] [name=name]").fill("Drum");
      await page.locator("[name=limit_days]").fill("60");
      await page.locator("form button.primary").click();
      await action("options").click();
      await action("edit").click();
      await page.locator("[name=limit_days]").fill("45");
      await page.locator("form button.primary").click();
    }
    await action("done").focus();
    await page.keyboard.press("Enter");
    await page.locator("[name=note]").fill("Checked");
    await page.locator("form button.primary").click();
    await action("later").click();
    if (await page.locator('form[data-kind="postpone"]').count())
      await page.locator("form button.primary").click();
    assert.deepEqual(await page.evaluate(() => calls.map((x) => x.action)), [
      ...(admin ? ["create_task", "update_task"] : []),
      "mark_serviced",
      "snooze",
    ]);
    for (const mode of ["compact", "badge"]) {
      await page.evaluate((mode) => window.card.setConfig({ mode }), mode);
      await page.locator(".tile").waitFor();
      assert.equal(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth,
        ),
        true,
      );
    }
    assert.deepEqual(errors, []);
    console.log("OK", width, language, theme, admin);
    await page.close();
  }
} catch (error) {
  if (current && !current.isClosed())
    await current.screenshot({path:"card-failure.png", fullPage:true});
  throw error;
} finally {
  await browser.close();
}

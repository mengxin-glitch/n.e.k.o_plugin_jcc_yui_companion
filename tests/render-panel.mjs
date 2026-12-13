// Exercise the bundled UI in a browser with local fixtures and no running game or host.
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { test } from "node:test";

const hostRoot = process.argv[2];
if (!hostRoot) throw new Error("Usage: node tests/render-panel.mjs <N.E.K.O source directory>");
const host = createRequire(resolve(hostRoot, "frontend/plugin-manager/package.json"));
const { chromium } = host("playwright");
const pluginPath = "/plugin/jcc_yui_companion/";
const pageUrl = `http://127.0.0.1:48916${pluginPath}ui/`;
const analysis = {
  craft: { plan: [{ item: "合成甲", champion: "甲", components_used: ["弓", "棒"] }] },
  loadout: { champions: [{ champion: "适配乙", fit: 7, items: [{ item: "羊刀", fit: 8 }] }] },
  strength: { entries: [{ name: "强度丙", score: 8 }] },
  augments: { candidates: [{ name: "强化丁", pairing: 3 }] },
  emblems: { options: [{ emblem: "纹章戊", trait: "测试羁绊", holders: [{ champion: "甲" }] }] },
  stars: { champion: "星级己", levels: [{ stars: 2, health: 1000, ability_effect: "技能己" }] },
};

function context(id, locale, messages) {
  const main = id === "main";
  const actions = main
    ? ["companion_control", "companion_vision", "set_event_narration", "set_game_chat_mode"]
    : ["tactics_equipment", "tactics_analyze", "tactics_lineups", "tactics_search", "tactics_reaction"];
  const state = main ? {
    role: "YUI", mode: "quiet", game_installation: { status: "checking" },
    live: {
      in_progress: 0, background_queries: 1, last_tool_call_seconds_ago: 2,
      recent: [
        { tool: "jcc_coach", status: "still_working", seconds: 6 },
        { tool: "jcc_coach", status: "clarify", seconds: 0 },
        { tool: "jcc_augment_pool", status: "no_offer", seconds: 0.5 },
      ],
    },
  } : { role: "YUI", facts: {}, analysis };
  return {
    plugin: { id: "jcc_yui_companion" }, state, actions: actions.map(id => ({ id, entry_id: id })),
    entries: [], i18n: { messages: { [locale]: messages } },
  };
}

for (const [locale, width] of [["zh-CN", 1280], ["en", 390]]) {
  test(`dedicated panel renders the six analysis topics and chat activity at ${width}px`, async () => {
    const messages = JSON.parse(await readFile(new URL(`../i18n/${locale}.json`, import.meta.url), "utf8"));
    const browser = await chromium.launch({
      headless: true,
      ...(process.platform === "win32" ? { channel: "msedge" } : {}),
    });
    try {
      const page = await browser.newPage({ viewport: { width, height: 820 } });
      page.setDefaultTimeout(5000);
      const errors = [];
      page.on("pageerror", error => errors.push(error.message));
      await page.route("**/*", async route => {
        const url = new URL(route.request().url());
        if (url.origin !== new URL(pageUrl).origin || route.request().method() !== "GET") {
          errors.push("Unexpected request");
          return route.abort();
        }
        if (url.pathname === `${pluginPath}ui-info`) {
          return route.fulfill({ json: { has_ui: true, explicitly_registered: true } });
        }
        if (url.pathname === `${pluginPath}hosted-ui/context`) {
          return route.fulfill({ json: context(url.searchParams.get("id"), locale, messages) });
        }
        const asset = url.pathname.slice(`${pluginPath}ui/`.length) || "index.html";
        if (!/^[\w.-]+\.(html|js|css|svg)$/.test(asset)) return route.abort();
        return route.fulfill({ body: await readFile(new URL(`../static/${asset}`, import.meta.url)),
          contentType: { html: "text/html; charset=utf-8", js: "text/javascript", css: "text/css", svg: "image/svg+xml" }[asset.split(".").at(-1)] });
      });
      await page.goto(`${pageUrl}?locale=${locale}`);
      await page.locator(".jcc-nav-button").filter({ hasText: messages["tactics.section.equipment"] }).click();
      const select = page.locator("select").filter({ has: page.locator('option[value="craft"]') });
      for (const [topic, label] of Object.entries({
        craft: "合成甲", loadout: "适配乙", strength: "强度丙", augments: "强化丁", emblems: "纹章戊", stars: "技能己",
      })) {
        await select.selectOption(topic);
        await page.getByText(label, { exact: true }).first().waitFor();
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), topic);
      }
      await page.locator(".jcc-nav-button").filter({ hasText: messages["desktop.companion"] }).click();
      await page.locator(".jcc-call-history summary").click();
      for (const status of ["still_working", "clarify", "no_offer"]) {
        await page.getByText(messages[`panel.toolStatus.${status}`], { exact: true }).waitFor();
      }
      await page.getByText(messages["panel.toolBackground"].replace("{count}", "1"), { exact: true }).waitFor();
      assert.deepEqual(errors, []);
    } finally {
      await browser.close();
    }
  });
}

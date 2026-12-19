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
const analysis = {
  scout: { status: "ok", opponent_units: ["对手甲"], threat_summary: "侦察确认甲", next: "留意反甲。" },
  matchup: { status: "ok", opponent_units: ["对手乙"], threat_summary: "手动确认乙", next: "留意魔抗。" },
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
    ? ["companion_control", "companion_vision", "test_local_board", "set_event_narration", "set_game_chat_mode", "answer_launch_invitation"]
    : ["tactics_equipment", "tactics_analyze", "tactics_lineups", "tactics_search", "tactics_reaction",
      "tactics_explain", "tactics_auto_explain"];
  const state = main ? {
    role: "YUI", mode: "quiet", mouse_assist: true, game_installation: { status: "checking" },
    last_board_source: "shared", last_board_age: 3, sharing_supported: true,
    launch_invitation: "1".repeat(24),
    voice: { connection: "connected", activity: "analyzing", receipts: false },
    live: {
      in_progress: 0, background_queries: 1, last_tool_call_seconds_ago: 2,
      recent: [
        { tool: "jcc_coach", status: "still_working", seconds: 6 },
        { tool: "jcc_coach", status: "clarify", seconds: 0 },
        { tool: "jcc_augment_pool", status: "no_offer", seconds: 0.5 },
      ],
    },
  } : {
    role: "YUI", facts: {}, analysis,
    catalogue: { season: "Test", version: "19.19.2", checked_at: "2026-12-16", stale: false, issues: [],
      local: { saved: 8, total: 8, failed: false }, pack: { tables: 8, images: 247 } },
    item_icons: { ready: 47, total: 49, failed: false },
    local_board: { status: "read", age: 4, gold: 54, round: "3-2", health: 67, shop_prices: [4, null, 3, 1, 2],
      shop: ["金克丝", "扎克", "金克丝", "莉莉娅", "布隆"], item_bar: ["反曲之弓", "反曲之弓", "无用大棒"], equipment: ["鬼索的狂暴之刃"] },
    possible_recipes: [{ item: "鬼索的狂暴之刃", recipe: ["反曲之弓", "无用大棒"] }],
    recipes_until_ms: Date.now() + 2400,
    shop_until_ms: Date.now() + 2300,
    shop_upgrades: [{ name: "金克丝", count: 2, stars: 3, cost: 7, remaining: 47, floor: 50 }],
    worn_equipment: [{ name: "金克丝", equipment: ["朔极之矛"] }],
    lineups: { mode: "browse", status: "ok", entries: [{ lineup_id: "123", name: "射手阵容", units: ["甲"], carries: [] }] },
    explain_tokens: { "lineup.123": "a".repeat(24), craft: "b".repeat(24), scout: "c".repeat(24),
      matchup: "d".repeat(24), augments: "e".repeat(24) },
  };
  return {
    plugin: { id: "jcc_yui_companion" }, state, actions: actions.map(id => ({ id, entry_id: id })),
    entries: [], i18n: { messages: { [locale]: messages } },
  };
}

for (const [locale, width] of [["zh-CN", 1280], ["en", 390]]) {
  test(`dedicated panel renders the six analysis topics and chat activity at ${width}px`, async () => {
    const port = locale === "zh-CN" ? 48916 : 48919;
    const pageUrl = `http://127.0.0.1:${port}${pluginPath}ui/`;
    const messages = JSON.parse(await readFile(new URL(`../i18n/${locale}.json`, import.meta.url), "utf8"));
    const browser = await chromium.launch({
      headless: true,
      ...(process.platform === "win32" ? { channel: "msedge" } : {}),
    });
    try {
      const page = await browser.newPage({ viewport: { width, height: 820 } });
      page.setDefaultTimeout(5000);
      const errors = [];
      const submitted = [];
      const acceptedInvitations = [];
      const states = { main: context("main", locale, messages), tactics: context("tactics", locale, messages) };
      page.on("pageerror", error => errors.push(error.message));
      await page.route("**/*", async route => {
        const url = new URL(route.request().url());
        if (url.origin === new URL(pageUrl).origin && url.pathname === "/security/csrf-token") {
          return route.fulfill({ json: { csrf_token: "fixture" } });
        }
        if (url.origin === new URL(pageUrl).origin && route.request().method() === "POST"
            && url.pathname.startsWith(`${pluginPath}hosted-ui/action/`)) {
          const body = route.request().postDataJSON();
          const action = url.pathname.split("/").at(-1);
          const isInvitation = action === "answer_launch_invitation";
          const isMain = isInvitation || action === "test_local_board" || action === "companion_control";
          if (body.surface_id !== (isMain ? "main" : "tactics") || route.request().headers()["x-csrf-token"] !== "fixture") {
            errors.push("Unexpected surface or missing token");
          }
          if (isInvitation) {
            if (body.args.token !== states.main.state.launch_invitation || body.args.show_panel !== true
                || !["watch", "accept"].includes(body.args.decision)) {
              errors.push("Invitation response did not request the dedicated panel");
            }
            acceptedInvitations.push(body.args.decision);
            states.main.state.mode = body.args.decision === "watch" ? "watching" : "quiet";
            delete states.main.state.launch_invitation;
          } else if (action === "companion_control") {
            if (body.args.action === "adjust_position") states.main.state.position_seconds = 20;
            else if (body.args.action === "finish_position") delete states.main.state.position_seconds;
            else if (body.args.action === "pass_mouse") states.main.state.mouse_always_pass = true;
            else if (body.args.action === "auto_mouse") {
              states.main.state.mouse_assist = true;
              states.main.state.mouse_always_pass = false;
            } else if (body.args.action === "restore_mouse") {
              states.main.state.mouse_assist = false;
              states.main.state.mouse_always_pass = false;
            } else errors.push(`Unexpected mouse action ${body.args.action}`);
          } else if (action === "test_local_board") {
            states.main.state.local_test = "ready";
          } else if (action === "tactics_auto_explain") {
            states.tactics.state.auto_explain = body.args.enabled;
          } else if (action === "tactics_explain") {
            const { key, token } = body.args;
            if (token !== states.tactics.state.explain_tokens[key]) errors.push("Stale explanation");
            submitted.push(key);
            states.tactics.state.explanation = { token, status: "submitted" };
          } else {
            errors.push(`Unexpected action ${action}`);
          }
          return route.fulfill({ json: { result: { status: "submitted" } } });
        }
        if (url.origin !== new URL(pageUrl).origin || route.request().method() !== "GET") {
          errors.push("Unexpected request");
          return route.abort();
        }
        if (url.pathname === `${pluginPath}ui-info`) {
          return route.fulfill({ json: { has_ui: true, explicitly_registered: true } });
        }
        if (url.pathname === `${pluginPath}hosted-ui/context`) {
          return route.fulfill({ json: states[url.searchParams.get("id")] });
        }
        const asset = url.pathname.slice(`${pluginPath}ui/`.length) || "index.html";
        if (!/^[\w.-]+\.(html|js|css|svg|webp)$/.test(asset)) return route.abort();
        return route.fulfill({ body: await readFile(new URL(`../static/${asset}`, import.meta.url)),
          contentType: { html: "text/html; charset=utf-8", js: "text/javascript", css: "text/css", svg: "image/svg+xml", webp: "image/webp" }[asset.split(".").at(-1)] });
      });
      await page.goto(`${pageUrl}?locale=${locale}`);
      await page.locator(".jcc-local-reading").getByText(messages["tactics.localReading"].replace("{age}", "4")).waitFor();
      assert.equal(await page.title(), `${messages["desktop.windowTitle"]} [${port}]`);
      await page.locator(".jcc-brand-mark").evaluate(image => image.decode());
      const shop = page.locator(".jcc-shop-reading");
      const cards = await shop.locator("span").allTextContents();
      assert.equal(cards[0], "金克丝" + messages["tactics.shopPrice"].replace("{price}", "4"));
      assert.equal(cards[1], "扎克" + messages["tactics.planSkip.price"]);
      assert.equal(cards[2], "金克丝" + messages["tactics.shopPrice"].replace("{price}", "3"));
      const upgrade = await shop.locator(".jcc-shop-upgrade").innerText();
      assert.match(upgrade, /金克丝.*2.*3.*7.*47.*50/);
      await page.locator(".jcc-local-reading").getByText(messages["tactics.itemBar"].replace("{names}", "反曲之弓 · 反曲之弓 · 无用大棒")).waitFor();
      const recipes = page.locator(".jcc-recipe-options");
      assert.match(await recipes.innerText(), /反曲之弓 \+ 无用大棒 → 鬼索的狂暴之刃/);
      assert.match(await page.locator(".jcc-worn-items").innerText(), /金克丝\s+朔极之矛/);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await recipes.waitFor({ state: "hidden" });
      await shop.waitFor({ state: "hidden" });
      assert.equal(await page.locator(".jcc-worn-items").count(), 1);
      const icon = `${pluginPath}ui/favicon.svg`;
      states.tactics.state.shop_plan = {
        until_ms: Date.now() + 2000, gold: 39, floor: 30, spend: 7, remaining: 32, check_slots: 1,
        buys: [{ name: "金克丝", form: "", slots: [[0, 5], [2, 4]], available: 2, count: 1, stars: 2, prices: [4], cost: 4, remaining: 35, portrait_url: icon },
          { name: "安妮", form: "", slots: [[1, 3]], available: 1, count: 1, stars: 1, prices: [3], cost: 3, remaining: 32, portrait_url: icon }],
        deferred: [{ name: "布隆", form: "", slots: [[3, 4]], reason: "budget", short: 2 }],
      };
      states.tactics.state.target_progress = { has_records: true, board: ["金克丝"], bench: ["莉莉娅"], reported: [],
        pending: ["安妮"], gaps: [{ name: "金克丝", count: 1, stars: 2 }] };
      states.tactics.state.explain_tokens.shop = "1".repeat(24);
      await page.reload();
      const plan = page.locator(".jcc-shop-plan");
      await plan.getByText(messages["tactics.planTitle"], { exact: true }).waitFor();
      assert.equal(await plan.locator("img").count(), 3);
      assert.equal(await plan.locator(".jcc-offer").nth(2).getAttribute("data-priority"), "first");
      assert.match(await plan.innerText(), /39.*7.*32.*30/);
      assert.match(await plan.locator(".jcc-offer").last().innerText(), /布隆[\s\S]*2/);
      await page.locator(".jcc-roster-detail summary").click();
      assert.match(await page.locator(".jcc-target-members").innerText(), /金克丝.*2.*1|金克丝.*1.*2/);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await plan.waitFor({ state: "hidden" });
      delete states.tactics.state.shop_plan;
      delete states.tactics.state.target_progress;
      states.tactics.state.roster = {
        board: { complete: false, age_seconds: 2, until_ms: Date.now() + 30000, gear_until_ms: Date.now() + 2100, members: [
          { name: "金克丝", stars: 2, confirmed_fields: ["stars"], portrait_url: icon, items: [{ name: "羊刀", url: icon }, { name: "羊刀", url: icon }] },
          { name: "阿卡丽", form: "真实伤害", stars: 1, items: [] },
        ] },
        bench: { complete: false, age_seconds: 51, until_ms: Date.now() + 2300, members: [
          { name: "金克丝", stars: 1, items: [], equipment_complete: true },
        ] },
      };
      await page.reload();
      const board = page.locator('.jcc-unit-group[data-location="board"]');
      const bench = page.locator('.jcc-unit-group[data-location="bench"]');
      await board.getByText("★★", { exact: true }).waitFor();
      await board.getByText(messages["tactics.playerConfirmed"].replace("{fields}", messages["tactics.confirmed.stars"])).waitFor();
      assert.equal(await board.getByText("羊刀", { exact: true }).count(), 2);
      assert.equal(await board.locator("img").count(), 3);
      await board.getByText(messages["tactics.roster.unknown"], { exact: true }).waitFor();
      await bench.getByText(messages["tactics.roster.empty"], { exact: true }).waitFor();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await bench.waitFor({ state: "hidden" });
      assert.equal(await board.locator(".jcc-unit-card").count(), 2);
      assert.equal(await board.getByText("羊刀", { exact: true }).count(), 0);
      await board.getByText("★★", { exact: true }).waitFor();
      states.tactics.state.roster = {};
      states.tactics.state.local_board = { status: "reference", age: 2 };
      states.tactics.state.guide = { complete: false, age_seconds: 2, until_ms: Date.now() + 2500,
        steps: [{ step: 1, level: 6, units: ["莉莉娅", "内瑟斯"] }, { step: 2, units: ["盖伦", "蔚"] }], members: [
        { name: "萨勒芬妮", stars: 2, portrait_url: icon, row: 4, col: 2, carry: true, items: [{ name: "纳什之牙", url: icon }, { name: "纳什之牙", url: icon }] },
      ] };
      await page.reload();
      const guide = page.locator('.jcc-unit-group[data-location="guide"]');
      await guide.getByText(messages["tactics.roster.guide"].replace("{count}", "1")).waitFor();
      assert.equal(await guide.getByText("纳什之牙", { exact: true }).count(), 2);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      const grid = page.locator(".jcc-guide-reading .jcc-board-row");
      assert.equal(await grid.count(), 4);
      assert.equal(await grid.nth(3).locator("div").nth(1).getByAltText("萨勒芬妮").count(), 1);
      await page.locator(".jcc-guide-steps").getByText(messages["tactics.guideLevel"].replace("{level}", "6")).waitFor();
      await page.locator(".jcc-guide-steps").getByText(messages["tactics.guideStep"].replace("{step}", "2")).waitFor();
      await guide.waitFor({ state: "hidden" });
      assert.equal(await grid.count(), 0);
      const until = Date.now() + 3000;
      const option = (row, name) => ({ row, complete: false, age_seconds: 1, until_ms: until,
        members: [{ name, carry: true, stars: 3, portrait_url: icon, items: [] }], matching_units: [name] });
      states.tactics.state.guide = { complete: false, age_seconds: 1, until_ms: until, members: [],
        options: [option(1, "烈娜塔"), option(3, "赛娜")] };
      await page.reload();
      await guide.getByText("烈娜塔", { exact: true }).waitFor();
      await page.locator(".jcc-guide-reading button").nth(1).click();
      await guide.getByText("赛娜", { exact: true }).waitFor();
      assert.doesNotMatch(await guide.innerText(), /烈娜塔/);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      states.tactics.state.guide = null;
      states.tactics.state.local_board = { status: "augments", age: 1 };
      states.tactics.state.augment_panel = { until_ms: Date.now() + 2300, cards: [
        { slot: 1, name: "存心失利", rarity: "金色", image_url: icon, effect: "延后获得金币" },
        { slot: 3, name: "大百宝袋", rarity: "金色", image_url: icon, effect: "获得基础装备" },
      ], rules: { option: "大百宝袋", partial_panel: true } };
      await page.reload();
      const augments = page.locator(".jcc-live-augments");
      await augments.locator('[data-slot="1"]').getByText("存心失利").waitFor();
      await augments.locator('[data-slot="2"]').getByText(messages["tactics.hexMissing"]).waitFor();
      await augments.locator('[data-slot="3"]').getByText(messages["tactics.hexPreferred"]).waitFor();
      assert.equal(await augments.locator("img").count(), 2);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await augments.waitFor({ state: "hidden" });
      states.tactics.state.augment_panel = null;
      states.tactics.state.local_board = { status: "read", age: 1, worn_groups: [{ x: 50, y: 30, equipment: ["朔极之矛"] }] };
      states.tactics.state.worn_until_ms = Date.now() + 2100;
      await page.reload();
      const groups = page.locator(".jcc-gear-groups");
      await groups.getByText(messages["tactics.gearGroups"]).waitFor();
      assert.match(await groups.innerText(), /朔极之矛/);
      await groups.waitFor({ state: "hidden" });
      states.tactics.state.local_board = { status: "lobby" };
      states.tactics.state.worn_equipment = [];
      await page.reload();
      await page.locator(".jcc-local-reading").getByText(messages["panel.lobby"], { exact: true }).waitFor();
      assert.doesNotMatch(await page.locator(".jcc-local-reading").innerText(), /金克丝|3-2/);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await page.locator(".jcc-urgent").getByText(messages["panel.invite"], { exact: true }).waitFor();
      await page.locator(".jcc-urgent").getByRole("button", { name: messages["panel.acceptAndWatch"] }).waitFor();
      async function adjustPosition() {
        const adjust = page.getByRole("button", { name: messages["panel.adjustPosition"], exact: true });
        await adjust.click();
        await page.getByText(messages["panel.moving"], { exact: true }).waitFor();
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
        await page.getByRole("button", { name: messages["panel.finishPosition"].replace("{seconds}", "20"), exact: true }).click();
        await adjust.waitFor();
      }
      const passMouse = page.getByRole("button", { name: messages["panel.passMouse"], exact: true });
      const autoMouse = page.getByRole("button", { name: messages["panel.autoMouse"], exact: true });
      const direct = page.getByRole("tab", { name: messages["panel.directMouse"], exact: true });
      const full = page.getByRole("tab", { name: messages["panel.passMouse"], exact: true });
      assert.equal(await direct.getAttribute("aria-selected"), "true");
      await full.click();
      await page.getByRole("tab", { name: messages["panel.passMouse"], selected: true }).waitFor();
      await direct.click();
      await page.getByRole("tab", { name: messages["panel.directMouse"], selected: true }).waitFor();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await page.locator(".jcc-urgent").getByRole("button", { name: messages["panel.acceptAndWatch"] }).click();
      await page.locator(".jcc-urgent").waitFor({ state: "hidden" });
      await page.getByText(messages["panel.voiceConnection.connected"], { exact: true }).first().waitFor();
      await page.getByText(messages["panel.voiceActivity.analyzing"], { exact: true }).first().waitFor();
      await page.locator(".jcc-toolbar-voice").getByText(messages["panel.sharedBoard"].replace("{seconds}", "3")).waitFor();
      const toggle = page.getByRole("checkbox", { name: messages["tactics.autoExplain"] });
      await toggle.check();
      await page.waitForFunction(() => window.__NEKO_PAYLOAD.state.auto_explain === true);
      const explain = page.getByRole("button", { name: messages["tactics.explain"].replace("{role}", "YUI") });
      const receipt = page.locator(".jcc-explain-receipt");
      async function explainVisible() {
        await explain.click();
        await receipt.waitFor();
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      }
      await page.locator(".jcc-nav-button").filter({ hasText: messages["tactics.section.lineup"] }).click();
      await explainVisible();
      await page.locator(".jcc-nav-button").filter({ hasText: messages["tactics.section.equipment"] }).click();
      const select = page.locator("select").filter({ has: page.locator('option[value="craft"]') });
      for (const [topic, label] of Object.entries({
        craft: "合成甲", loadout: "适配乙", strength: "强度丙", augments: "强化丁", emblems: "纹章戊", stars: "技能己",
      })) {
        await select.selectOption(topic);
        await page.getByText(label, { exact: true }).first().waitFor();
        if (topic === "craft" || topic === "augments") await explainVisible();
        assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), topic);
      }
      await page.locator(".jcc-nav-button").filter({ hasText: messages["tactics.section.matchup"] }).click();
      await page.getByText("侦察确认甲", { exact: true }).waitFor();
      await explainVisible();
      await page.getByRole("button", { name: messages["tactics.manualOpponent"] }).click();
      await page.getByText("手动确认乙", { exact: true }).waitFor();
      await explainVisible();
      assert.deepEqual(submitted, ["lineup.123", "craft", "augments", "scout", "matchup"]);
      assert.equal(await toggle.isChecked(), true);
      states.tactics.state.search = { category: "hero", query: "安妮", entries: [
        { name: "安妮", type: "弈子", image_url: icon, ability_url: icon, ability: "技能测试" },
      ] };
      await page.reload();
      await page.locator(".jcc-nav-button").filter({ hasText: messages["tactics.section.library"] }).click();
      await page.getByText("安妮", { exact: true }).waitFor();
      assert.equal(await page.locator('img[width="46"], img[width="28"]').count(), 2);
      await page.getByText(messages["tactics.localTables"].replace("{saved}", "8").replace("{total}", "8")).waitFor();
      await page.getByText(messages["tactics.offlineReady"].replace("{tables}", "8").replace("{images}", "247")).waitFor();
      await page.getByText(messages["tactics.iconCoverage"].replace("{ready}", "47").replace("{total}", "49")).waitFor();
      await page.getByText(messages["tactics.iconRetry"]).waitFor();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await page.locator(".jcc-nav-button").filter({ hasText: messages["desktop.companion"] }).click();
      assert.deepEqual(acceptedInvitations, ["watch"]);
      await page.getByText(messages["panel.voiceWatchHelp"]).waitFor();
      await passMouse.click();
      await adjustPosition();
      await autoMouse.click();
      await page.getByRole("button", { name: messages["panel.restoreMouse"], exact: true }).click();
      await autoMouse.click();
      await passMouse.waitFor();
      await page.getByRole("button", { name: messages["panel.localTest"] }).click();
      await page.getByText(messages["panel.localReady"], { exact: true }).waitFor();
      await page.getByText(messages["panel.sharedBoard"].replace("{seconds}", "3"), { exact: true }).waitFor();
      await page.locator(".jcc-call-history summary").click();
      for (const status of ["still_working", "clarify", "no_offer"]) {
        await page.getByText(messages[`panel.toolStatus.${status}`], { exact: true }).waitFor();
      }
      await page.getByText(messages["panel.toolBackground"].replace("{count}", "1"), { exact: true }).waitFor();
      states.main.state.mode = "watching";
      await page.reload();
      const paused = page.getByText(messages["panel.voiceWatchPaused"], { exact: true });
      await paused.waitFor();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await page.locator(".jcc-nav-button").filter({ hasText: messages["desktop.companion"] }).click();
      await page.getByText(messages["panel.voiceWatchHelp"], { exact: true }).waitFor();
      states.main.state.voice.receipts = true;
      await page.reload();
      await page.locator(".jcc-toolbar-voice").waitFor();
      assert.equal(await paused.count(), 0);
      assert.deepEqual(errors, []);
    } finally {
      await browser.close();
    }
  });
}

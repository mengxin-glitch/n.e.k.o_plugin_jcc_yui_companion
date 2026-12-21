// Exercise the bundled UI in a browser with local fixtures and no running game or host.
import assert from "node:assert/strict";
import { mkdir, readFile } from "node:fs/promises";
import { createRequire } from "node:module";
import { resolve } from "node:path";
import { test } from "node:test";

const hostRoot = process.argv[2];
if (!hostRoot) throw new Error("Usage: node tests/render-panel.mjs <N.E.K.O source directory>");
const screenshotDir = process.argv[3] ? resolve(process.argv[3]) : undefined;
if (screenshotDir) await mkdir(screenshotDir, { recursive: true });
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
    : ["tactics_equipment", "tactics_analyze", "tactics_lineups", "tactics_search", "tactics_reaction", "tactics_ask_reaction",
      "tactics_window", "tactics_explain", "tactics_auto_explain", "tactics_identify", "tactics_figure_edit"];
  const state = main ? {
    role: "YUI", mode: "quiet", mouse_assist: true, game_installation: { status: "board_available" },
    game_detected: true, board_window_available: true, dedicated_panel_available: true,
    plain_capture_only: false, system_capture_only: false,
    capture_stats: { active: true, ordinary: 0, dark: 1, opened: 1, reused: 8, last_ms: 62 },
    last_board_source: "shared", last_board_age: 3,
    local_board: {
      status: "read", age: 3, round: "4-1", gold: 38, health: 63,
      shop: ["金克丝", "布隆", "梅尔", "扎克", "安妮"],
    },
    launch_invitation: "1".repeat(24),
    voice: { connection: "connected", activity: "analyzing", receipts: false },
    event_narration: { settings: { preview: false, muted_events: [] } },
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
      const reactions = [];
      const windowActions = [];
      const dock = { layout: "compact", follow: true };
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
          if (action === "tactics_window") {
            const operation = body.args.action;
            windowActions.push(operation);
            if (["strip", "compact", "full"].includes(operation)) dock.layout = operation;
            if (["pin", "unpin"].includes(operation)) dock.follow = operation === "pin";
            return route.fulfill({ json: { result: dock } });
          } else if (isInvitation) {
            if (body.args.token !== states.main.state.launch_invitation || body.args.show_panel !== true
                || !["watch", "accept"].includes(body.args.decision)) {
              errors.push("Invitation response did not request the dedicated panel");
            }
            acceptedInvitations.push(body.args.decision);
            states.main.state.mode = body.args.decision === "watch" ? "watching" : "quiet";
            delete states.main.state.launch_invitation;
          } else if (action === "companion_control") {
            if (["capture_auto", "capture_plain", "capture_system"].includes(body.args.action)) {
              states.main.state.plain_capture_only = body.args.action === "capture_plain";
              states.main.state.system_capture_only = body.args.action === "capture_system";
              delete states.main.state.capture_stats;
            } else if (body.args.action === "adjust_position") states.main.state.position_seconds = 20;
            else if (body.args.action === "finish_position") delete states.main.state.position_seconds;
            else if (body.args.action === "pass_mouse") states.main.state.mouse_always_pass = true;
            else if (body.args.action === "auto_mouse") {
              states.main.state.mouse_assist = true;
              states.main.state.mouse_always_pass = false;
            } else if (body.args.action === "restore_mouse") {
              states.main.state.mouse_assist = false;
              states.main.state.mouse_always_pass = false;
            } else errors.push(`Unexpected mouse action ${body.args.action}`);
          } else if (action === "tactics_reaction" || action === "tactics_ask_reaction") {
            const retry = action === "tactics_ask_reaction";
            reactions.push(retry ? "retry" : body.args.outcome);
            states.tactics.state.reaction = { outcome: "battle_win", round: "3-2" };
            states.tactics.state.reaction_delivery = { status: retry ? "submitted" : "failed", submitted: retry };
            return route.fulfill({ json: { result: { response_submitted: retry } } });
          } else if (action === "test_local_board") {
            states.main.state.local_test = "ready";
            states.main.state.figure_model = "ready";
          } else if (action === "tactics_figure_edit") {
            const frame = states.tactics.state.figures;
            const { token, operation, name } = body.args;
            if (!frame || frame.token !== token) errors.push("Invalid hold token");
            else if (operation === "hold") frame.held = true;
            else if (operation === "release") frame.held = false;
            else if (operation === "forget" && frame.held && frame.learned.includes(name)) {
              frame.learned = frame.learned.filter(item => item !== name);
              frame.known = frame.learned.length;
              for (const point of frame.positions) {
                if (point.confirmed === name) delete point.confirmed;
                if (point.name === name) delete point.name;
              }
            } else errors.push("Invalid figure operation");
          } else if (action === "tactics_identify") {
            const frame = states.tactics.state.figures;
            const { token, index, name } = body.args;
            if (!frame?.held || frame.token !== token || index !== 1 || !frame.names.includes(name)) {
              errors.push("Invalid frame or identity");
            } else {
              frame.positions[index].confirmed = name;
              frame.learned = ["金克丝", "布隆", name];
              frame.known = frame.learned.length;
            }
          } else if (action === "tactics_lineups") {
            const { mode, query, page: number } = body.args;
            if (mode === "search" && query !== "金克丝 爵士乐") errors.push("Search terms lost");
            const names = ["爵士拼多多 · 金克丝", "五杀天使 · 凯尔", "爵士九五", "非主流 · 格雷福斯", "主宰 · 格雷福斯", "爵士拼多多 · 凯尔"];
            states.tactics.state.lineups = { mode, query, status: "ok", season: "棱彩音乐盛典", version: "19.19.3",
              page: number, total: query ? 1 : 44, pages: query ? 1 : 8,
              entries: (query ? names.slice(0, 1) : number === 1 ? names : ["舞者 · 佛耶戈"]).map((name, i) => ({
                lineup_id: `${number}-${i}`, name, carries: [], units: name.split(" · "), early_game: "保留前排和输出装",
              })) };
          } else if (action === "tactics_search") {
            if (body.args.category !== "augment" || body.args.query !== "30点经验") errors.push("Bad local effect query");
            states.tactics.state.search = { ...body.args, status: "ok", entries: [
              { name: "知识下载 II", rarity: "金色", effect: "获得30点经验。" },
            ] };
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
      const extra = page.locator(".jcc-match-extra");
      if (!await extra.evaluate(node => node.open)) await extra.locator("summary").first().click();
      await extra.getByRole("button", { name: messages["tactics.outcome.battle_win"], exact: true }).click();
      await extra.getByText(messages["tactics.responseNotSubmitted"], { exact: true }).waitFor();
      await extra.getByRole("button", { name: messages["tactics.askAgain"].replace("{role}", "YUI"), exact: true }).click();
      await extra.getByText(messages["tactics.responseSubmitted"], { exact: true }).waitFor();
      assert.deepEqual(reactions, ["battle_win", "retry"]);
      delete states.tactics.state.reaction;
      delete states.tactics.state.reaction_delivery;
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
      states.tactics.state.figures = {
        status: "ready", round: "4-1", known: 2, token: "9".repeat(24), held: false, learned: ["布隆", "金克丝"],
        until_ms: Date.now() + 24000, live_until_ms: Date.now() + 6000,
        names: ["安妮", "金克丝", "布隆", "梅尔", "扎克"],
        positions: [{ x: 37, y: 35, name: "布隆" }, { x: 58, y: 38 }, { x: 24, y: 61, confirmed: "金克丝" },
          { x: 42, y: 63 }, { x: 72, y: 64 }],
      };
      await page.reload();
      const figures = page.locator(".jcc-figures");
      await figures.getByText(messages["tactics.figureMaybe"].replace("{name}", "布隆")).waitFor();
      await figures.getByText(messages["tactics.figureUnknown"]).first().click();
      const pick = figures.getByLabel(messages["tactics.figurePick"]);
      const filter = figures.getByLabel(messages["tactics.figureFind"]);
      const map = figures.getByRole("group", { name: messages["tactics.figureMap"] });
      await map.getByRole("button").nth(0).click();
      assert.equal(await pick.inputValue(), "布隆");
      await map.getByRole("button").nth(1).click();
      await filter.fill("不存在");
      assert.equal(await pick.isDisabled(), true);
      await filter.fill("安");
      assert.equal(await pick.inputValue(), "安妮");
      const confirm = figures.getByRole("button", { name: messages["tactics.figureConfirm"] });
      await confirm.waitFor();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await figures.getByRole("button", { name: "金克丝", exact: true }).click();
      assert.equal(await pick.inputValue(), "金克丝");
      await pick.selectOption("安妮");
      if (screenshotDir) {
        await figures.screenshot({ path: resolve(screenshotDir, `${locale}-${width}-figures.png`) });
      }
      await confirm.click();
      await map.locator('button[aria-pressed="true"]').filter({ hasText: "4" }).waitFor();
      assert.equal(await pick.inputValue(), "__empty__");
      await figures.getByText("2 · ✓ 安妮").click();
      await pick.selectOption("梅尔");
      await confirm.click();
      await figures.getByText("2 · ✓ 梅尔").click();
      const forget = figures.getByRole("button", { name: messages["tactics.figureForget"].replace("{name}", "梅尔") });
      await forget.click();
      await figures.getByRole("button", { name: messages["tactics.figureCancel"] }).click();
      assert.equal(states.tactics.state.figures.known, 3);
      await forget.click();
      await figures.getByRole("button", { name: messages["tactics.figureForgetYes"] }).click();
      await figures.getByText(`2 · ${messages["tactics.figureUnknown"]}`).waitFor();
      assert.equal(states.tactics.state.figures.known, 2);
      await figures.getByRole("button", { name: messages["tactics.figureResume"] }).click();
      await map.waitFor({ state: "hidden" });
      assert.equal(states.tactics.state.figures.held, false);
      states.tactics.state.figures.live_until_ms = Date.now() - 100;
      states.tactics.state.figures.until_ms = Date.now() + 1800;
      await page.reload();
      await figures.getByText(messages["tactics.figureFrozen"]).waitFor();
      await figures.waitFor({ state: "hidden" });
      states.tactics.state.figures = { status: "unavailable" };
      await page.reload();
      await page.getByText(messages["tactics.figureUnavailable"]).waitFor();
      for (const [status, key] of [["obscured", "figureObscured"], ["bars", "figureBars"], ["catalogue", "figureCatalogue"]]) {
        states.tactics.state.figures = { status, until_ms: Date.now() + 6000 };
        await page.reload();
        await page.getByText(messages[`tactics.${key}`]).waitFor();
      }
      delete states.tactics.state.figures;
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
      states.tactics.state.local_board = { status: "backend_missing" };
      await page.reload();
      await page.locator(".jcc-local-reading").getByText(messages["panel.diagnostic.board.backendMissing"]).waitFor();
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
      await page.getByText(messages["panel.captureActive"], { exact: true }).waitFor();
      await page.getByText(messages["panel.captureStats"].replace("{ordinary}", "0").replace("{dark}", "1")
        .replace("{opened}", "1").replace("{reused}", "8").replace("{ms}", "62"), { exact: true }).waitFor();
      await page.getByText(messages["panel.capturePlain"], { exact: true }).click();
      await page.getByText(messages["panel.capturePlainHint"], { exact: true }).waitFor();
      assert.equal(await page.getByText(messages["panel.captureSystem"], { exact: true }).count(), 0);
      assert.equal(await page.getByText(messages["panel.captureActive"], { exact: true }).count(), 0);
      await page.getByText(messages["panel.captureAuto"], { exact: true }).click();
      await page.getByText(messages["panel.captureAutoHint"], { exact: true }).waitFor();
      await page.getByText(messages["panel.captureSystem"], { exact: true }).click();
      await page.getByText(messages["panel.captureSystemHint"], { exact: true }).waitFor();
      assert.equal(states.main.state.system_capture_only, true);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      await page.getByText(messages["panel.captureAuto"], { exact: true }).click();
      await page.getByText(messages["panel.captureAutoHint"], { exact: true }).waitFor();
      assert.equal(states.main.state.mode, "watching");
      const diagnostics = page.locator(".jcc-runtime-diagnostics");
      const narrationDiagnostic = diagnostics.locator(".jcc-diagnostic").filter({
        hasText: messages["panel.diagnostic.narration"],
      });
      await diagnostics.getByText(messages["panel.diagnostic.title"], { exact: true }).waitFor();
      await diagnostics.getByText(messages["panel.diagnostic.game.boardReady"], { exact: true }).waitFor();
      await diagnostics.getByText(messages["panel.diagnostic.board.ready"], { exact: true }).waitFor();
      const readSummary = messages["panel.diagnostic.board.readSummary"]
        .replace("{age}", "3")
        .replace("{facts}", [
          messages["panel.diagnostic.board.round"].replace("{round}", "4-1"),
          messages["panel.diagnostic.board.gold"].replace("{gold}", "38"),
          messages["panel.diagnostic.board.health"].replace("{health}", "63"),
          messages["panel.diagnostic.board.shopCount"].replace("{count}", "5"),
        ].join(" · "));
      await diagnostics.getByText(readSummary, { exact: true }).waitFor();
      assert.doesNotMatch(await page.locator("body").innerText(), /\{pending\}|\{deferred\}|\{duplicates\}/);
      await diagnostics.getByText(messages["panel.diagnostic.voice"], { exact: true }).waitFor();
      await diagnostics.getByText(messages["panel.diagnostic.panel.registered"], { exact: true }).waitFor();
      await page.getByRole("button", { name: messages["panel.localTest"] }).click();
      await page.getByText(messages["panel.figureReady"], { exact: true }).waitFor();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      if (screenshotDir) {
        await page.screenshot({ path: resolve(screenshotDir, `${locale}-${width}.png`), fullPage: true });
      }
      states.main.state.last_board_age = 27;
      states.main.state.local_test = "backend_missing";
      states.main.state.local_board = { status: "backend_missing" };
      await page.reload();
      await page.locator(".jcc-nav-button").filter({ hasText: messages["desktop.companion"] }).click();
      await page.locator(".neko-badge").filter({ hasText: messages["panel.localBackendMissing"] }).waitFor();
      await diagnostics.getByText(messages["panel.diagnostic.board.backendMissing"], { exact: true }).waitFor();
      await diagnostics.getByText(messages["panel.diagnostic.board.backendMissingHint"], { exact: true }).waitFor();
      if (screenshotDir && locale === "zh-CN") {
        await page.screenshot({ path: resolve(screenshotDir, `${locale}-${width}-ocr-backend-missing.png`), fullPage: true });
      }
      states.main.state.local_test = "";
      states.main.state.last_board_age = 3;
      states.main.state.local_board = {
        status: "read", age: 3, round: "4-1", gold: 38, health: 63,
        shop: ["金克丝", "布隆", "梅尔", "扎克", "安妮"],
      };
      await page.reload();
      await page.locator(".jcc-nav-button").filter({ hasText: messages["desktop.companion"] }).click();
      await page.getByText(messages["panel.voiceWatchHelp"]).waitFor();
      await passMouse.click();
      await adjustPosition();
      await autoMouse.click();
      await page.getByRole("button", { name: messages["panel.restoreMouse"], exact: true }).click();
      await autoMouse.click();
      await passMouse.waitFor();
      await page.getByRole("button", { name: messages["panel.localTest"] }).click();
      await page.getByText(messages["panel.localReady"], { exact: true }).waitFor();
      await diagnostics.getByText(readSummary, { exact: true }).waitFor();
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
      await narrationDiagnostic.getByText(messages["panel.diagnostic.narration.receiptsMissing"], { exact: true }).waitFor();
      states.main.state.event_narration.settings.preview = true;
      await page.reload();
      await page.locator(".jcc-nav-button").filter({ hasText: messages["desktop.companion"] }).click();
      await narrationDiagnostic.getByText(messages["panel.diagnostic.narration.preview"], { exact: true }).waitFor();
      states.main.state.event_narration.settings.preview = false;
      states.main.state.event_narration.settings.muted_events = ["tactical_tip"];
      await page.reload();
      await page.locator(".jcc-nav-button").filter({ hasText: messages["desktop.companion"] }).click();
      await narrationDiagnostic.getByText(messages["panel.diagnostic.narration.muted"], { exact: true }).waitFor();
      states.main.state.event_narration.settings.muted_events = [];
      states.main.state.voice.receipts = true;
      await page.reload();
      await page.locator(".jcc-nav-button").filter({ hasText: messages["desktop.companion"] }).click();
      await page.locator(".jcc-toolbar-voice").waitFor();
      await narrationDiagnostic.getByText(messages["panel.diagnostic.narration.ready"], { exact: true }).waitFor();
      assert.equal(await paused.count(), 0);
      states.main.state.last_board_age = 27;
      states.main.state.look_failed = false;
      await page.reload();
      await page.locator(".jcc-nav-button").filter({ hasText: messages["desktop.companion"] }).click();
      await diagnostics.getByText(readSummary, { exact: true }).waitFor();
      await diagnostics.getByText(messages["panel.sharedBoard"].replace("{seconds}", "27"), { exact: true }).waitFor();
      assert.equal(await diagnostics.getByText(messages["panel.diagnostic.board.stale"], { exact: true }).count(), 0);
      states.main.state.local_board = { status: "waiting" };
      await page.reload();
      await page.locator(".jcc-nav-button").filter({ hasText: messages["desktop.companion"] }).click();
      await diagnostics.getByText(messages["panel.diagnostic.board.stale"], { exact: true }).waitFor();
      const staleEvidence = messages["panel.sharedBoard"].replace("{seconds}", "27");
      await diagnostics.getByText(messages["panel.diagnostic.board.staleDetail"].replace("{evidence}", staleEvidence), { exact: true }).waitFor();
      if (screenshotDir && locale === "zh-CN") {
        await page.screenshot({ path: resolve(screenshotDir, `${locale}-${width}-stale-state.png`), fullPage: true });
      }
      states.main.state.game_detected = false;
      states.main.state.board_window_available = false;
      states.main.state.game_installation.status = "configured_missing";
      states.main.state.look_failed = true;
      states.main.state.voice.connection = "off";
      states.main.state.voice.receipts = false;
      states.main.state.dedicated_panel_available = false;
      await page.reload();
      await page.locator(".jcc-nav-button").filter({ hasText: messages["desktop.companion"] }).click();
      await diagnostics.getByText(messages["panel.installation.configured_missing"], { exact: true }).waitFor();
      await diagnostics.getByText(messages["panel.diagnostic.board.failed"], { exact: true }).waitFor();
      await diagnostics.getByText(messages["panel.diagnostic.board.failedDetail"].replace("{evidence}", staleEvidence), { exact: true }).waitFor();
      await diagnostics.getByText(messages["panel.voiceConnection.off"], { exact: true }).waitFor();
      await diagnostics.getByText(messages["panel.diagnostic.voice.receiptsMissingShort"], { exact: true }).waitFor();
      await diagnostics.getByText(messages["panel.diagnostic.panel.unavailable"], { exact: true }).waitFor();
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      if (screenshotDir && locale === "zh-CN") {
        await page.screenshot({ path: resolve(screenshotDir, `${locale}-${width}-issue-state.png`), fullPage: true });
      }
      // The regular page may change its own layout, but must not move a browser window.
      const control = key => page.locator(".jcc-window-actions").getByRole("button", { name: messages[`desktop.${key}`], exact: true });
      await control("compact").click();
      await page.locator('.jcc-dock[data-layout="compact"]').waitFor();
      await control("full").click();
      assert.deepEqual(windowActions, []);
      states.main = context("main", locale, messages);
      states.tactics = context("tactics", locale, messages);
      delete states.main.state.launch_invitation;
      Object.assign(states.main.state, { mode: "watching", vision_tokens: { look: "f".repeat(24) } });
      const dockDeadline = Date.now() + 30000;
      Object.assign(states.tactics.state, {
        facts: { round: "3-2", health: 67, gold: 54, level: 6 },
        advice_round: "3-2", advice: [{ next: "这轮先留 50 金，等下一轮再升人口。" }],
        recipes_until_ms: dockDeadline, shop_until_ms: dockDeadline,
        shop_plan: { until_ms: dockDeadline, gold: 54, floor: 50, spend: 4, remaining: 50, check_slots: 0,
          buys: [{ name: "金克丝", form: "", available: 1, count: 1, stars: 2, cost: 4, prices: [4], remaining: 50 }], deferred: [] },
        figures: { status: "ready", token: "2".repeat(24), round: "3-2", positions: [{ x: 32, y: 45 }],
          until_ms: dockDeadline, live_until_ms: dockDeadline, names: ["金克丝"] },
      });
      const size = locale === "zh-CN" ? { width: 400, height: 338 } : { width: 322, height: 258 };
      await page.setViewportSize(size);
      await page.goto(`${pageUrl}?locale=${locale}&test=dock#overlay`);
      const small = page.locator(".jcc-dock");
      const pin = control("pin");
      const fits = () => small.evaluate(el => el.scrollWidth <= innerWidth && el.scrollHeight <= innerHeight
        && document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight);
      await small.locator('button[aria-pressed="true"]').waitFor();
      assert.equal(await page.title(), `${messages["desktop.windowTitle"]} [${port}] · HUD`);
      assert.deepEqual(await small.locator("dd").allTextContents(), ["3-2", "67", "54", "6"]);
      assert.match(await small.locator('[data-kind="buy"]').innerText(), /金克丝/);
      assert.match(await small.locator('[data-kind="gear"]').innerText(), /鬼索/);
      assert.ok(await fits(), "compact panel must fit the available viewport");
      if (locale === "zh-CN") assert.ok(await small.locator(".jcc-dock-feed").evaluate(el => el.scrollHeight <= el.clientHeight));
      if (screenshotDir) await page.screenshot({ path: resolve(screenshotDir, `${locale}-compact.png`) });
      await pin.click();
      await small.locator('button[aria-pressed="false"]').waitFor();
      await pin.click();
      await small.locator('button[aria-pressed="true"]').waitFor();
      await control("strip").click();
      await page.setViewportSize({ width: size.width, height: 66 });
      await small.locator('.jcc-dock-feed').waitFor({ state: "detached" });
      assert.ok(await fits(), "strip controls and numbers must remain visible");
      if (screenshotDir) await page.screenshot({ path: resolve(screenshotDir, `${locale}-strip.png`) });
      await control("compact").click();
      await page.setViewportSize(size);
      await small.locator(".jcc-dock-figures").filter({ hasText: "· 1" }).click();
      await page.setViewportSize({ width: 1080, height: 730 });
      await page.locator(".jcc-figures").waitFor();
      await page.getByRole("group", { name: messages["tactics.figureMap"] }).waitFor();
      assert.equal(states.tactics.state.figures.held, true);
      await page.getByRole("button", { name: messages["tactics.figureResume"] }).click();
      await page.getByRole("group", { name: messages["tactics.figureMap"] }).waitFor({ state: "hidden" });
      await control("compact").click();
      await page.setViewportSize(size);
      await small.locator("button[aria-pressed='true']:enabled").waitFor();
      assert.deepEqual(windowActions, ["attach", "unpin", "pin", "strip", "compact", "full", "compact"]);
      const state = states.tactics.state;
      delete state.shop_plan;
      state.shop_until_ms = state.recipes_until_ms = Date.now() + 1500;
      state.advice_round = "3-1";
      await page.evaluate(() => window.NekoUiKit.api.refresh());
      await small.locator('[data-kind="shop"]').waitFor();
      await page.evaluate(() => window.dispatchEvent(new Event("blur")));
      await small.locator(".jcc-dock-tip").first().waitFor({ state: "detached" });
      assert.ok(await small.isVisible() && await control("full").isVisible());
      assert.equal(await small.locator("dd").count(), 4);
      assert.equal(await small.getByText(/金克丝|鬼索|先留 50/).count(), 0);
      state.local_board = { status: "augments" };
      state.augment_panel = { until_ms: Date.now() + 30000, cards: [
        { slot: 1, name: "存心失利", rarity: "金色", effect: "在输掉你的战斗环节之后，获得2金币和一次免费的商店刷新。" },
        { slot: 2, name: "治疗法球 II", rarity: "金色", effect: "在一名敌人倒下时，相距最近的那个己方弈子获得575治疗效果。" },
        { slot: 3, name: "知识下载 II", rarity: "金色", effect: "获得30点经验。" },
      ], rules: { option: "知识下载 II", reason: "经验能让你更早升人口，补上前排。" } };
      await page.evaluate(() => window.NekoUiKit.api.refresh());
      await small.locator('.jcc-dock-choices [data-pick="true"]').getByText("知识下载 II").waitFor();
      assert.equal(await small.locator(".jcc-dock-choices summary").count(), 3);
      assert.ok(await fits());
      if (screenshotDir) await page.screenshot({ path: resolve(screenshotDir, `${locale}-choices.png`) });
      await small.locator('.jcc-dock-choices [data-slot="1"] summary').click();
      await small.locator('.jcc-dock-choices [data-slot="1"] p').waitFor();
      await small.locator(".jcc-dock-lookup").click();
      await small.locator(".jcc-hex-lookup input").fill("30点经验");
      await small.locator(".jcc-hex-lookup button").click();
      await small.locator(".jcc-hex-lookup article").getByText("获得30点经验。").waitFor();
      await small.locator(".jcc-dock-lookup").click();
      state.local_board = { status: "waiting" };
      state.scan = { reason: "mouse_busy", last_success: 5 };
      state.lineups = null;
      state.augment_panel = null;
      await page.evaluate(() => window.NekoUiKit.api.refresh());
      await small.getByText(messages["look.mouse_busy"], { exact: false }).waitFor();
      await small.locator(".jcc-dock-guides").click();
      await page.setViewportSize({ width, height: 820 });
      await page.locator(".jcc-page-count").filter({ hasText: "44" }).waitFor();
      assert.equal(await page.locator(".jcc-library-row").count(), 6);
      assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
      if (screenshotDir) await page.screenshot({ path: resolve(screenshotDir, `${locale}-lineups.png`) });
      await page.getByRole("button", { name: messages["tactics.guidesNext"], exact: true }).click();
      await page.locator(".jcc-library-row").getByText("舞者 · 佛耶戈", { exact: true }).first().waitFor();
      await page.locator(".jcc-lineup-search").fill("金克丝 爵士乐");
      await page.getByRole("button", { name: messages["tactics.consultSearch"], exact: true }).click();
      await page.locator(".jcc-library-row strong").filter({ hasText: "金克丝" }).waitFor();
      assert.deepEqual(errors, []);
    } finally {
      await browser.close();
    }
  });
}

import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import {
  createDesktopClient,
  desktopLocale,
  startupText,
  supportedLocale,
} from "../static/client.js";

const origin = "http://127.0.0.1:48916";
const pluginRoot = `${origin}/plugin/jcc_yui_companion/`;
const page = new URL("ui/?locale=en", pluginRoot);
const json = (data, status = 200, headers = {}) => new Response(JSON.stringify(data), { status, headers });
const makeContext = (id, marker = "first") => ({
  state: { marker },
  actions: (id === "main" ? ["companion_control", "companion_vision", "set_event_narration"] : ["tactics_lineups"]).map(id => ({ id })),
  i18n: {
    messages: {
      "zh-CN": { "hello": "你好，{role}", "desktop.connectionError": "连接失败 {message}" },
      "en": { "hello": "Hello, {role}" },
    },
  },
});
const idFrom = url => new URL(url).searchParams.get("id");

beforeEach(() => {
  globalThis.window = { __NEKO_PAYLOAD: {} };
});

function clientWith(fetcher, options = {}) {
  return createDesktopClient({ page, locale: "en", kit: { api: {} }, fetcher, ...options });
}

function registeredUiInfo(url) {
  if (url.pathname !== `${new URL(pluginRoot).pathname}ui-info`) return null;
  return json({ has_ui: true, explicitly_registered: true });
}

test("generated assets match their sources and record the bundled host UI kit", async () => {
  const generated = JSON.parse(await readFile(new URL("../static/build.json", import.meta.url), "utf8"));
  assert.ok(generated.host.commit === null || /^[0-9a-f]{40}$/.test(generated.host.commit));
  assert.equal(Object.keys(generated.host.files).length, 3);
  assert.ok(Object.values(generated.host.files).every(hash => /^[0-9a-f]{64}$/.test(hash)));
  for (const [name, expected] of Object.entries(generated.sources)) {
    const source = await readFile(new URL(`../${name}`, import.meta.url), "utf8");
    assert.equal(createHash("sha256").update(source.replace(/\r\n/g, "\n")).digest("hex"), expected, `Rebuild ${name}`);
  }
  const html = await readFile(new URL("../static/index.html", import.meta.url), "utf8");
  assert.ok(!html.includes("iframe"));
  assert.ok(!html.includes("/ui/plugins/"));
  assert.ok(html.includes("./desktop.js"));
  assert.ok(html.includes("./startup-locales.js"));
  assert.ok(generated.sources["i18n/en.json"]);
  assert.ok(generated.sources["i18n/zh-CN.json"]);
  const startupLocales = await readFile(new URL("../static/startup-locales.js", import.meta.url), "utf8");
  assert.match(startupLocales, /"desktop\.loading"/);
  assert.match(startupLocales, /"zh-CN"/);
  const desktop = await readFile(new URL("../static/desktop.js", import.meta.url), "utf8");
  assert.match(desktop, /document\.body\.classList\.remove\("jcc-loading"\)/);
  assert.match(desktop, /root\.replaceChildren\(\)/);
});

test("the dedicated page prefers the launch language and falls back to the host locale", async () => {
  const requests = [];
  const fetcher = async url => {
    requests.push(url);
    return json({ locale: "zh-TW" });
  };
  const noOverride = new URL("ui/", pluginRoot);
  assert.equal(await desktopLocale(noOverride, "en-US", fetcher), "zh-CN");
  assert.match(requests[0].pathname, /\/plugin\/jcc_yui_companion\/ui-api\/locale$/);

  const requested = new URL("ui/?locale=en-US", pluginRoot);
  assert.equal(await desktopLocale(requested, "zh-CN", fetcher), "en");
  assert.equal(requests.length, 1);
  assert.equal(supportedLocale("zh-Hant"), "zh-CN");
  assert.equal(supportedLocale("en-GB"), "en");
  assert.equal(startupText("zh-CN", "desktop.retry"), "重新连接");
  assert.equal(startupText("en", "desktop.retry"), "Reconnect");
});

test("refresh combines both surfaces and reuses an in-flight refresh", async () => {
  const calls = [];
  const client = clientWith(async url => {
    calls.push(url);
    if (url.pathname.endsWith("/ui-info")) return registeredUiInfo(url);
    return json(makeContext(idFrom(url)));
  });
  await Promise.all([client.refresh(), client.refresh()]);
  assert.equal(calls.length, 3);
  assert.ok(calls.every(url => url.origin === origin));
  assert.ok(calls.every(url => url.pathname.startsWith("/plugin/jcc_yui_companion/")));
  assert.equal(client.snapshot().connected, true);
  assert.equal(client.snapshot().companion.state.marker, "first");
  assert.equal(client.translate("hello", { role: "Yui" }), "Hello, Yui");
  await client.refresh();
  assert.equal(calls.filter(url => url.pathname.endsWith("/ui-info")).length, 1);
  client.dispose();
});

for (const staleResponse of ["success", "failure"]) {
  test(`a late poll ${staleResponse} cannot cover a completed action`, async () => {
    const pending = Promise.withResolvers();
    const entered = Promise.withResolvers();
    let marker = "initial";
    let writes = 0;
    const client = clientWith(async (url, options) => {
      if (url.pathname.endsWith("/ui-info")) return registeredUiInfo(url);
      if (url.pathname.endsWith("/csrf-token")) return json({ csrf_token: "test" });
      if (options.method === "POST") {
        writes++;
        marker = "updated";
        return json({ result: { status: "ok" } });
      }
      const id = idFrom(url);
      const reading = marker;
      if (reading === "stale" && id === "main") {
        entered.resolve();
        await pending.promise;
        if (staleResponse === "failure") return json({ detail: "obsolete" }, 503);
      }
      return json(makeContext(id, reading));
    });
    await client.refresh();
    const seen = [];
    client.subscribe(state => seen.push([state.companion.state.marker, state.tactics.state.marker]));
    marker = "stale";
    const poll = client.refresh();
    await entered.promise;
    await client.call("companion_control", { action: "quiet" });
    const afterAction = client.refresh();
    pending.resolve();
    await Promise.all([poll, afterAction]);
    assert.equal(writes, 1);
    assert.deepEqual(seen, [["updated", "updated"]]);
    assert.equal(client.snapshot().connected, true);
    client.dispose();
  });
}

test("continuous actions bound refresh work and never publish a stale pair", async () => {
  let updates = 0;
  let busy = false;
  let reads = 0;
  const client = clientWith(async (url, options) => {
    if (url.pathname.endsWith("/ui-info")) return registeredUiInfo(url);
    if (url.pathname.endsWith("/csrf-token")) return json({ csrf_token: "test" });
    if (options.method === "POST") {
      updates++;
      return json({ result: { status: "ok" } });
    }
    const id = idFrom(url);
    const before = updates;
    if (id === "main" && busy) {
      reads++;
      if (reads <= 5) await client.call("companion_control", { action: "quiet" });
    }
    return json(makeContext(id, before));
  });
  await client.refresh();
  busy = true;
  await client.refresh();
  assert.equal(reads, 3);
  assert.equal(client.snapshot().connected, true);
  assert.equal(client.snapshot().companion.state.marker, 0);
  assert.equal(client.snapshot().tactics.state.marker, 0);
  busy = false;
  await client.refresh();
  assert.equal(client.snapshot().companion.state.marker, 3);
  assert.equal(client.snapshot().tactics.state.marker, 3);
  client.dispose();
});

test("a partial refresh failure preserves the last complete match snapshot", async () => {
  let failing = false;
  const client = clientWith(async url => {
    if (url.pathname.endsWith("/ui-info")) return registeredUiInfo(url);
    const id = idFrom(url);
    if (failing && id === "tactics") return json({ detail: "offline" }, 503);
    return json(makeContext(id, failing ? "newer" : "original"));
  });
  await client.refresh();
  failing = true;
  await assert.rejects(client.refresh(), /offline/);
  assert.equal(client.snapshot().connected, false);
  assert.equal(client.snapshot().companion.state.marker, "original");
  assert.equal(client.snapshot().tactics.state.marker, "original");
  assert.match(client.snapshot().error, /Connection interrupted.*offline/);
  client.dispose();
});

test("a stopped plugin has a reconnectable error", async () => {
  const client = clientWith(async url => {
    if (url.pathname.endsWith("/ui-info")) return registeredUiInfo(url);
    return json({ state: {}, actions: [], i18n: { messages: {} } });
  });
  await assert.rejects(client.refresh(), /Start Yui JCC Companion/);
  assert.equal(client.snapshot().connected, false);
  client.dispose();
});

test("an unavailable static UI endpoint gives an upgrade message and never calls missing routes", async () => {
  const calls = [];
  const client = clientWith(async url => {
    calls.push(url);
    return json({ detail: "Not Found" }, 404);
  });
  await assert.rejects(client.refresh(), /Not Found/);
  assert.match(client.snapshot().error, /The dedicated window is unavailable/);
  assert.equal(calls.length, 1);
  assert.match(calls[0].pathname, /\/plugin\/jcc_yui_companion\/ui-info$/);
  client.dispose();
});

test("a non-JSON host page cannot replace the last complete context", async () => {
  let damaged = false;
  const client = clientWith(async url => {
    if (url.pathname.endsWith("/ui-info")) return registeredUiInfo(url);
    if (damaged && url.searchParams.get("id") === "tactics") {
      return new Response("<html>login</html>", { status: 200 });
    }
    return json(makeContext(idFrom(url), damaged ? "changed" : "original"));
  });
  await client.refresh();
  damaged = true;
  await assert.rejects(client.refresh(), /unexpected response/i);
  assert.equal(client.snapshot().companion.state.marker, "original");
  assert.equal(client.snapshot().tactics.state.marker, "original");
  client.dispose();
});

test("actions use the correct surface and the host CSRF token", async () => {
  const posts = [];
  let tokens = 0;
  const client = clientWith(async (url, options) => {
    if (url.pathname.endsWith("/ui-info")) return registeredUiInfo(url);
    if (url.pathname === "/security/csrf-token") {
      tokens++;
      return json({ csrf_token: "test-token" });
    }
    if (options.method === "POST") {
      posts.push(options);
      return json({ result: { status: "ok" } });
    }
    return json(makeContext(idFrom(url)));
  });
  await client.refresh();
  assert.deepEqual(await client.call("companion_control", { action: "quiet" }), { status: "ok" });
  await client.call("set_event_narration", { setting: "health_drop", enabled: false });
  await client.call("tactics_lineups", { mode: "browse" });
  await client.call("companion_vision", { action: "watch", token: "current-panel" });
  assert.equal(tokens, 1);
  assert.equal(JSON.parse(posts[0].body).surface_id, "main");
  const narration = JSON.parse(posts[1].body);
  assert.equal(narration.surface_id, "main");
  assert.deepEqual(narration.args, { setting: "health_drop", enabled: false });
  assert.equal(JSON.parse(posts[2].body).surface_id, "tactics");
  assert.equal(JSON.parse(posts[3].body).surface_id, "main");
  assert.deepEqual(JSON.parse(posts[3].body).args, { action: "watch", token: "current-panel" });
  assert.equal(posts[0].headers["X-CSRF-Token"], "test-token");
  assert.equal(posts[0].credentials, "same-origin");
  assert.equal(posts[0].redirect, "error");
  await assert.rejects(client.call("unexposed_action"), /has not exposed 'unexposed_action'/);
  assert.equal(posts.length, 4);
  client.dispose();
});

test("an expired token is refreshed only after an explicit pre-action rejection", async () => {
  let tokens = 0;
  let posts = 0;
  const client = clientWith(async (url, options) => {
    if (url.pathname.endsWith("/ui-info")) return registeredUiInfo(url);
    if (url.pathname === "/security/csrf-token") return json({ csrf_token: `token-${++tokens}` });
    if (options.method === "POST") {
      posts++;
      return posts === 1
        ? json({ detail: "expired" }, 403, { "X-CSRF-Failure": "token" })
        : json({ result: { status: "ok" } });
    }
    return json(makeContext(idFrom(url)));
  });
  await client.refresh();
  assert.deepEqual(await client.call("tactics_lineups"), { status: "ok" });
  assert.equal(posts, 2);
  assert.equal(tokens, 2);
  client.dispose();
});

test("a failed action is not resubmitted", async () => {
  let posts = 0;
  const client = clientWith(async (url, options) => {
    if (url.pathname.endsWith("/ui-info")) return registeredUiInfo(url);
    if (url.pathname === "/security/csrf-token") return json({ csrf_token: "test-token" });
    if (options.method === "POST") {
      posts++;
      return json({ detail: "action failed" }, 500);
    }
    return json(makeContext(idFrom(url)));
  });
  await client.refresh();
  await assert.rejects(client.call("tactics_lineups"), /action failed/);
  assert.equal(posts, 1);
  client.dispose();
});

test("closing the panel aborts active requests and prevents new ones", async () => {
  const client = clientWith((_url, options) => new Promise((_resolve, reject) => {
    options.signal.addEventListener("abort", () => reject(new DOMException("closed", "AbortError")));
  }));
  const refreshing = client.refresh();
  client.dispose();
  await assert.rejects(refreshing, { name: "AbortError" });
  await assert.rejects(client.refresh(), { name: "AbortError" });
});

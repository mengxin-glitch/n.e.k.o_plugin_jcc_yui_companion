import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { createHash } from "node:crypto";
import { createDesktopClient } from "../static/client.js";

const origin = "http://127.0.0.1:48916";
const json = (data, status = 200, headers = {}) => new Response(JSON.stringify(data), { status, headers });
const makeContext = (id, marker = "first") => ({
  state: { marker },
  actions: [{ id: id === "main" ? "companion_control" : "tactics_lineups" }],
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

function clientWith(fetcher) {
  return createDesktopClient({ origin, kit: { api: {} }, fetcher });
}

test("generated assets match the existing PR panel components", async () => {
  const generated = JSON.parse(await readFile(new URL("../static/build.json", import.meta.url), "utf8"));
  for (const [name, expected] of Object.entries(generated.sources)) {
    const source = await readFile(new URL(`../${name}`, import.meta.url), "utf8");
    assert.equal(createHash("sha256").update(source.replace(/\r\n/g, "\n")).digest("hex"), expected, `Rebuild ${name}`);
  }
  const html = await readFile(new URL("../static/index.html", import.meta.url), "utf8");
  assert.ok(!html.includes("iframe"));
  assert.ok(!html.includes("/ui/plugins/"));
  assert.ok(html.includes("./desktop.js"));
  const desktop = await readFile(new URL("../static/desktop.js", import.meta.url), "utf8");
  assert.match(desktop, /document\.body\.classList\.remove\("jcc-loading"\)/);
  assert.match(desktop, /root\.replaceChildren\(\)/);
});

test("refresh combines both surfaces and reuses an in-flight refresh", async () => {
  let calls = 0;
  const client = clientWith(async url => {
    calls++;
    return json(makeContext(idFrom(url)));
  });
  await Promise.all([client.refresh(), client.refresh()]);
  assert.equal(calls, 2);
  assert.equal(client.snapshot().connected, true);
  assert.equal(client.snapshot().companion.state.marker, "first");
  assert.equal(client.translate("hello", { role: "Yui" }), "你好，Yui");
  client.dispose();
});

test("a partial refresh failure preserves the last complete match snapshot", async () => {
  let failing = false;
  const client = clientWith(async url => {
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
  assert.match(client.snapshot().error, /连接失败 offline/);
  client.dispose();
});

test("a stopped plugin has a reconnectable error", async () => {
  const client = clientWith(async () => json({ state: {}, actions: [], i18n: { messages: {} } }));
  await assert.rejects(client.refresh(), /panel.startPlugin/);
  assert.equal(client.snapshot().connected, false);
  client.dispose();
});

test("actions use the correct surface and the host CSRF token", async () => {
  const posts = [];
  let tokens = 0;
  const client = clientWith(async (url, options) => {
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
  await client.call("tactics_lineups", { mode: "browse" });
  assert.equal(tokens, 1);
  assert.equal(JSON.parse(posts[0].body).surface_id, "main");
  assert.equal(JSON.parse(posts[1].body).surface_id, "tactics");
  assert.equal(posts[0].headers["X-CSRF-Token"], "test-token");
  assert.equal(posts[0].credentials, "same-origin");
  await assert.rejects(client.call("unexposed_action"), /desktop.actionUnavailable/);
  assert.equal(posts.length, 2);
  client.dispose();
});

test("an expired token is refreshed only after an explicit pre-action rejection", async () => {
  let tokens = 0;
  let posts = 0;
  const client = clientWith(async (url, options) => {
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

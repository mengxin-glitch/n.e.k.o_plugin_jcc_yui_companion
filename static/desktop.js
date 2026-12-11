import { createDesktopClient } from "./client.js";

const kit = window.NekoUiKit;
const root = document.getElementById("root");
const locale = new URL(window.location.href).searchParams.get("locale") ?? "zh-CN";
const client = createDesktopClient({ locale });
const display = {
  async getState() { return { mode: "normal", supportedModes: [] }; },
  onStateChange() { return () => {}; },
  async requestMode() { return { status: "unsupported", state: { mode: "normal", supportedModes: [] } }; },
  async exit() { return { status: "applied", state: { mode: "normal", supportedModes: [] } }; },
};
Object.assign(kit.api, { call: client.call, refresh: client.refresh, display });

// The existing UI Kit forwards external links to its embedding host. The
// dedicated page owns that role and only accepts its own same-origin events.
window.addEventListener("message", event => {
  if (event.source !== window || event.origin !== window.location.origin) return;
  if (event.data?.type === "neko-hosted-surface-open-external") {
    try {
      const url = new URL(event.data.payload?.url, window.location.origin);
      if (url.protocol === "https:" || (url.protocol === "http:" && url.origin === window.location.origin)) {
        window.open(url.href, "_blank", "noopener,noreferrer");
      }
    } catch {
      // A malformed link cannot be opened.
    }
  }
  if (event.data?.type === "neko-hosted-surface-request" && event.data?.method === "confirm") {
    const confirmed = window.confirm(event.data.payload?.message ?? client.translate("desktop.confirm"));
    window.postMessage({
      type: "neko-hosted-surface-response",
      requestId: event.data.requestId,
      ok: true,
      result: { confirmed },
    }, window.location.origin);
  }
});

async function start() {
  const retry = document.getElementById("jcc-retry");
  if (retry instanceof HTMLButtonElement) retry.disabled = true;
  try {
    await client.refresh();
    document.documentElement.lang = locale;
    document.title = client.translate("desktop.windowTitle");
    document.body.classList.remove("jcc-loading");
    root.replaceChildren();
    kit.render(kit.h(window.JccPanels.Desktop, { client }), root);
  } catch (problem) {
    root.replaceChildren();
    const box = document.createElement("div");
    box.className = "jcc-startup";
    const heading = document.createElement("h1");
    heading.textContent = "金铲铲 · Yui 陪伴";
    const message = document.createElement("p");
    message.textContent = `请保持原版猫娘计划和 Yui 金铲铲陪伴插件运行。${problem.message}`;
    const retry = document.createElement("button");
    retry.id = "jcc-retry";
    retry.type = "button";
    retry.textContent = "重新连接 / Retry";
    retry.addEventListener("click", start, { once: true });
    box.append(heading, message, retry);
    root.append(box);
  }
}

window.addEventListener("pagehide", event => {
  if (!event.persisted) client.dispose();
});
window.addEventListener("pageshow", event => {
  if (event.persisted) void client.refresh().catch(() => {});
});
void start();

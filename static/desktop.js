import { createDesktopClient, desktopLocale, startupText, supportedLocale } from "./client.js";

const kit = window.NekoUiKit;
const root = document.getElementById("root");
const page = new URL(window.location.href);
const overlay = page.hash === "#overlay" && window.top === window;

function windowTitle(label) {
  return `${label} [${page.port || "80"}]${overlay ? " · HUD" : ""}`;
}

function showLoading(locale) {
  document.documentElement.lang = supportedLocale(locale);
  const label = startupText(locale, "desktop.windowTitle");
  document.title = windowTitle(label);
  document.getElementById("jcc-startup-title").textContent = label;
  document.getElementById("jcc-startup-message").textContent = startupText(locale, "desktop.loading");
}

showLoading(page.searchParams.get("locale") || navigator.language);
const locale = await desktopLocale(page, navigator.language);
showLoading(locale);
const client = createDesktopClient({ page, locale, kit });
const display = {
  async getState() { return { mode: "normal", supportedModes: [] }; },
  onStateChange() { return () => {}; },
  async requestMode() { return { status: "unsupported", state: { mode: "normal", supportedModes: [] } }; },
  async exit() { return { status: "applied", state: { mode: "normal", supportedModes: [] } }; },
};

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
    if (!kit?.api || !window.JccPanels?.Desktop) throw new Error(client.translate("desktop.incompatible"));
    Object.assign(kit.api, { call: client.call, refresh: client.refresh, display });
    await client.refresh();
    document.title = windowTitle(client.translate("desktop.windowTitle"));
    document.body.classList.remove("jcc-loading");
    root.replaceChildren();
    kit.render(kit.h(window.JccPanels.Desktop, { client, overlay }), root);
  } catch (problem) {
    root.replaceChildren();
    const box = document.createElement("div");
    box.className = "jcc-startup";
    const heading = document.createElement("h1");
    heading.textContent = client.translate("desktop.windowTitle");
    document.title = windowTitle(heading.textContent);
    const message = document.createElement("p");
    message.textContent = client.snapshot().error || problem.message;
    const retry = document.createElement("button");
    retry.id = "jcc-retry";
    retry.type = "button";
    retry.textContent = client.translate("desktop.retry");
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

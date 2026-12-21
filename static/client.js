import { startupMessages } from "./startup-locales.js";

const companionActions = new Set([
  "companion_control", "companion_vision", "test_local_board", "set_launch_invitation", "set_companion_persona",
  "set_game_chat_mode", "answer_launch_invitation", "set_event_narration",
]);

export function supportedLocale(locale) {
  return /^zh(?:[-_]|$)/i.test(locale) ? "zh-CN" : "en";
}

export async function desktopLocale(page, browserLocale, fetcher = globalThis.fetch) {
  const requested = page.searchParams.get("locale");
  if (requested) return supportedLocale(requested);
  try {
    const response = await fetcher(new URL("../ui-api/locale", page), {
      cache: "no-store",
      credentials: "same-origin",
      redirect: "error",
      signal: AbortSignal.timeout(2000),
    });
    if (response.ok) {
      const { locale } = await response.json();
      if (typeof locale === "string" && locale) return supportedLocale(locale);
    }
  } catch {
    // The startup screen also needs a locale when the host is unavailable.
  }
  return supportedLocale(browserLocale);
}

export function startupText(locale, key) {
  return startupMessages[supportedLocale(locale)][key];
}

export function createDesktopClient({
  page = new URL(window.location.href),
  locale = "zh-CN",
  kit = window.NekoUiKit,
  fetcher = globalThis.fetch,
} = {}) {
  const pluginBase = new URL("../", page);
  const { origin } = pluginBase;
  const subscribers = new Set();
  const requests = new Set();
  let contexts = {};
  let error = "";
  let connected = false;
  let disposed = false;
  let endpointChecked = false;
  let refreshing = null;
  let actionRevision = 0;
  let csrfPromise = null;

  async function request(path, options = {}) {
    if (disposed) throw new DOMException("Panel closed", "AbortError");
    const controller = new AbortController();
    const abort = () => controller.abort();
    if (options.signal?.aborted) controller.abort();
    options.signal?.addEventListener("abort", abort, { once: true });
    const timer = setTimeout(abort, options.timeoutMs ?? 30000);
    requests.add(controller);
    try {
      const response = await fetcher(new URL(path, pluginBase), {
        method: options.method ?? "GET",
        credentials: "same-origin",
        cache: "no-store",
        redirect: "error",
        headers: options.headers,
        body: options.body,
        signal: controller.signal,
      });
      const data = await response.json().catch(() => null);
      if (!response.ok) {
        const detail = data?.detail ?? data?.error;
        const problem = new Error(typeof detail === "string" ? detail : detail?.message ?? `HTTP ${response.status}`);
        problem.tokenExpired = response.status === 403 && response.headers.get("X-CSRF-Failure") === "token";
        problem.missingEndpoint = response.status === 404 || response.status === 405;
        throw problem;
      }
      if (!data || typeof data !== "object" || Array.isArray(data)) {
        throw new Error(translate("desktop.invalidResponse"));
      }
      return data;
    } finally {
      clearTimeout(timer);
      requests.delete(controller);
      options.signal?.removeEventListener("abort", abort);
    }
  }

  function translate(key, params = {}) {
    const messages = contexts.tactics?.i18n?.messages ?? {};
    const locales = [locale, supportedLocale(locale), "en"];
    let value = startupText(locale, key) ?? params.defaultValue ?? key;
    for (const candidate of locales) {
      if (typeof messages[candidate]?.[key] === "string") {
        value = messages[candidate][key];
        break;
      }
    }
    return value.replace(/\{\{?\s*([\w.-]+)\s*\}?\}/g, (match, name) => String(params[name] ?? match));
  }

  function surfaceProps(id) {
    const context = contexts[id] ?? {};
    return {
      ...kit,
      ...context,
      host: { origin, dedicated: true },
      state: context.state ?? {},
      actions: context.actions ?? [],
      entries: context.entries ?? [],
      locale,
      t: translate,
      api: kit?.api,
    };
  }

  function snapshot() {
    return { companion: surfaceProps("main"), tactics: surfaceProps("tactics"), connected, error };
  }

  function publish() {
    if (!disposed) {
      const next = snapshot();
      for (const listener of subscribers) listener(next);
    }
  }

  async function refresh() {
    if (refreshing) return refreshing;
    refreshing = (async () => {
      try {
        if (!endpointChecked) {
          const info = await request("ui-info", { timeoutMs: 3000 });
          if (!info.has_ui || !info.explicitly_registered) {
            throw new Error(translate("panel.startPlugin"));
          }
        }
        // An action can finish while the polling request is still reading the old state.
        // All waiting callers share the replacement read, including the action button.
        let main, tactics;
        let revision;
        for (let attempt = 0; attempt < 3; attempt++) {
          revision = actionRevision;
          try {
            [main, tactics] = await Promise.all(["main", "tactics"].map(id =>
              request(`hosted-ui/context?id=${id}&locale=${encodeURIComponent(locale)}`),
            ));
          } catch (problem) {
            if (disposed || revision === actionRevision) throw problem;
          }
          if (disposed || revision === actionRevision) break;
        }
        if (disposed) return;
        // During a burst of changes keep the last consistent pair until the next poll.
        if (revision !== actionRevision) return snapshot();
        if (!Array.isArray(main.actions) || !main.actions.length || !Array.isArray(tactics.actions) || !tactics.actions.length) {
          throw new Error(translate("panel.startPlugin"));
        }
        contexts = { main, tactics };
        endpointChecked = true;
        connected = true;
        error = "";
        window.__NEKO_PAYLOAD = { ...tactics, host: { origin }, locale };
      } catch (problem) {
        if (disposed) throw problem;
        connected = false;
        endpointChecked = false;
        error = problem.missingEndpoint
          ? translate("desktop.incompatible")
          : translate("desktop.connectionError", { message: problem.message });
        throw problem;
      } finally {
        refreshing = null;
        publish();
      }
      return snapshot();
    })();
    return refreshing;
  }

  async function csrfToken() {
    if (!csrfPromise) {
      csrfPromise = request("/security/csrf-token")
        .then(data => data.csrf_token)
        .catch(problem => {
          csrfPromise = null;
          throw problem;
        });
    }
    return csrfPromise;
  }

  async function call(actionId, args = {}, options = {}) {
    const surfaceId = companionActions.has(actionId) ? "main" : "tactics";
    const actions = contexts[surfaceId]?.actions ?? [];
    if (!actions.some(action => (action.entry_id ?? action.id) === actionId)) {
      throw new Error(translate("desktop.actionUnavailable", { action: actionId }));
    }
    async function send() {
      const token = await csrfToken();
      const response = await request(`hosted-ui/action/${encodeURIComponent(actionId)}`, {
        ...options,
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
        body: JSON.stringify({ kind: "panel", surface_id: surfaceId, locale, args }),
      });
      actionRevision++;
      return response;
    }
    try {
      return (await send()).result;
    } catch (problem) {
      if (!problem.tokenExpired) throw problem;
      // The host rejected the expired token before executing the action.
      csrfPromise = null;
      return (await send()).result;
    }
  }

  return {
    refresh,
    call,
    snapshot,
    translate,
    subscribe(listener) {
      subscribers.add(listener);
      return () => subscribers.delete(listener);
    },
    dispose() {
      disposed = true;
      subscribers.clear();
      for (const controller of requests) controller.abort();
    },
  };
}

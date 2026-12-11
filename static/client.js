const companionActions = new Set([
  "companion_control", "set_launch_invitation", "set_companion_persona",
  "set_game_chat_mode", "answer_launch_invitation",
]);

export function createDesktopClient({
  origin = window.location.origin,
  locale = "zh-CN",
  kit = window.NekoUiKit,
  fetcher = globalThis.fetch,
} = {}) {
  const pluginPath = "/plugin/jcc_yui_companion";
  const subscribers = new Set();
  const requests = new Set();
  let contexts = {};
  let error = "";
  let connected = false;
  let disposed = false;
  let refreshing = null;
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
      const response = await fetcher(new URL(path, origin), {
        method: options.method ?? "GET",
        credentials: "same-origin",
        cache: "no-store",
        headers: options.headers,
        body: options.body,
        signal: controller.signal,
      });
      const data = await response.json();
      if (!response.ok) {
        const detail = data.detail ?? data.error;
        const problem = new Error(typeof detail === "string" ? detail : detail?.message ?? `HTTP ${response.status}`);
        problem.tokenExpired = response.status === 403 && response.headers.get("X-CSRF-Failure") === "token";
        throw problem;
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
    const locales = [locale, locale.split("-")[0], "en"];
    let value = params.defaultValue ?? key;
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
      api: kit.api,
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
        const [main, tactics] = await Promise.all(["main", "tactics"].map(id =>
          request(`${pluginPath}/hosted-ui/context?id=${id}&locale=${encodeURIComponent(locale)}`),
        ));
        if (disposed) return;
        contexts = { main, tactics };
        if (!main.actions?.length || !tactics.actions?.length) {
          throw new Error(translate("panel.startPlugin"));
        }
        connected = true;
        error = "";
        window.__NEKO_PAYLOAD = { ...tactics, host: { origin }, locale };
      } catch (problem) {
        if (disposed) throw problem;
        connected = false;
        error = translate("desktop.connectionError", { message: problem.message });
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
      return request(`${pluginPath}/hosted-ui/action/${encodeURIComponent(actionId)}`, {
        ...options,
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRF-Token": token },
        body: JSON.stringify({ kind: "panel", surface_id: surfaceId, locale, args }),
      });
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

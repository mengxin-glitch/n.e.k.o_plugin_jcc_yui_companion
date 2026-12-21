// Generated from the UI modules listed in static/build.json.
// Rebuild with scripts/build-desktop.mjs after changing these sources.
(() => {
const modules = {};
modules["./panel"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }
















var _pluginui = require('@neko/plugin-ui');


const chatModes = ["auto", "game", "daily"]

























































































function boardReadingStatus({ state, t }) {
  const local = _optionalChain([state, 'optionalAccess', _ => _.local_board])
  const age = _optionalChain([state, 'optionalAccess', _2 => _2.last_board_age])
  const image = typeof age === "number"
    ? t(_optionalChain([state, 'optionalAccess', _3 => _3.last_board_source]) === "shared" ? "panel.sharedBoard" : "panel.windowBoard", { seconds: age })
    : undefined
  const status = (tone, title, detail, note) => ({
    key: "board", label: t("panel.diagnostic.board"), tone, status: t(`panel.diagnostic.board.${title}`), detail, note,
  })
  // Local OCR and the last frame shared with the model have independent clocks.
  if (_optionalChain([local, 'optionalAccess', _4 => _4.status]) === "backend_missing" || _optionalChain([state, 'optionalAccess', _5 => _5.local_test]) === "backend_missing") {
    return status("warning", "backendMissing", t("panel.diagnostic.board.backendMissingHint"))
  }
  if (_optionalChain([local, 'optionalAccess', _6 => _6.status]) === "unavailable") {
    return status("warning", "failed", t("panel.diagnostic.board.localUnavailable"))
  }
  if (_optionalChain([local, 'optionalAccess', _7 => _7.status]) === "lobby") return status("info", "lobby", t("panel.lobby"))
  if (_optionalChain([local, 'optionalAccess', _8 => _8.status]) === "reference") return status("info", "reference", t("tactics.referencePage"))
  if (_optionalChain([local, 'optionalAccess', _9 => _9.status]) === "augments") return status("success", "augments", t("panel.diagnostic.board.augmentHint"))
  if (_optionalChain([local, 'optionalAccess', _10 => _10.status]) === "unclear") return status("info", "unclear", t("tactics.localUnclear"), image)
  if (_optionalChain([local, 'optionalAccess', _11 => _11.status]) === "read" && typeof local.age === "number") {
    const facts = [
      local.round && t("panel.diagnostic.board.round", { round: local.round }),
      typeof local.gold === "number" && t("panel.diagnostic.board.gold", { gold: local.gold }),
      typeof local.health === "number" && t("panel.diagnostic.board.health", { health: local.health }),
      _optionalChain([local, 'access', _12 => _12.shop, 'optionalAccess', _13 => _13.length]) && t("panel.diagnostic.board.shopCount", { count: local.shop.length }),
      (_optionalChain([local, 'access', _14 => _14.item_bar, 'optionalAccess', _15 => _15.length]) || _optionalChain([local, 'access', _16 => _16.equipment, 'optionalAccess', _17 => _17.length]) || _optionalChain([local, 'access', _18 => _18.worn_groups, 'optionalAccess', _19 => _19.length])) && t("panel.diagnostic.board.gear"),
    ].filter(Boolean)
    if (facts.length) {
      return status("success", "ready", t("panel.diagnostic.board.readSummary", {
        age: local.age, facts: facts.join(" · "),
      }), image)
    }
    return status("info", "unclear", t("panel.diagnostic.board.readEmpty", { age: local.age }), image)
  }
  if (_optionalChain([state, 'optionalAccess', _20 => _20.look_pending]) || _optionalChain([local, 'optionalAccess', _21 => _21.status]) === "reading") {
    return status("info", "reading", t("panel.diagnostic.board.readingHint"))
  }
  if (_optionalChain([state, 'optionalAccess', _22 => _22.look_failed])) {
    return status("warning", "failed", image
      ? t("panel.diagnostic.board.failedDetail", { evidence: image })
      : t("panel.diagnostic.board.failedHint"))
  }
  if (image && typeof age === "number" && age > 15) {
    return status("warning", "stale", t("panel.diagnostic.board.staleDetail", { evidence: image }))
  }
  if (_optionalChain([state, 'optionalAccess', _23 => _23.waiting_for_board]) || _optionalChain([state, 'optionalAccess', _24 => _24.mode]) === "watching") {
    return status("info", "waiting", image
      ? t("panel.diagnostic.board.waitingLocalHint", { evidence: image })
      : t("panel.diagnostic.board.waitingHint"))
  }
  return status("default", "noData", t("panel.diagnostic.board.noDataHint"))
}

 function Panel(props) {
  const { state, actions, t } = props
  const [error, setError] = _pluginui.useState.call(void 0, "")
  const [displayMode, setDisplayMode] = _pluginui.useState("normal")
  const control = actions.find((action) => action.id === "companion_control")
  const floating = actions.find((action) => action.id === "tactics_window")
  const localTest = actions.find((action) => action.id === "test_local_board")
  const vision = actions.find((action) => action.id === "companion_vision")
  const invitation = actions.find((action) => action.id === "set_launch_invitation")
  const answerInvitation = actions.find((action) => action.id === "answer_launch_invitation")
  const changePersona = actions.find((action) => action.id === "set_companion_persona")
  const changeChatMode = actions.find((action) => action.id === "set_game_chat_mode")
  const changeNarration = actions.find((action) => action.id === "set_event_narration")
  const narration = _optionalChain([state, 'optionalAccess', _25 => _25.event_narration])
  const narrationSettings = _optionalChain([narration, 'optionalAccess', _26 => _26.settings])
  const toolStatus = {
    running: t("panel.toolStatus.running"),
    ok: t("panel.toolStatus.ok"),
    still_working: t("panel.toolStatus.still_working"),
    cancelled: t("panel.toolStatus.cancelled"),
    error: t("panel.toolStatus.error"),
    unavailable: t("panel.toolStatus.unavailable"),
    expired: t("panel.toolStatus.expired"),
    vision_confirmation: t("panel.toolStatus.vision_confirmation"),
    shared_unavailable: t("panel.toolStatus.shared_unavailable"),
    match_confirmation: t("panel.toolStatus.match_confirmation"),
    round_confirmation: t("panel.toolStatus.match_confirmation"),
    view_required: t("panel.toolStatus.view_required"),
    lobby: t("panel.lobby"),
    waiting_for_window: t("panel.toolStatus.waiting_for_window"),
    clarify: t("panel.toolStatus.clarify"),
    conditional: t("panel.toolStatus.conditional"),
    conflicting_offer: t("panel.toolStatus.conflicting_offer"),
    inconsistent_counts: t("panel.toolStatus.inconsistent_counts"),
    needs_board: t("panel.toolStatus.needs_board"),
    needs_components: t("panel.toolStatus.needs_components"),
    needs_equipment: t("panel.toolStatus.needs_equipment"),
    needs_opponent: t("panel.toolStatus.needs_opponent"),
    no_offer: t("panel.toolStatus.no_offer"),
    no_review: t("panel.toolStatus.no_review"),
    not_found: t("panel.toolStatus.not_found"),
    observed: t("panel.toolStatus.observed"),
    partial: t("panel.toolStatus.partial"),
    query_required: t("panel.toolStatus.query_required"),
    round_required: t("panel.toolStatus.round_required"),
    save_failed: t("panel.toolStatus.save_failed"),
    unknown: t("panel.toolStatus.unknown"),
    unresolved: t("panel.toolStatus.unknown"),
  }
  const statusLabel = (status) => {
    if (status.startsWith("invalid_") || status === "unknown_action") return t("panel.toolStatus.invalid")
    return Object.prototype.hasOwnProperty.call(toolStatus, status) ? toolStatus[status] : t("panel.toolStatus.other")
  }
  const personas = _nullishCoalesce(_optionalChain([state, 'optionalAccess', _27 => _27.personas]), () => ( []))
  const currentPersona = personas.find((persona) => persona.id === _optionalChain([state, 'optionalAccess', _28 => _28.persona]))
  const equipment = _optionalChain([state, 'optionalAccess', _29 => _29.equipment_catalogue])
  const mode = control ? _optionalChain([state, 'optionalAccess', _30 => _30.mode]) : undefined
  const gameChat = changeChatMode ? _optionalChain([state, 'optionalAccess', _31 => _31.game_chat]) : undefined
  const active = mode === "quiet" || mode === "watching"
  const capture = _optionalChain([state, 'optionalAccess', _32 => _32.capture_stats])
  const matchNeedsConfirmation = _optionalChain([state, 'optionalAccess', _33 => _33.match_needs_confirmation]) === true
  const inviteToken = mode !== "watching" && !matchNeedsConfirmation && answerInvitation ? _optionalChain([state, 'optionalAccess', _34 => _34.launch_invitation]) : undefined
  const canStartWatching = !matchNeedsConfirmation && (mode === "idle" || mode === "quiet")
  const watchAction = inviteToken ? answerInvitation : canStartWatching && _optionalChain([state, 'optionalAccess', _35 => _35.vision_tokens, 'optionalAccess', _36 => _36.watch]) ? vision : undefined
  const facts = _nullishCoalesce(_optionalChain([state, 'optionalAccess', _37 => _37.match_facts]), () => ( {}))
  const statusTone = mode === "watching" ? "success" : mode === "quiet" ? "info" : "default"
  const gameWindowStatus = _optionalChain([state, 'optionalAccess', _38 => _38.board_window_available])
    ? "panel.boardDetected"
    : _optionalChain([state, 'optionalAccess', _39 => _39.game_detected])
      ? "panel.launcherDetected"
      : "panel.gameNotDetected"
  const gameWindowTone = _optionalChain([state, 'optionalAccess', _40 => _40.board_window_available]) ? "success" : _optionalChain([state, 'optionalAccess', _41 => _41.game_detected]) ? "info" : "default"
  const installation = _optionalChain([state, 'optionalAccess', _42 => _42.board_window_available]) ? undefined : _optionalChain([state, 'optionalAccess', _43 => _43.game_installation])
  const installationTone = _optionalChain([installation, 'optionalAccess', _44 => _44.status]) === "board_available"
    ? "success"
    : _optionalChain([installation, 'optionalAccess', _45 => _45.status]) === "launcher_only" || _optionalChain([installation, 'optionalAccess', _46 => _46.status]) === "configured_missing" ? "warning" : "default"
  const dedicatedUrl = !props.desktop && _optionalChain([state, 'optionalAccess', _47 => _47.dedicated_panel_available]) && _optionalChain([props, 'access', _48 => _48.host, 'optionalAccess', _49 => _49.origin])
    ? new URL(`/plugin/${encodeURIComponent(props.plugin.id)}/ui/`, props.host.origin)
    : undefined
  _optionalChain([dedicatedUrl, 'optionalAccess', _50 => _50.searchParams, 'access', _51 => _51.set, 'call', _52 => _52("locale", props.locale)])

  let statusMessage = mode ? t(`mode.${mode}.hint`) : t("panel.startPlugin")
  if (matchNeedsConfirmation) {
    statusMessage = _optionalChain([state, 'optionalAccess', _53 => _53.match_confirmation_round])
      ? t("panel.confirmEarlierRound", { round: state.match_confirmation_round })
      : t("panel.confirmMatch")
  } else if (inviteToken) {
    statusMessage = t("panel.invite")
  } else if (_optionalChain([state, 'optionalAccess', _54 => _54.waiting_for_board])) {
    statusMessage = t("panel.waitingForBoard")
  } else if (_optionalChain([state, 'optionalAccess', _55 => _55.look_status])) {
    statusMessage = t(`look.${state.look_status}`, {
      role: _nullishCoalesce(state.role, () => ( "Yui")), defaultValue: t("panel.waitingForBoard"),
    })
    if (state.look_failed) statusMessage = t("look.failed", { message: statusMessage })
  } else if (_optionalChain([state, 'optionalAccess', _56 => _56.look_pending]) || _optionalChain([state, 'optionalAccess', _57 => _57.look_feedback])) {
    statusMessage = _nullishCoalesce(state.look_feedback, () => ( t("panel.waitingForBoard")))
  } else if (_optionalChain([state, 'optionalAccess', _58 => _58.local_board, 'optionalAccess', _59 => _59.status]) === "lobby") {
    statusMessage = t("panel.lobby")
  } else if (_optionalChain([installation, 'optionalAccess', _60 => _60.status]) === "configured_missing") {
    statusMessage = t("panel.installationHint.configured_missing")
  } else if (mode === "idle" && _optionalChain([state, 'optionalAccess', _61 => _61.invite_on_launch]) && !state.board_window_available) {
    statusMessage = _optionalChain([installation, 'optionalAccess', _62 => _62.status]) === "launcher_only"
      ? t("panel.installationHint.launcher_only")
      : t(state.game_detected ? "panel.waitingForBoardWindow" : "panel.waitingForGameWindow")
  }

  const monitorStatus = mode !== undefined && (
    mode !== "idle" || _optionalChain([state, 'optionalAccess', _63 => _63.invite_on_launch]) === true || _optionalChain([state, 'optionalAccess', _64 => _64.look_pending]) === true || Boolean(_optionalChain([state, 'optionalAccess', _65 => _65.position_seconds]))
    || Boolean(_optionalChain([state, 'optionalAccess', _66 => _66.look_status])) || _optionalChain([equipment, 'optionalAccess', _67 => _67.status]) === "checking" || matchNeedsConfirmation
    || _optionalChain([gameChat, 'optionalAccess', _68 => _68.preference]) === "auto"
  )
  const installationStatus = _optionalChain([state, 'optionalAccess', _69 => _69.game_installation, 'optionalAccess', _70 => _70.status])
  const gameDiagnostic = _optionalChain([state, 'optionalAccess', _71 => _71.board_window_available])
    ? {
        key: "game", label: t("panel.diagnostic.game"), tone: "success",
        status: t("panel.diagnostic.game.boardReady"), detail: t("panel.diagnostic.game.boardReadyHint"),
      }
    : _optionalChain([state, 'optionalAccess', _72 => _72.game_detected])
      ? {
          key: "game", label: t("panel.diagnostic.game"), tone: "info",
          status: t("panel.diagnostic.game.launcher"), detail: t("panel.diagnostic.game.enterMatch"),
        }
      : installationStatus === "configured_missing"
        ? {
            key: "game", label: t("panel.diagnostic.game"), tone: "warning",
            status: t("panel.installation.configured_missing"), detail: t("panel.installationHint.configured_missing"),
          }
        : installationStatus === "launcher_only"
          ? {
              key: "game", label: t("panel.diagnostic.game"), tone: "warning",
              status: t("panel.installation.launcher_only"), detail: t("panel.installationHint.launcher_only"),
            }
          : installationStatus === "checking"
            ? {
                key: "game", label: t("panel.diagnostic.game"), tone: "info",
                status: t("panel.installation.checking"), detail: t("panel.diagnostic.game.checkingHint"),
              }
            : {
                key: "game", label: t("panel.diagnostic.game"),
                tone: installationStatus === "not_found" ? "warning" : "default",
                status: installationStatus === "not_found"
                  ? t("panel.installation.not_found")
                  : t("panel.diagnostic.game.notRunning"),
                detail: installationStatus === "not_found"
                  ? t("panel.diagnostic.game.installHint")
                  : t("panel.diagnostic.game.startHint"),
              }
  const boardDiagnostic = boardReadingStatus(props)
  const voiceConnection = _optionalChain([state, 'optionalAccess', _73 => _73.voice, 'optionalAccess', _74 => _74.connection])
  const voiceActivity = _optionalChain([state, 'optionalAccess', _75 => _75.voice, 'optionalAccess', _76 => _76.activity]) && state.voice.activity !== "idle"
    ? t(`panel.voiceActivity.${state.voice.activity}`, { defaultValue: t("panel.diagnostic.voice.noActivity") })
    : undefined
  const voiceDiagnostic = {
    key: "voice",
    label: t("panel.diagnostic.voice"),
    tone: voiceConnection === "connected" ? "success" : voiceConnection === "connecting" ? "info" : voiceConnection === "off" || voiceConnection === "other_role" ? "warning" : "default",
    status: voiceConnection
      ? t(`panel.voiceConnection.${voiceConnection}`, { defaultValue: t("panel.voiceConnection.unknown") })
      : t("panel.voiceConnection.unknown"),
    detail: voiceConnection === "off"
      ? t("panel.diagnostic.voice.offHint")
      : voiceConnection === "other_role"
        ? t("panel.diagnostic.voice.otherRoleHint")
        : voiceConnection === "connecting"
          ? t("panel.diagnostic.voice.connectingHint")
          : voiceConnection === "unknown" || !voiceConnection
            ? t("panel.diagnostic.voice.unknownHint")
            : _nullishCoalesce(voiceActivity, () => ( t("panel.diagnostic.voice.noActivity"))),
    note: _optionalChain([state, 'optionalAccess', _77 => _77.voice, 'optionalAccess', _78 => _78.receipts]) === false && !(state.mode === "watching" && voiceConnection === "connected")
      ? t("panel.diagnostic.voice.receiptsMissingShort")
      : undefined,
  }
  const tacticalTipsMuted = _nullishCoalesce(_optionalChain([narrationSettings, 'optionalAccess', _79 => _79.muted_events, 'access', _80 => _80.includes, 'call', _81 => _81("tactical_tip")]), () => ( false))
  const narrationDiagnostic = mode !== "watching"
    ? {
        key: "narration", label: t("panel.diagnostic.narration"), tone: "info",
        status: t("panel.diagnostic.narration.notWatching"),
        detail: t("panel.diagnostic.narration.notWatchingHint"),
      }
    : _optionalChain([narrationSettings, 'optionalAccess', _82 => _82.preview])
      ? {
          key: "narration", label: t("panel.diagnostic.narration"), tone: "info",
          status: t("panel.diagnostic.narration.preview"),
          detail: t("panel.diagnostic.narration.previewHint"),
        }
      : !narrationSettings
        ? {
            key: "narration", label: t("panel.diagnostic.narration"), tone: "default",
            status: t("panel.diagnostic.narration.unknown"),
            detail: t("panel.diagnostic.narration.unknownHint"),
          }
      : tacticalTipsMuted
        ? {
            key: "narration", label: t("panel.diagnostic.narration"), tone: "warning",
            status: t("panel.diagnostic.narration.muted"),
            detail: t("panel.diagnostic.narration.mutedHint"),
          }
        : voiceConnection === "connected" && _optionalChain([state, 'optionalAccess', _83 => _83.voice, 'optionalAccess', _84 => _84.receipts]) !== true
          ? {
              key: "narration", label: t("panel.diagnostic.narration"), tone: "warning",
              status: t("panel.diagnostic.narration.receiptsMissing"),
              detail: t("panel.diagnostic.narration.receiptsMissingHint"),
            }
          : voiceConnection !== "connected"
            ? {
                key: "narration", label: t("panel.diagnostic.narration"), tone: "info",
                status: t("panel.diagnostic.narration.voiceOff"),
                detail: t("panel.diagnostic.narration.voiceOffHint"),
              }
            : {
                key: "narration", label: t("panel.diagnostic.narration"), tone: "success",
                status: t("panel.diagnostic.narration.ready"),
                detail: t("panel.diagnostic.narration.readyHint"),
              }
  const dedicatedPanelDiagnostic = {
    key: "panel",
    label: t("panel.diagnostic.panel"),
    tone: _optionalChain([state, 'optionalAccess', _85 => _85.dedicated_panel_available]) ? "success" : _optionalChain([state, 'optionalAccess', _86 => _86.dedicated_panel_available]) === false ? "warning" : "default",
    status: _optionalChain([state, 'optionalAccess', _87 => _87.dedicated_panel_available])
      ? t("panel.diagnostic.panel.registered")
      : _optionalChain([state, 'optionalAccess', _88 => _88.dedicated_panel_available]) === false
        ? t("panel.diagnostic.panel.unavailable")
        : t("panel.diagnostic.panel.unknown"),
    detail: _optionalChain([state, 'optionalAccess', _89 => _89.dedicated_panel_available])
      ? t("panel.diagnostic.panel.registeredHint")
      : t("panel.diagnostic.panel.unavailableHint"),
  }
  const runtimeDiagnostics = [gameDiagnostic, boardDiagnostic, voiceDiagnostic, narrationDiagnostic, dedicatedPanelDiagnostic]
  const showError = (problem) => setError(problem.message || t("panel.actionFailed"))
  const clearError = () => setError("")
  const personaLabel = (persona) => t(`persona.${persona.id}.label`, { defaultValue: persona.label })
  const sourceLabel = (source) => t(`panel.source.${source}`, { defaultValue: source })
  const latestFact = Object.values(_nullishCoalesce(_optionalChain([state, 'optionalAccess', _90 => _90.match_fact_provenance]), () => ( {})))
    .sort((left, right) => left.age_seconds - right.age_seconds)[0]
  // Show check times in the plugin language rather than the browser default.
  const formatTime = (value) => {
    const date = value ? new Date(value) : undefined
    if (!date || Number.isNaN(date.getTime())) return ""
    try {
      return date.toLocaleString(props.locale)
    } catch (e) {
      return date.toLocaleString()
    }
  }

  _pluginui.useEffect.call(void 0, () => {
    let mounted = true
    let unsubscribe = () => {}
    props.api.display.getState()
      .then((display) => {
        if (mounted) setDisplayMode(display.mode)
      })
      .catch(() => {})
    unsubscribe = props.api.display.onStateChange((display) => {
      if (mounted) setDisplayMode(display.mode)
    })
    return () => {
      mounted = false
      unsubscribe()
    }
  }, [props.api])

  _pluginui.useEffect.call(void 0, () => {
    if (!monitorStatus || props.desktop) return
    let refreshing = false
    const timer = setInterval(async () => {
      if (refreshing) return
      refreshing = true
      try {
        await props.api.refresh()
      } catch (e2) {
        // The next tick can refresh again after a transient host failure.
      } finally {
        refreshing = false
      }
    }, _optionalChain([state, 'optionalAccess', _91 => _91.position_seconds]) ? 1000 : 2000)
    return () => clearInterval(timer)
  }, [props.api, monitorStatus, props.desktop, Boolean(_optionalChain([state, 'optionalAccess', _92 => _92.position_seconds]))])

  async function toggleFocusMode() {
    clearError()
    try {
      const result = displayMode === "normal"
        ? await props.api.display.requestMode("focus")
        : await props.api.display.exit()
      setDisplayMode(result.state.mode)
      if (result.status !== "applied") {
        setError(t(`panel.focusResult.${result.status}`, { defaultValue: t("panel.focusFailed") }))
      }
    } catch (problem) {
      showError(problem instanceof Error ? problem : new Error(String(problem)))
    }
  }

  return (
    h(_pluginui.Page, { title: props.desktop ? undefined : t("panel.title"), subtitle: props.desktop ? undefined : t("panel.subtitle"),}
      , h(_pluginui.Stack, { gap: 16,}
        , h(_pluginui.Card, null
          , h(_pluginui.Stack, { gap: 14,}
            , h(_pluginui.Inline, { gap: 10, wrap: true, align: "center", justify: "space-between",}
              , h(_pluginui.Inline, { gap: 10, wrap: true, align: "center",}
                , h(_pluginui.StatusBadge, { tone: statusTone,}, mode ? t(`mode.${mode}.label`) : t("panel.waiting"))
                , gameChat && (
                  h(_pluginui.StatusBadge, { tone: gameChat.active ? "info" : "default",}
                    , t(gameChat.active ? "gameChat.activeGame" : "gameChat.activeDaily")
                    , gameChat.active && _optionalChain([gameChat, 'access', _93 => _93.game, 'optionalAccess', _94 => _94.name]) && ` · ${gameChat.game.name}`
                  )
                )
                , h(_pluginui.StatusBadge, { tone: gameWindowTone,}
                  , t(gameWindowStatus)
                )
                , installation && installation.status !== "unsupported" && (
                  h(_pluginui.StatusBadge, { tone: installationTone,}
                    , t(`panel.installation.${installation.status}`)
                  )
                )
                , _optionalChain([state, 'optionalAccess', _95 => _95.position_seconds]) || _optionalChain([state, 'optionalAccess', _96 => _96.position_active])
                  ? h(_pluginui.StatusBadge, { tone: "info",}, t("panel.moving"))
                  : _optionalChain([state, 'optionalAccess', _97 => _97.mouse_passthrough]) && h(_pluginui.StatusBadge, { tone: "success",}
                      , t(state.mouse_always_pass ? "panel.mouseReady" : "panel.dragReady")
                    )
                , _optionalChain([state, 'optionalAccess', _98 => _98.role]) && h(_pluginui.Text, null, t("panel.role", { role: state.role }))
              )
              , h(_pluginui.Inline, { gap: 8, wrap: true,}
                , dedicatedUrl && floating && h(_pluginui.ActionButton, { action: floating, values: { action: "open" }, onResult: clearError, onError: showError,}
                  , t("desktop.overlay")
                )
                , dedicatedUrl && h(_pluginui.FileDownload, { href: dedicatedUrl.href, label: t("panel.openTacticsBrowser"), tone: "default",} )
                , !props.desktop && h(_pluginui.Button, { tone: displayMode !== "normal" ? "success" : "default", onClick: toggleFocusMode,}
                  , t(displayMode === "normal" ? "panel.openFocus" : "panel.exitFocus")
                )
                , !props.desktop && h(_pluginui.RefreshButton, { label: t("panel.refresh"), onRefresh: clearError, onError: showError,} )
              )
            )

            , h(_pluginui.Heading, null, t("panel.companionTitle"))
            , !props.desktop && control && !dedicatedUrl && h(_pluginui.Text, null, t("panel.dedicatedUnavailable"))
            , matchNeedsConfirmation ? (
              h(_pluginui.Alert, { tone: "warning", message: statusMessage,} )
            ) : (
              h(_pluginui.Text, null, statusMessage)
            )
            , h('section', { className: "jcc-runtime-diagnostics", 'aria-label': t("panel.diagnostic.title"),}
              , h(_pluginui.Heading, null, t("panel.diagnostic.title"))
              , h('div', { className: "jcc-diagnostics-grid",}
                , runtimeDiagnostics.map((diagnostic) => (
                  h('div', { className: "jcc-diagnostic", 'data-tone': diagnostic.tone, key: diagnostic.key,}
                    , h('span', null, diagnostic.label)
                    , h('strong', null, diagnostic.status)
                    , h('small', null, diagnostic.detail)
                    , diagnostic.note && h('small', { className: "jcc-diagnostic-note",}, diagnostic.note)
                  )
                ))
              )
            )
            , control && typeof _optionalChain([state, 'optionalAccess', _99 => _99.plain_capture_only]) === "boolean" && (
              h(_pluginui.Stack, { gap: 6,}
                , h(_pluginui.Inline, { gap: 8, wrap: true,}
                  , h(_pluginui.ActionButton, { action: control, values: { action: state.plain_capture_only || state.system_capture_only ? "capture_auto" : "capture_plain" },
                    onResult: clearError, onError: showError,}
                    , t(state.plain_capture_only || state.system_capture_only ? "panel.captureAuto" : "panel.capturePlain")
                  )
                  , mode === "watching" && state.system_capture_only === false && !state.plain_capture_only &&
                    !state.waiting_for_board && !matchNeedsConfirmation && (
                    h(_pluginui.ActionButton, { action: control, values: { action: "capture_system" }, onResult: clearError, onError: showError,}
                      , t("panel.captureSystem")
                    )
                  )
                  , _optionalChain([capture, 'optionalAccess', _100 => _100.active]) && h(_pluginui.StatusBadge, { tone: "info",}, t("panel.captureActive"))
                )
                , h(_pluginui.Text, null, t(state.system_capture_only ? "panel.captureSystemHint" : state.plain_capture_only ? "panel.capturePlainHint" : "panel.captureAutoHint"))
                , capture && (capture.ordinary > 0 || capture.dark > 0 || capture.opened > 0 || capture.failed) ? (
                  h(_pluginui.Text, null, t("panel.captureStats", {
                    ordinary: capture.ordinary, dark: capture.dark, opened: capture.opened,
                    reused: capture.reused, ms: capture.last_ms,
                  }))
                ) : null
                , !!_optionalChain([capture, 'optionalAccess', _101 => _101.failed]) && h(_pluginui.Text, null, t("panel.captureFailures", { count: capture.failed }))
              )
            )
            , _optionalChain([state, 'optionalAccess', _102 => _102.watch_expired]) && mode === "quiet" && (
              h(_pluginui.Alert, { tone: "info", message: t("panel.watchExpired"),} )
            )
            , _optionalChain([state, 'optionalAccess', _103 => _103.mouse_passthrough_issue]) && (
              h(_pluginui.Alert, { tone: "warning", message: t(`mouse.${state.mouse_passthrough_issue}`),} )
            )
            , (watchAction || active) && !_optionalChain([state, 'optionalAccess', _104 => _104.vision_acknowledged]) && (
              h(_pluginui.Alert, { tone: "info", message: t("panel.visionNotice"),} )
            )

            , h(_pluginui.Inline, { gap: 8, wrap: true,}
              , watchAction && (
                h(_pluginui.ActionButton, {
                  action: watchAction,
                  values: inviteToken ? { token: inviteToken, decision: "watch", show_panel: true } : { action: "watch", token: _optionalChain([state, 'optionalAccess', _105 => _105.vision_tokens, 'optionalAccess', _106 => _106.watch]) },
                  confirm: inviteToken ? undefined : t("panel.watchConfirm"),
                  tone: "primary",
                  onResult: clearError,
                  onError: showError,}

                  , t(inviteToken ? "panel.acceptAndWatch" : "mode.watching.label")
                )
              )
              , answerInvitation && inviteToken && (
                h(Fragment, null
                  , h(_pluginui.ActionButton, {
                    action: answerInvitation,
                    values: { token: inviteToken, decision: "accept", show_panel: true },
                    onResult: clearError,
                    onError: showError,}

                    , t("panel.acceptQuietly")
                  )
                  , h(_pluginui.ActionButton, {
                    action: answerInvitation,
                    values: { token: inviteToken, decision: "skip" },
                    onResult: clearError,
                    onError: showError,}

                    , t("panel.skipInvite")
                  )
                )
              )
              , control && mode === "idle" && !inviteToken && !matchNeedsConfirmation && (
                h(_pluginui.ActionButton, { action: control, values: { action: "start" }, onResult: clearError, onError: showError,}
                  , t("mode.quiet.label")
                )
              )
              , control && active && !inviteToken && !matchNeedsConfirmation && (
                h(Fragment, null
                  , vision && _optionalChain([state, 'optionalAccess', _107 => _107.vision_tokens, 'optionalAccess', _108 => _108.look]) && (
                    h(_pluginui.ActionButton, {
                      action: vision,
                      values: { action: "look", token: state.vision_tokens.look },
                      confirm: mode === "watching" ? undefined : t("desktop.lookConfirm"),
                      tone: "primary",
                      onResult: clearError,
                      onError: showError,}

                      , t("panel.look")
                    )
                  )
                  , mode === "watching" && (
                    h(_pluginui.ActionButton, { action: control, values: { action: "quiet" }, onResult: clearError, onError: showError,}
                      , t("panel.pauseWatching")
                    )
                  )
                  , h(_pluginui.ActionButton, {
                    action: control,
                    values: { action: "new_match" },
                    confirm: t("panel.newMatchConfirm"),
                    onResult: clearError,
                    onError: showError,}

                    , t("panel.newMatch")
                  )
                  , h(_pluginui.ActionButton, {
                    action: control,
                    values: { action: "stop" },
                    confirm: t("panel.stopConfirm"),
                    onResult: clearError,
                    onError: showError,}

                    , t("panel.stop")
                  )
                )
              )
              , control && _optionalChain([state, 'optionalAccess', _109 => _109.mouse_assist]) && (state.mouse_always_pass || state.position_seconds) && !state.mouse_passthrough_issue && (
                h(_pluginui.ActionButton, {
                  action: control,
                  values: { action: state.position_seconds ? "finish_position" : "adjust_position" },
                  tone: state.position_seconds ? "primary" : "default",
                  onResult: clearError,
                  onError: showError,}

                  , h('span', { className: "jcc-move-label",}
                    , props.desktop && h('span', { 'aria-hidden': "true", className: state.position_seconds ? "jcc-icon jcc-icon-done" : "jcc-icon jcc-icon-move",} )
                    , state.position_seconds
                      ? t("panel.finishPosition", { seconds: state.position_seconds })
                      : t("panel.adjustPosition")
                  )
                )
              )
              , control && state && !state.position_seconds && !state.mouse_passthrough_issue && (
                h(_pluginui.ActionButton, {
                  action: control,
                  values: { action: state.mouse_assist && !state.mouse_always_pass ? "pass_mouse" : "auto_mouse" },
                  onResult: clearError,
                  onError: showError,}

                  , t(state.mouse_assist && !state.mouse_always_pass ? "panel.passMouse" : "panel.autoMouse")
                )
              )
              , control && _optionalChain([state, 'optionalAccess', _110 => _110.mouse_assist]) && !state.position_seconds && (
                h(_pluginui.ActionButton, {
                  action: control,
                  values: { action: "restore_mouse" },
                  onResult: clearError,
                  onError: showError,}

                  , t("panel.restoreMouse")
                )
              )
              , control && matchNeedsConfirmation && (
                h(Fragment, null
                  , h(_pluginui.ActionButton, { action: control, values: { action: "resume_match" }, tone: "primary", onResult: clearError, onError: showError,}
                    , t("panel.resumeMatch")
                  )
                  , h(_pluginui.ActionButton, {
                    action: control,
                    values: { action: "new_match" },
                    confirm: t("panel.newMatchConfirm"),
                    onResult: clearError,
                    onError: showError,}

                    , t("panel.newMatch")
                  )
                )
              )
            )
          )
        )

        , changeChatMode && gameChat && (
          h(_pluginui.Card, null
            , h(_pluginui.Inline, { gap: 12, wrap: true, align: "center", justify: "space-between",}
              , h(_pluginui.Stack, { gap: 4,}
                , h(_pluginui.Heading, null, t("gameChat.title"))
                , h(_pluginui.Text, null, t(
                  gameChat.preference === "auto" && !gameChat.detection_available
                    ? "gameChat.detectionUnavailable"
                    : "gameChat.hint",
                ))
              )
              , h(_pluginui.Inline, { gap: 8, wrap: true,}
                , chatModes.map((option) => (
                  h(_pluginui.ActionButton, {
                    key: option,
                    action: changeChatMode,
                    values: { game_mode: option },
                    tone: gameChat.preference === option ? "success" : "default",
                    onResult: clearError,
                    onError: showError,}

                    , t(`gameChat.${option}`)
                  )
                ))
              )
            )
          )
        )

        , _optionalChain([state, 'optionalAccess', _111 => _111.voice]) && !state.voice.receipts && state.mode === "watching" && state.voice.connection === "connected" && (
          h('div', { className: "jcc-voice-status", role: "status",}
            , h(_pluginui.Text, null, t("panel.voiceWatchHelp"))
          )
        )
        , localTest && (
          h(_pluginui.Inline, { gap: 8, wrap: true, align: "center",}
            , h(_pluginui.ActionButton, { action: localTest, values: {}, tone: "default", onResult: clearError, onError: showError,}
              , t("panel.localTest")
            )
            , _optionalChain([state, 'optionalAccess', _112 => _112.local_test]) === "ready" && h(_pluginui.StatusBadge, { tone: "success",}, t("panel.localReady"))
            , _optionalChain([state, 'optionalAccess', _113 => _113.figure_model]) === "ready" && h(_pluginui.StatusBadge, { tone: "success",}, t("panel.figureReady"))
            , _optionalChain([state, 'optionalAccess', _114 => _114.figure_model]) === "unavailable" && h(_pluginui.StatusBadge, { tone: "warning",}, t("panel.figureFailed"))
            , _optionalChain([state, 'optionalAccess', _115 => _115.local_test]) === "failed" && h(_pluginui.StatusBadge, { tone: "warning",}, t("panel.localFailed"))
            , _optionalChain([state, 'optionalAccess', _116 => _116.local_test]) === "backend_missing" && h(_pluginui.StatusBadge, { tone: "warning",}, t("panel.localBackendMissing"))
            , _optionalChain([state, 'optionalAccess', _117 => _117.local_test]) === "checking" && h(_pluginui.Text, null, t("panel.localChecking"))
          )
        )
        , _optionalChain([state, 'optionalAccess', _118 => _118.live]) && (
          h('details', { className: "jcc-call-history",}
            , h('summary', null
              , t("panel.toolActivity"), " · "  , state.live.in_progress
                ? t("panel.toolRunning", { count: state.live.in_progress })
                : state.live.last_tool_call_seconds_ago == null
                  ? t("panel.toolIdle")
                  : t("panel.toolLast", { age: state.live.last_tool_call_seconds_ago })
            )
            , h(_pluginui.Stack, { gap: 6,}
              , state.live.recent.slice().reverse().map((turn, index) => (
                h(_pluginui.Inline, { key: `${turn.tool}-${index}`, gap: 8, align: "center", wrap: true,}
                  , h('strong', null, t(`panel.tool.${turn.tool}`, { defaultValue: turn.tool }))
                  , h(_pluginui.Text, null, statusLabel(turn.status))
                  , turn.seconds != null && h(_pluginui.Text, null, t("panel.toolDuration", { seconds: turn.seconds }))
                )
              ))
              , Boolean(state.live.background_queries) && (
                h(_pluginui.Text, null, t("panel.toolBackground", { count: state.live.background_queries }))
              )
              , h(_pluginui.Text, null, t("panel.toolBoundary"))
            )
          )
        )
        , Object.keys(facts).length > 0 && h(_pluginui.Columns, { cols: 4, minWidth: 120,}
          , (["round", "health", "gold", "level"] ).map((key) => (
            h(_pluginui.StatCard, {
              key: key,
              label: t(`panel.metric.${key}`),
              value: _nullishCoalesce(facts[key], () => ( "—")),}
            )
          ))
        )
        , latestFact && (
          h(_pluginui.Text, null
            , t("panel.factSource", {
              source: sourceLabel(latestFact.source),
              age: latestFact.age_seconds,
            })
          )
        )

        , _optionalChain([state, 'optionalAccess', _119 => _119.recent_events]) && state.recent_events.length > 0 && (
          h(_pluginui.Card, null
            , h(_pluginui.Stack, { gap: 8,}
              , h(_pluginui.Inline, { gap: 8, align: "center", justify: "space-between", wrap: true,}
                , h(_pluginui.Heading, null, t("panel.recentEvents"))
                , typeof state.match_revision === "number" && (
                  h(_pluginui.Text, null, t("panel.matchRevision", { revision: state.match_revision }))
                )
              )
              , state.recent_events.map((event, index) => (
                h(_pluginui.Inline, { key: `${event.type}-${index}`, gap: 8, align: "center", wrap: true,}
                  , h(_pluginui.StatusBadge, { tone: event.priority === "critical" ? "warning" : "info",}
                    , t(`panel.eventPriority.${event.priority}`)
                  )
                  , h(_pluginui.Text, null, event.summary)
                  , h(_pluginui.Text, null, t("panel.eventSource", { source: sourceLabel(event.source) }))
                )
              ))
            )
          )
        )
        , narration && (
          h(_pluginui.Card, null
            , h(_pluginui.Stack, { gap: 10,}
              , h(_pluginui.Inline, { gap: 8, align: "center", justify: "space-between", wrap: true,}
                , h(_pluginui.Heading, null, t("panel.eventNarration"))
                , h(_pluginui.StatusBadge, { tone: narration.pending_count ? "info" : "default",}
                  , t(
                    `panel.eventNarration.${_nullishCoalesce(_optionalChain([narration, 'access', _120 => _120.last_decision, 'optionalAccess', _121 => _121.action]), () => ( "idle"))}`,
                    { defaultValue: t("panel.eventNarration.idle") },
                  )
                )
              )
              , [narration.pending_count, narration.deferred_count, narration.dropped_duplicates].every(Number.isFinite) && (
                h(_pluginui.Text, null
                  , t("panel.eventNarrationSummary", {
                    pending: narration.pending_count,
                    deferred: narration.deferred_count,
                    duplicates: narration.dropped_duplicates,
                  })
                )
              )
              , narration.last_outcome && (
                h(_pluginui.Stack, { gap: 4,}
                  , h(_pluginui.Text, null, t(`panel.narrationOutcome.${narration.last_outcome.status}`))
                  , h(_pluginui.Text, null, narration.last_outcome.summaries.join(" · "))
                )
              )
              , changeNarration && narrationSettings && (
                h(_pluginui.Stack, { gap: 8,}
                  , h(_pluginui.Inline, { gap: 8, align: "center", wrap: true,}
                    , h(_pluginui.ActionButton, {
                      action: changeNarration,
                      values: { setting: "preview", enabled: !narrationSettings.preview },
                      tone: narrationSettings.preview ? "info" : "default",
                      onResult: clearError,
                      onError: showError,}

                      , t(narrationSettings.preview ? "panel.narrationPreviewOn" : "panel.narrationPreviewOff")
                    )
                    , h(_pluginui.Text, null, t("panel.narrationPreviewHint"))
                  )
                  , h(_pluginui.Inline, { gap: 8, wrap: true,}
                    , _optionalChain([narration, 'access', _122 => _122.event_types, 'optionalAccess', _123 => _123.map, 'call', _124 => _124((event) => {
                      const enabled = !narrationSettings.muted_events.includes(event)
                      return (
                        h(_pluginui.ActionButton, {
                          key: event,
                          action: changeNarration,
                          values: { setting: event, enabled: !enabled },
                          tone: enabled ? "success" : "default",
                          onResult: clearError,
                          onError: showError,}

                          , t(enabled ? "panel.narrationEventOn" : "panel.narrationEventOff", {
                            event: t(`panel.narrationEvent.${event}`, { defaultValue: event }),
                          })
                        )
                      )
                    })])
                  )
                )
              )
            )
          )
        )

        , invitation && typeof _optionalChain([state, 'optionalAccess', _125 => _125.invite_on_launch]) === "boolean" && (
          h(_pluginui.Card, null
            , h(_pluginui.Inline, { gap: 12, wrap: true, align: "center", justify: "space-between",}
              , h(_pluginui.Stack, { gap: 4,}
                , h(_pluginui.Heading, null, t("panel.inviteTitle"))
                , h(_pluginui.Text, null, t("panel.inviteDescription"))
              )
              , h(_pluginui.ActionButton, {
                action: invitation,
                values: { enabled: !state.invite_on_launch },
                tone: state.invite_on_launch ? "success" : "default",
                onResult: clearError,
                onError: showError,}

                , t(state.invite_on_launch ? "panel.disableInvite" : "panel.enableInvite")
              )
            )
          )
        )

        , changePersona && currentPersona && (
          h(_pluginui.Card, null
            , h(_pluginui.Stack, { gap: 10,}
              , h(_pluginui.Heading, null, t("panel.personas"))
              , h(_pluginui.Inline, { gap: 8, wrap: true,}
                , personas.map((persona) => (
                  h(_pluginui.ActionButton, {
                    key: persona.id,
                    action: changePersona,
                    values: { persona: persona.id },
                    tone: persona.id === currentPersona.id ? "success" : "default",
                    onResult: clearError,
                    onError: showError,}

                    , personaLabel(persona)
                  )
                ))
              )
              , h(_pluginui.Text, null, t(`persona.${currentPersona.id}.approach`, { defaultValue: currentPersona.approach }))
              , h(_pluginui.Text, null, t("panel.personaExample", {
                label: personaLabel(currentPersona),
                preview: t(`persona.${currentPersona.id}.preview`, { defaultValue: currentPersona.preview }),
              }))
            )
          )
        )

        , h(_pluginui.Card, null
          , h(_pluginui.Stack, { gap: 8,}
            , h(_pluginui.Heading, null, t("panel.dataTitle"))
            , _optionalChain([state, 'optionalAccess', _126 => _126.catalogue])
              ? h(_pluginui.Text, null, t(state.catalogue.stale ? "panel.catalogueStale" : "panel.catalogueVersion", {
                  season: state.catalogue.season,
                  version: state.catalogue.version,
                  time: formatTime(state.catalogue.checked_at),
                }))
              : h(_pluginui.Text, null, t("panel.catalogueUnchecked"))
            , equipment && h(_pluginui.Text, null, t(`panel.equipmentCatalogue.${equipment.status}`, {
              version: _nullishCoalesce(equipment.version, () => ( "")),
              time: formatTime(equipment.checked_at),
            }))
            , control && _optionalChain([state, 'optionalAccess', _127 => _127.catalogue, 'optionalAccess', _128 => _128.issues, 'optionalAccess', _129 => _129.filter, 'call', _130 => _130(({ resource }) => resource !== "equipurl"), 'access', _131 => _131.map, 'call', _132 => _132((issue) => (
              h(_pluginui.Text, { key: issue.resource,}, t(
                issue.status === "stale" && issue.checked_at ? "panel.catalogueTableStale" : "panel.catalogueTableUnavailable",
                {
                  table: t(`catalogue.${issue.resource}`, { defaultValue: issue.resource }),
                  time: formatTime(issue.checked_at),
                },
              ))
            ))])
          )
        )

        , error && h(_pluginui.Alert, { tone: "danger", message: error,} )
      )
    )
  )
} exports.default = Panel;

return module.exports;
})();
modules["./tactics-types"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true});

 const metrics = ["round", "health", "gold", "level"] ; exports.metrics = metrics
 const outcomes = ["battle_win", "battle_loss", "match_win", "match_loss"] ; exports.outcomes = outcomes
 const searchCategories = ["auto", "hero", "trait", "equipment", "augment"]



; exports.searchCategories = searchCategories
 const sections = ["match", "lineup", "equipment", "matchup", "videos", "library"]
; exports.sections = sections
 const sectionAction = {
  match: "tactics_lineups", lineup: "tactics_lineups", equipment: "tactics_equipment",
  matchup: "tactics_analyze", videos: "tactics_videos", library: "tactics_search",
}; exports.sectionAction = sectionAction





















































































































































































































































































































































































































 const advisorTopics = ["craft", "loadout", "strength", "augments", "emblems", "stars"]





; exports.advisorTopics = advisorTopics

return module.exports;
})();
modules["./tactics-kit"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }var _pluginui = require('@neko/plugin-ui');


 function scanHint(state, t) {
  const info = state.scan
  if (!_optionalChain([info, 'optionalAccess', _ => _.reason])) return ""
  const why = info.reason
  const message = why === "window" ? t("tactics.scanForeground")
    : why === "perspective" ? t("tactics.scanPerspective")
    : why === "request" ? t("panel.diagnostic.board.reading")
    : why === "unclear" ? t("tactics.localUnclear")
    : why === "unreadable_choices" ? t("tactics.hexMissing")
    : why === "ocr_error" ? t("tactics.localUnavailable")
    : t(`look.${why}`, { defaultValue: t("tactics.localWaiting") })
  return info.last_success == null ? message : message + " · " + t("tactics.scanLast", { age: info.last_success })
} exports.scanHint = scanHint;

 function useReadingVisible(deadline) {
  const [expired, setExpired] = _pluginui.useState.call(void 0, 0)
  _pluginui.useEffect.call(void 0, () => {
    if (deadline <= Date.now()) return
    const timer = setTimeout(() => setExpired(deadline), Math.max(0, deadline - Date.now()))
    return () => clearTimeout(timer)
  }, [deadline])
  return deadline > Date.now() && expired !== deadline
} exports.useReadingVisible = useReadingVisible;

 function Explain({ details, topic }) {
  const { action, state, t, onResult, onError } = details
  const token = _optionalChain([state, 'optionalAccess', _2 => _2.explain_tokens, 'optionalAccess', _3 => _3[topic]])
  if (!action || !token) return null
  const receipt = _optionalChain([state, 'optionalAccess', _4 => _4.explanation, 'optionalAccess', _5 => _5.token]) === token ? state.explanation : null
  const role = _nullishCoalesce(_optionalChain([state, 'optionalAccess', _6 => _6.role]), () => ( "Yui"))
  return (
    h(_pluginui.Inline, { gap: 8, wrap: true, align: "center",}
      , h(_pluginui.ActionButton, { action: action, values: { key: topic, token }, onResult: onResult, onError: onError,}
        , t("tactics.explain", { role })
      )
      , receipt && (
        h('span', { role: "status", className: "jcc-explain-receipt",}
          , t(receipt.status === "failed" ? "tactics.responseNotSubmitted"
            : receipt.status === "sending" ? "tactics.responsePending" : "tactics.responseSubmitted", { role })
        )
      )
    )
  )
} exports.Explain = Explain;

 const fieldStyle = {
  display: "block", width: "100%", padding: "6px 8px", borderRadius: "6px",
  border: "1px solid currentColor", background: "transparent", color: "inherit",
}; exports.fieldStyle = fieldStyle

 const theme = {
  accent: "#28746c",
  accentSoft: "rgba(54,165,145,0.14)",
  gold: "#ad741c",
  line: "rgba(127,127,127,0.22)",
  muted: "rgba(127,127,127,0.12)",
  good: "#22c55e",
  warn: "#f59e0b",
  bad: "#ef4444",
}; exports.theme = theme
const sectionIcons = {
  match: "🎯", lineup: "🧩", equipment: "🗡️", matchup: "⚔️", videos: "📺", library: "📚",
}
 const needIcons = { unit: "♟️", item: "🛡️", trait: "🔗", level: "⬆️", gold: "🪙" }; exports.needIcons = needIcons

function scoreColor(value) {
  return value >= 75 ? exports.theme.good : value >= 50 ? exports.theme.warn : exports.theme.bad
}

 function Pane({ icon, title, extra, children }) {
  return (
    h('div', { className: "jcc-pane", style: {
      border: `1px solid ${exports.theme.line}`, borderRadius: "14px", padding: "14px",
      background: "rgba(127,127,127,0.04)", boxShadow: "0 1px 2px rgba(0,0,0,0.06)",
    },}
      , h('div', { style: { display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", flexWrap: "wrap", marginBottom: "10px" },}
        , h('div', { style: { display: "flex", alignItems: "center", gap: "8px", fontWeight: 700, fontSize: "15px" },}
          , h('span', { className: "jcc-pane-symbol", 'aria-hidden': "true", style: {
            width: "28px", height: "28px", borderRadius: "8px", display: "inline-flex", alignItems: "center", justifyContent: "center",
            background: exports.theme.accentSoft, fontSize: "15px",
          },}, icon)
          , title
        )
        , extra
      )
      , h('div', { style: { display: "flex", flexDirection: "column", gap: "8px" },}, children)
    )
  )
} exports.Pane = Pane;

 function TileGrid({ children }) {
  return h('div', { style: { display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(230px, 1fr))", gap: "10px" },}, children)
} exports.TileGrid = TileGrid;

 function Tile({ children, highlight }) {
  return (
    h('div', { style: {
      borderRadius: "12px", padding: "10px", display: "flex", flexDirection: "column", gap: "6px",
      border: highlight ? "1px solid rgba(236,72,153,0.55)" : `1px solid ${exports.theme.line}`,
      background: highlight ? exports.theme.accentSoft : "transparent",
    },}, children)
  )
} exports.Tile = Tile;

 function Chip({ children, tone }) {
  const backgrounds = {
    accent: exports.theme.accent, gold: exports.theme.gold, good: exports.theme.good, bad: exports.theme.bad, plain: exports.theme.muted,
  }
  const solid = tone && tone !== "plain"
  return (
    h('span', { style: {
      display: "inline-flex", alignItems: "center", gap: "4px", padding: "2px 9px", borderRadius: "999px", fontSize: "12px",
      fontWeight: 600, background: backgrounds[_nullishCoalesce(tone, () => ( "plain"))], color: solid ? "#fff" : "inherit", whiteSpace: "nowrap",
    },}, children)
  )
} exports.Chip = Chip;

 function ScoreBar({ label, value }) {
  if (value == null) return null
  return (
    h('div', { style: { display: "flex", alignItems: "center", gap: "8px" },}
      , h('span', { style: { minWidth: "56px", fontSize: "12px", opacity: 0.8 },}, label)
      , h('div', { style: { flex: 1, height: "7px", borderRadius: "999px", background: exports.theme.muted, overflow: "hidden" },}
        , h('div', { style: { width: `${value}%`, height: "100%", borderRadius: "999px", background: scoreColor(value), transition: "width .3s" },} )
      )
      , h('span', { style: { minWidth: "26px", fontSize: "12px", fontWeight: 700, textAlign: "right", color: scoreColor(value) },}, value)
    )
  )
} exports.ScoreBar = ScoreBar;

 function TabBar({ options, current, t, onSelect }




) {
  return (
    h('div', { style: { display: "flex", gap: "6px", flexWrap: "wrap", padding: "4px", borderRadius: "14px", background: exports.theme.muted },}
      , options.map((option) => {
        const active = option === current
        return (
          h('button', {
            key: option,
            type: "button",
            onClick: () => onSelect(option),
            style: {
              border: "none", cursor: "pointer", borderRadius: "10px", padding: "7px 13px", fontSize: "13px", fontWeight: 600,
              background: active ? exports.theme.accent : "transparent", color: active ? "#fff" : "inherit",
              boxShadow: active ? "0 2px 8px rgba(236,72,153,0.35)" : "none",
            },}

            , sectionIcons[option], " " , t(`tactics.section.${option}`)
          )
        )
      })
    )
  )
} exports.TabBar = TabBar;

return module.exports;
})();
modules["./tactics-library"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }var _pluginui = require('@neko/plugin-ui');
var _tacticstypes = require('./tactics-types');

var _tacticskit = require('./tactics-kit');

function assignmentLabel(choice, t) {
  return t("tactics.equipmentAssignment", {
    item: choice.item,
    champion: [choice.champion, choice.form].filter(Boolean).join(" · "),
  })
}

 function EquipmentCard({ action, result: current, origin, t, onResult, onError, explain }







) {
  const live = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(_optionalChain([current, 'optionalAccess', _ => _.until_ms]), () => ( 0)))
  const result = _optionalChain([current, 'optionalAccess', _2 => _2.until_ms]) && !live ? undefined : current
  const [champion, setChampion] = _pluginui.useState.call(void 0, _nullishCoalesce(_optionalChain([result, 'optionalAccess', _3 => _3.request, 'optionalAccess', _4 => _4.champion]), () => ( "")))
  const [form, setForm] = _pluginui.useState.call(void 0, _nullishCoalesce(_optionalChain([result, 'optionalAccess', _5 => _5.request, 'optionalAccess', _6 => _6.form]), () => ( "")))
  const [items, setItems] = _pluginui.useState.call(void 0, _nullishCoalesce(_optionalChain([result, 'optionalAccess', _7 => _7.request, 'optionalAccess', _8 => _8.options, 'optionalAccess', _9 => _9.join, 'call', _10 => _10(", ")]), () => ( "")))
  const options = items.split(/[、,，]/).map((name) => name.trim()).filter(Boolean).slice(0, 3)
  const plan = _nullishCoalesce(_optionalChain([result, 'optionalAccess', _11 => _11.actions]), () => ( []))
  const comparisons = _nullishCoalesce(_optionalChain([result, 'optionalAccess', _12 => _12.comparisons]), () => ( []))
  const choices = comparisons.length ? comparisons : plan
  const first = plan[0]
  const target = _nullishCoalesce(first, () => ( comparisons[0]))
  const board = _optionalChain([explain, 'access', _13 => _13.state, 'optionalAccess', _14 => _14.roster, 'optionalAccess', _15 => _15.board])
  const boardLive = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(_optionalChain([board, 'optionalAccess', _16 => _16.until_ms]), () => ( 0)))
  const gearLive = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(_nullishCoalesce(_optionalChain([board, 'optionalAccess', _17 => _17.gear_until_ms]), () => ( _optionalChain([board, 'optionalAccess', _18 => _18.until_ms]))), () => ( 0)))
  const matches = boardLive ? _nullishCoalesce(_optionalChain([board, 'optionalAccess', _19 => _19.members, 'access', _20 => _20.filter, 'call', _21 => _21(unit => unit.name === _optionalChain([target, 'optionalAccess', _22 => _22.champion]) &&
    (!_optionalChain([target, 'optionalAccess', _23 => _23.form]) || unit.form === target.form))]), () => ( [])) : []
  const unit = matches.length === 1 ? matches[0] : undefined
  const confirmed = _optionalChain([unit, 'optionalAccess', _24 => _24.confirmed_fields, 'optionalAccess', _25 => _25.includes, 'call', _26 => _26("equipment")])
  const worn = unit && (gearLive || confirmed) ? unit.items : []
  const icon = (name, size = 28, wornUrl) => {
    const url = wornUrl || _optionalChain([result, 'optionalAccess', _27 => _27.icons, 'optionalAccess', _28 => _28[name]])
    return h('span', { className: "jcc-gear-piece",}
      , url && h('img', { src: origin ? new URL(url, origin).href : url, width: size, height: size, alt: "",
        onError: event => { event.currentTarget.hidden = true },} ), name
    )
  }
  const inventory = [...(_nullishCoalesce(_optionalChain([result, 'optionalAccess', _29 => _29.components]), () => ( []))), ...(_nullishCoalesce(_optionalChain([result, 'optionalAccess', _30 => _30.items]), () => ( [])))]
  const fields = (
    h(_pluginui.Stack, { gap: 8,}
      , h(_pluginui.Inline, { gap: 12, wrap: true,}
        , h('label', null
          , t("tactics.equipmentChampion")
          , h('input', { value: champion, onChange: (event) => setChampion(event.currentTarget.value), maxLength: 36, style: _tacticskit.fieldStyle,} )
        )
        , h('label', null
          , t("tactics.equipmentForm")
          , h('input', { value: form, onChange: (event) => setForm(event.currentTarget.value), maxLength: 36, style: _tacticskit.fieldStyle,} )
        )
        , h('label', null
          , t("tactics.equipmentCompare")
          , h('input', { value: items, onChange: (event) => setItems(event.currentTarget.value), maxLength: 110, style: _tacticskit.fieldStyle,} )
        )
      )
      , h(_pluginui.Inline, { gap: 8, wrap: true,}
        , h(_pluginui.ActionButton, { action: action, values: { champion: champion.trim(), form: form.trim(), options },
          tone: "primary", onResult: onResult, onError: onError,}, t("tactics.equipmentAnalyze"))
      )
    )
  )
  return (
    h(_pluginui.Card, null
      , h(_pluginui.Stack, { gap: 10,}
        , h(_pluginui.Heading, null, t("tactics.equipment"))
        , current && !result && h(_pluginui.Text, null, t("tactics.gearExpired"))
        , _optionalChain([result, 'optionalAccess', _31 => _31.status]) === "disputed" && h(_pluginui.Alert, { tone: "warning", message: t("tactics.gearDisputed"),} )
        , _optionalChain([result, 'optionalAccess', _32 => _32.advice]) && h('section', { className: "jcc-gear-step",}
          , result.observed_item && target && h('div', { className: "jcc-gear-why", role: "status",}
            , t("tactics.gearObserved", { name: target.champion, item: result.observed_item })
          )
          , h('p', { className: "jcc-equipment-lead",}, result.advice)
          , first && h('div', { className: "jcc-gear-recipe",}
            , first.equipped_component && h('span', null, t("tactics.equipmentWornPart", { part: first.equipped_component }), " ＋" )
            , _optionalChain([first, 'access', _33 => _33.components_used, 'optionalAccess', _34 => _34.map, 'call', _35 => _35((name, index, parts) => h('span', { key: index,}, icon(name), " " , index === parts.length - 1 ? " →" : " ＋"))])
            , h('strong', null, icon(first.item, 38))
          )
          , (first || !inventory.length) && result.reason && h('div', { className: "jcc-gear-why",}, result.reason)
          , target && h('div', { className: "jcc-gear-record",}
            , h('span', null, t("tactics.gearOn", { name: target.champion }))
            , h('strong', null, worn.length ? worn.map((item, index) => h('span', { key: index,}, icon(item.name, 24, item.url)))
              : t(matches.length > 1 ? "tactics.gearMultiple"
                : _optionalChain([unit, 'optionalAccess', _36 => _36.equipment_complete]) && (gearLive || confirmed) ? "tactics.gearEmpty" : "tactics.gearUnknown")
              , !!worn.length && !_optionalChain([unit, 'optionalAccess', _37 => _37.equipment_complete]) && h('small', null, t("tactics.gearPartial"))
            )
            , h('span', null, t("tactics.gearBag"))
            , h('strong', null, inventory.length ? inventory.map((name, index) => h('span', { key: index,}, icon(name, 24)))
              : t(result.components || result.items ? "tactics.gearNone" : "tactics.gearBagUnknown"))
          )
          , first && result.confirm_token && unit && (gearLive || confirmed) && h(Fragment, null
            , result.conflict && h('small', null, t("tactics.gearConflict", { name: result.conflict.item, part: result.conflict.part }))
            , h('div', { className: "jcc-gear-confirm",}
              , h(_pluginui.ActionButton, { action: action, tone: "primary", values: { confirm_token: result.confirm_token },
                onResult: onResult, onError: onError,}
                , result.confirm_worn ? t("tactics.gearConfirmKnown", { names: result.confirm_worn.join("、") })
                  : t("tactics.gearConfirm")
              )
              , h('span', null, t(first.availability === "craft" ? "tactics.gearLeft" : "tactics.gearReadyLeft",
                { names: _optionalChain([result, 'access', _38 => _38.remaining, 'optionalAccess', _39 => _39.join, 'call', _40 => _40(" · ")]) || t("tactics.gearNone") }))
            )
          )
          , first && !result.confirm_token && h('small', null, t("tactics.gearCheck"))
          , confirmed && !first && h('small', { role: "status",}, t("tactics.gearRecorded"))
        )
        , _optionalChain([result, 'optionalAccess', _41 => _41.request, 'optionalAccess', _42 => _42.champion]) && (comparisons.length > 0 || result.status === "disputed") ? (
          h('details', { className: "jcc-equipment-query",}
            , h('summary', null, t("tactics.equipmentEditComparison", { name: result.request.champion }))
            , fields
          )
        ) : fields
        , _optionalChain([result, 'optionalAccess', _43 => _43.status]) === "updated" && h(_pluginui.Text, null, t("tactics.equipmentUpdated"))
        , _optionalChain([result, 'optionalAccess', _44 => _44.status]) === "catalogue_refreshing" && h(_pluginui.Text, null, t("tactics.equipmentRefreshing"))
        , _optionalChain([result, 'optionalAccess', _45 => _45.status]) === "catalogue_unavailable" && h(_pluginui.Text, null, t("tactics.equipmentUnavailable"))
        , _optionalChain([result, 'optionalAccess', _46 => _46.stale]) && h(_pluginui.Alert, { tone: "warning", message: t("tactics.equipmentCache"),} )
        , result && h(_tacticskit.Explain, { details: explain, topic: "equipment",} )
        , _optionalChain([result, 'optionalAccess', _47 => _47.reason]) && !choices.length && h(_pluginui.Text, null, result.reason)
        , _optionalChain([result, 'optionalAccess', _48 => _48.question]) && h(_pluginui.Text, null, result.question)
        , !!_optionalChain([result, 'optionalAccess', _49 => _49.unmatched_items, 'optionalAccess', _50 => _50.length]) && (
          h(_pluginui.Text, null, t("tactics.equipmentUnmatched", { items: result.unmatched_items.join(" · ") }))
        )
        , !!choices.length && h('details', { className: "jcc-equipment-query",}
        , h('summary', null, t("tactics.gearDetails"))
        , comparisons.length > 0 && plan.length > 1 && (
          h(_pluginui.Stack, { gap: 4,}
            , h(_pluginui.Text, null, t("tactics.equipmentPlan"))
            , h('ol', null
              , plan.map((choice, index) => (
                h('li', { key: index,}
                  , h(_pluginui.Text, null, assignmentLabel(choice, t), " · "  , t(`tactics.equipmentAvailability.${choice.availability}`, {
                    parts: _nullishCoalesce(_optionalChain([choice, 'access', _51 => _51.components_used, 'optionalAccess', _52 => _52.join, 'call', _53 => _53(" · ")]), () => ( "")),
                  }))
                )
              ))
            )
          )
        )
        , comparisons.length > 0 && h(_pluginui.Text, null, t("tactics.equipmentIndependent"))
        , choices.map((choice, index) => (
          h(_pluginui.Card, { key: `${choice.item}-${choice.champion}-${choice.form}-${index}`,}
            , h(_pluginui.Stack, { gap: 6,}
              , h(_pluginui.Heading, null, assignmentLabel(choice, t))
              , h(_pluginui.Text, null, t(`tactics.equipmentAvailability.${choice.availability}`, {
                parts: _nullishCoalesce(_optionalChain([choice, 'access', _54 => _54.components_used, 'optionalAccess', _55 => _55.join, 'call', _56 => _56(" · ")]), () => ( "")),
              }))
              , choice.equipped_component && h(_pluginui.Text, null, t("tactics.equipmentWornPart", { part: choice.equipped_component }))
              , !!_optionalChain([choice, 'access', _57 => _57.missing_parts, 'optionalAccess', _58 => _58.length]) && _optionalChain([result, 'optionalAccess', _59 => _59.components]) && !result.stale &&
                h(_pluginui.Text, null, t("tactics.gearMissing", { names: choice.missing_parts.join(" · ") }))
              , !choice.wearable && h(_pluginui.Text, null, t("tactics.equipmentBlocked"))
              , choice.wearable && choice.free_slots == null && choice.additional_slots > 0 && (
                h(_pluginui.Text, null, t("tactics.equipmentSlots", { count: choice.additional_slots }))
              )
              , choice.location === "bench" && h(_pluginui.Text, null, t("tactics.equipmentBench"))
              , choice.preview_required && h(_pluginui.Text, null, t("tactics.equipmentPreview"))
              , choice.reasons.length > 0 && h(_pluginui.Text, null, choice.reasons.join(" · "))
              , !!choice.stats && h(_pluginui.Text, null, choice.stats)
              , !!choice.effect && h(_pluginui.Text, null, choice.effect)
            )
          )
        ))
        )
        , _optionalChain([result, 'optionalAccess', _60 => _60.version]) && h(_pluginui.Text, null, t("tactics.equipmentVersion", { version: result.version }))
        , !choices.length && _optionalChain([result, 'optionalAccess', _61 => _61.builds, 'optionalAccess', _62 => _62.map, 'call', _63 => _63((build) => (
          h(_pluginui.Stack, { key: `${build.champion}-${build.form}`, gap: 4,}
            , build.builds.map((option, index) => option.items.length > 0 && (
              h(_pluginui.Text, { key: index,}, t("tactics.carryItems", {
                hero: [build.champion, build.form].filter(Boolean).join(" · "),
                items: option.items.join(" · "),
              }))
            ))
          )
        ))])
      )
    )
  )
} exports.EquipmentCard = EquipmentCard;

function SearchEntryCard({ entry, t, origin }) {
  const artwork = (url, side) => (
    h('img', { alt: "", width: side, height: side, key: url, src: origin ? new URL(url, origin).href : url,
      style: { objectFit: "contain", background: "#142530", borderRadius: "6px", flexShrink: 0 },
      onError: event => { event.currentTarget.style.display = "none" },} )
  )
  return (
    h(_pluginui.Card, null
      , h(_pluginui.Stack, { gap: 6,}
        , h(_pluginui.Inline, { gap: 8, wrap: true, align: "center",}
          , entry.image_url && artwork(entry.image_url, 46)
          , h(_pluginui.Heading, null, entry.name)
          , h(_pluginui.StatusBadge, { tone: "default",}, entry.type)
          , entry.cost != null && h(_pluginui.StatusBadge, { tone: "default",}, t("tactics.entryCost", { value: entry.cost }))
          , entry.rarity && h(_pluginui.StatusBadge, { tone: "default",}, t("tactics.entryRarity", { value: entry.rarity }))
        )
        , !!_optionalChain([entry, 'access', _64 => _64.traits, 'optionalAccess', _65 => _65.length]) && h(_pluginui.Text, null, t("tactics.entryTraits", { value: entry.traits.join(" · ") }))
        , entry.ability && h(_pluginui.Inline, { gap: 8, align: "center", wrap: true,}
          , entry.ability_url && artwork(entry.ability_url, 28)
          , h(_pluginui.Text, null, t("tactics.entryAbility", { value: entry.ability }))
        )
        , !!_optionalChain([entry, 'access', _66 => _66.recipe, 'optionalAccess', _67 => _67.length]) && h(_pluginui.Text, null, t("tactics.entryRecipe", { value: entry.recipe.join(" + ") }))
        , entry.stats && h(_pluginui.Text, null, entry.stats)
        , entry.thresholds && h(_pluginui.Text, null, t("tactics.entryThresholds", { value: entry.thresholds }))
        , _optionalChain([entry, 'access', _68 => _68.tier_effects, 'optionalAccess', _69 => _69.length])
          ? entry.tier_effects.map(({ tier, effect }) => (
            h(_pluginui.Text, { key: tier,}, t("tactics.entryTier", { tier, effect }))
          ))
          : entry.effect && h(_pluginui.Text, null, entry.effect)
        , entry.reference_url && h(_pluginui.Text, null, entry.reference_url)
      )
    )
  )
}

 function SearchCard({ action, result, role, t, origin, onResult, onError }







) {
  const [query, setQuery] = _pluginui.useState.call(void 0, "")
  const [category, setCategory] = _pluginui.useState("auto")
  const trimmed = query.trim()
  return (
    h(_pluginui.Card, null
      , h(_pluginui.Stack, { gap: 10,}
        , h(_pluginui.Heading, null, t("tactics.search"))
        , h(_pluginui.Text, null, t("tactics.searchHint", { role }))
        , h(_pluginui.Inline, { gap: 12, wrap: true, align: "end",}
          , h('label', null
            , t("tactics.searchQuery")
            , h('input', { value: query, onChange: (event) => setQuery(event.currentTarget.value), maxLength: 60, style: _tacticskit.fieldStyle,} )
          )
          , h('label', null
            , t("tactics.searchCategory")
            , h('select', { value: category, onChange: (event) => setCategory(event.currentTarget.value ), style: _tacticskit.fieldStyle,}
              , _tacticstypes.searchCategories.map((option) => (
                h('option', { key: option, value: option,}, t(`tactics.searchCategoryOption.${option}`))
              ))
            )
          )
          , h(_pluginui.ActionButton, { action: action, values: { query: trimmed, category }, tone: "primary", onResult: onResult, onError: onError,}
            , t("tactics.searchRun")
          )
        )
        , result && (
          h(Fragment, null
            , result.season && (
              h(_pluginui.Text, null, t("tactics.searchSource", {
                season: result.season, version: _nullishCoalesce(result.version, () => ( "")), checked: _nullishCoalesce(result.version_checked_at, () => ( "")),
              }))
            )
            , result.stale && h(_pluginui.Alert, { tone: "warning", message: t(result.bundled ? "tactics.bundledLookup" : "tactics.searchCache"),} )
            , !!_optionalChain([result, 'access', _70 => _70.unavailable_categories, 'optionalAccess', _71 => _71.length]) && (
              h(_pluginui.Text, null, t("tactics.searchMissing", { categories: result.unavailable_categories.join(" · ") }))
            )
            , result.entries.length
              ? result.entries.map((entry, index) => h(SearchEntryCard, { key: `${entry.type}-${entry.name}-${index}`, entry: entry, t: t, origin: origin,} ))
              : result.status && result.status !== "ok" && (
                h(_pluginui.Text, null, t(`tactics.searchStatus.${result.status}`, { query: result.query, defaultValue: _nullishCoalesce(result.message, () => ( "")) }))
              )
          )
        )
      )
    )
  )
} exports.SearchCard = SearchCard;

 function CatalogueCard({ action, status, icons, refresh, t, onResult, onError }







) {
  return (
    h(_pluginui.Card, null
      , h(_pluginui.Stack, { gap: 8,}
        , h(_pluginui.Inline, { gap: 10, wrap: true, align: "center", justify: "space-between",}
          , h(_pluginui.Heading, null, t("tactics.catalogue"))
          , action && (
            h(_pluginui.ActionButton, { action: action, values: {}, onResult: onResult, onError: onError,}
              , t("tactics.refreshCatalogue")
            )
          )
        )
        , status
          ? h(_pluginui.Text, null, t("tactics.catalogueStatus", { season: status.season, version: status.version, checked: status.checked_at }))
          : h(_pluginui.Text, null, t("tactics.catalogueChecking"))
        , _optionalChain([status, 'optionalAccess', _72 => _72.bundled]) && h(_pluginui.Alert, { tone: "info", message: t("tactics.bundledStatus", { tables: status.tables, images: status.images }),} )
        , _optionalChain([status, 'optionalAccess', _73 => _73.pack]) && h(_pluginui.Text, null, t("tactics.offlineReady", { tables: status.pack.tables, images: status.pack.images }))
        , _optionalChain([status, 'optionalAccess', _74 => _74.stale]) && !status.bundled && h(_pluginui.Alert, { tone: "warning", message: t("tactics.catalogueStale"),} )
        , status && !status.bundled && (
          h(_pluginui.Inline, { gap: 10, wrap: true, align: "center",}
            , h(_pluginui.StatusBadge, { tone: status.local && status.local.saved === status.local.total ? "success" : "default",}
              , status.local
                ? t("tactics.localTables", { saved: status.local.saved, total: status.local.total })
                : t("tactics.memoryOnly")
            )
            , icons && icons.total > 0 && (
              h(_pluginui.StatusBadge, { tone: icons.ready === icons.total ? "success" : "default",}
                , t("tactics.iconCoverage", { ready: icons.ready, total: icons.total })
              )
            )
          )
        )
        , (_optionalChain([status, 'optionalAccess', _75 => _75.local, 'optionalAccess', _76 => _76.failed]) || _optionalChain([icons, 'optionalAccess', _77 => _77.failed])) && h(_pluginui.Text, null, t("tactics.localSaveFailed"))
        , icons && icons.ready < icons.total && h(_pluginui.Text, null, t("tactics.iconRetry"))
        , !!_optionalChain([status, 'optionalAccess', _78 => _78.issues, 'optionalAccess', _79 => _79.length]) && (
          h(_pluginui.Text, null, t("tactics.catalogueIssues", { resources: status.issues.map(({ resource }) => t(`catalogue.${resource}`, { defaultValue: resource })).join(" · ") }))
        )
        , refresh && h(_pluginui.Text, null, t(`tactics.catalogueRefresh.${refresh.status}`))
      )
    )
  )
} exports.CatalogueCard = CatalogueCard;

 function VideoSection({ result, action, suggestion, t, onResult, onError }






) {
  const [query, setQuery] = _pluginui.useState.call(void 0, "")
  const value = query.trim() || suggestion
  return (
    h(_pluginui.Stack, { gap: 12,}
      , h(_tacticskit.Pane, { icon: "📺", title: t("tactics.videos"),}
        , h(_pluginui.Stack, { gap: 8,}
          , h(_pluginui.Text, null, t("tactics.videosHint"))
          , h(_pluginui.Inline, { gap: 8, wrap: true, align: "end",}
            , h('label', { style: { flex: 1, minWidth: "180px" },}
              , t("tactics.videosQuery")
              , h('input', {
                value: query,
                onChange: (event) => setQuery(event.currentTarget.value),
                maxLength: 40,
                placeholder: suggestion,
                style: _tacticskit.fieldStyle,}
              )
            )
            , h(_pluginui.ActionButton, { action: action, values: { query: value }, tone: "primary", onResult: onResult, onError: onError,}
              , t("tactics.videosRun")
            )
          )
          , _optionalChain([result, 'optionalAccess', _80 => _80.keyword]) && h(_pluginui.Text, null, t("tactics.videosKeyword", { keyword: result.keyword }))
          , _optionalChain([result, 'optionalAccess', _81 => _81.status]) === "unavailable" && h(_pluginui.Alert, { tone: "warning", message: t("tactics.videosUnavailable"),} )
          , _optionalChain([result, 'optionalAccess', _82 => _82.status]) === "not_found" && h(_pluginui.Text, null, t("tactics.videosNotFound"))
          , _optionalChain([result, 'optionalAccess', _83 => _83.search_url]) && (
            h(_pluginui.Inline, { gap: 8,}
              , h(_pluginui.FileDownload, { href: result.search_url, label: t("tactics.videosOpenSearch"), tone: "default",} )
            )
          )
        )
      )
      , _optionalChain([result, 'optionalAccess', _84 => _84.videos, 'optionalAccess', _85 => _85.map, 'call', _86 => _86((video) => (
        h(_tacticskit.Tile, { key: video.url,}
          , h(_pluginui.Stack, { gap: 4,}
            , h('span', { style: { fontWeight: 700, fontSize: "14px" },}, "▶ " , video.title)
            , h(_pluginui.Text, null, [
              video.author && t("tactics.videoAuthor", { name: video.author }),
              video.duration,
              video.plays != null && t("tactics.videoPlays", { count: video.plays }),
              video.published,
            ].filter(Boolean).join(" · "))
            , video.description && h(_pluginui.Text, null, video.description)
            , h(_pluginui.Inline, { gap: 8,}
              , h(_pluginui.FileDownload, { href: video.url, label: t("tactics.videoOpen"), tone: "default",} )
            )
          )
        )
      ))])
    )
  )
} exports.VideoSection = VideoSection;

return module.exports;
})();
modules["./tactics-lineups"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }var _pluginui = require('@neko/plugin-ui');


var _tacticskit = require('./tactics-kit');

const boardRows = [0, 1, 2, 3]
const boardColumns = [0, 1, 2, 3, 4, 5, 6]

 function BoardGrid({ units, t, observed = false }) {
  const [flipped, setFlipped] = _pluginui.useState.call(void 0, false)
  const rows = flipped ? [...boardRows].reverse() : boardRows
  const cell = (row, col) => units.find((unit) => unit.row === row && unit.col === col)
  const hex = "polygon(50% 0%, 100% 25%, 100% 75%, 50% 100%, 0% 75%, 0% 25%)"
  return (
    h('div', { style: { display: "flex", flexDirection: "column", gap: "8px" },}
      , h('div', { style: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap" },}
        , h('span', { style: { fontSize: "12px", opacity: 0.75 },}, t(observed ? "tactics.guideBoard" : "tactics.boardHint"))
        , h(_pluginui.Button, { onClick: () => { setFlipped(!flipped) },}, t("tactics.boardFlip"))
      )
      , h('div', { className: "jcc-board", style: {
        display: "flex", flexDirection: "column", alignItems: "center", padding: "12px 4px", borderRadius: "8px",
        background: "rgba(80,155,147,0.08)", width: "100%", minWidth: 0, boxSizing: "border-box",
      },}
        , rows.map((row, index) => (
          h('div', { key: row, className: "jcc-board-row", style: {
            display: "grid", gridTemplateColumns: "repeat(7, minmax(0, 1fr))", width: "92%", maxWidth: "504px",
            gap: "0.7%", marginTop: index ? "max(-10px, -1.3%)" : 0, transform: `translateX(${row % 2 ? 3.6 : -3.6}%)`,
          },}
            , boardColumns.map((col) => {
              const unit = cell(row, col)
              return (
                h('div', {
                  key: col,
                  title: unit ? [unit.hero, ...unit.items].join(" · ") : "",
                  style: {
                    minWidth: 0, width: "100%", aspectRatio: "10 / 11", position: "relative", overflow: "hidden", clipPath: hex,
                    display: "flex", alignItems: "center", justifyContent: "center",
                    background: _optionalChain([unit, 'optionalAccess', _ => _.carry]) ? _tacticskit.theme.gold : unit ? _tacticskit.theme.accent : "rgba(127,127,127,0.18)",
                    color: unit ? "#fff" : "inherit",
                  },}

                  , _optionalChain([unit, 'optionalAccess', _2 => _2.portrait_url])
                    ? h('img', {
                        src: unit.portrait_url,
                        alt: unit.hero,
                        title: unit.hero,
                        onError: (event) => { event.currentTarget.style.display = "none" },
                        style: { width: "84%", height: "84%", objectFit: "cover", borderRadius: "50%", border: "1px solid rgba(255,255,255,0.75)" },}
                      )
                    : h('span', { style: {
                        fontSize: "10px", lineHeight: "12px", fontWeight: 700, textAlign: "center", padding: "0 4px",
                        overflow: "hidden", maxHeight: "36px", textShadow: unit ? "0 1px 2px rgba(0,0,0,0.35)" : "none",
                      },}
                        , _nullishCoalesce(_optionalChain([unit, 'optionalAccess', _3 => _3.hero]), () => ( ""))
                      )
                  , _optionalChain([unit, 'optionalAccess', _4 => _4.portrait_url]) && (
                    h('span', { style: {
                      position: "absolute", left: "2px", right: "2px", bottom: _optionalChain([unit, 'access', _5 => _5.item_icons, 'optionalAccess', _6 => _6.length]) ? "33%" : "20%", overflow: "hidden",
                      borderRadius: "4px", padding: "1px 2px", background: "rgba(0,0,0,0.76)",
                      color: "#fff", fontSize: "10px", lineHeight: "12px", textAlign: "center", whiteSpace: "nowrap", textOverflow: "ellipsis",
                    },}
                      , unit.hero
                    )
                  )
                  , !!_optionalChain([unit, 'optionalAccess', _7 => _7.item_icons, 'optionalAccess', _8 => _8.length]) && (
                    h('span', { style: { position: "absolute", bottom: "14%", left: 0, right: 0, display: "flex", justifyContent: "center", gap: "1px" },}
                      , unit.item_icons.slice(0, 3).map((item, itemIndex) => (
                        h('img', {
                          key: `${unit.hero}-${item.name}-${itemIndex}`,
                          src: item.url,
                          alt: item.name,
                          title: item.name,
                          onError: (event) => { event.currentTarget.style.display = "none" },
                          style: { width: "19%", aspectRatio: "1", objectFit: "cover", borderRadius: "2px", border: "1px solid rgba(255,255,255,0.8)" },}
                        )
                      ))
                    )
                  )
                )
              )
            })
          )
        ))
      )
      , !observed && h('div', { style: { display: "flex", flexDirection: "column", alignItems: "flex-start", gap: "7px" },}
        , h(_tacticskit.Chip, { tone: "gold",}, t("tactics.boardCarry"))
        , units.filter((unit) => unit.items.length).map((unit, index) => (
          h('div', { key: `${unit.hero}-${index}`, style: { display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" },}
            , unit.portrait_url && (
              h('img', {
                src: unit.portrait_url,
                alt: unit.hero,
                title: unit.hero,
                onError: (event) => { event.currentTarget.style.display = "none" },
                style: { width: "26px", height: "26px", objectFit: "cover", borderRadius: "50%" },}
              )
            )
            , h('strong', null, unit.hero)
            , unit.carry && h(_tacticskit.Chip, { tone: "gold",}, t("tactics.boardCarryUnit"))
            , unit.items.map((name, itemIndex) => {
              const icon = _optionalChain([unit, 'access', _9 => _9.item_icons, 'optionalAccess', _10 => _10.find, 'call', _11 => _11((item) => item.name === name)])
              return (
                h('span', { key: `${unit.hero}-${name}-${itemIndex}`, style: { display: "inline-flex", gap: "4px", alignItems: "center", fontSize: "12px" },}
                  , icon && (
                    h('img', {
                      src: icon.url,
                      alt: name,
                      title: name,
                      onError: (event) => { event.currentTarget.style.display = "none" },
                      style: { width: "22px", height: "22px", objectFit: "cover", borderRadius: "4px" },}
                    )
                  )
                  , name
                )
              )
            })
          )
        ))
      )
    )
  )
} exports.BoardGrid = BoardGrid;

 function SeasonPicks({ entries, pick, t, onResult, onError, explain }






) {
  return (
    h('section', { className: "jcc-season-picks",}
      , h('h2', { style: { fontSize: "16px", margin: "0 0 12px" },}, t("tactics.seasonPicks"))
      , h('div', { className: "jcc-guide-grid", style: { display: "grid", gap: "12px", gridTemplateColumns: "repeat(auto-fit, minmax(min(245px, 100%), 1fr))" },}
        , entries.map(lineup => {
          const carry = lineup.carries[0]
          const units = _nullishCoalesce(lineup.board, () => ( []))
          const main = units.find(unit => unit.carry)
          const name = _nullishCoalesce(_optionalChain([main, 'optionalAccess', _12 => _12.hero]), () => ( [_optionalChain([carry, 'optionalAccess', _13 => _13.form]), _optionalChain([carry, 'optionalAccess', _14 => _14.hero])].filter(Boolean).join(" ")))
          const items = _optionalChain([main, 'optionalAccess', _15 => _15.items, 'optionalAccess', _16 => _16.length]) ? main.items : _nullishCoalesce(_optionalChain([carry, 'optionalAccess', _17 => _17.items]), () => ( []))
          return (
            h('article', { key: lineup.lineup_id, className: "jcc-guide", style: { minWidth: 0, display: "grid", gap: "10px", padding: "14px", border: `1px solid ${_tacticskit.theme.line}`, borderRadius: "8px" },}
              , h('div', { className: "jcc-guide-head", style: { display: "flex", alignItems: "center", gap: "12px" },}
                , _optionalChain([main, 'optionalAccess', _18 => _18.portrait_url]) && h('img', { src: main.portrait_url, alt: name, width: 54, height: 54,
                  onError: event => { event.currentTarget.style.display = "none" },} )
                , h('div', null
                  , h('strong', null, lineup.name)
                  , name && h('small', { style: { display: "block", marginTop: "4px" },}, t("tactics.carry", { hero: name }))
                )
              )
              , h('div', { className: "jcc-roster", style: { display: "flex", gap: "4px", flexWrap: "wrap" },}
                , lineup.units.map(hero => {
                  const portrait = _optionalChain([units, 'access', _19 => _19.find, 'call', _20 => _20(unit => unit.hero === hero), 'optionalAccess', _21 => _21.portrait_url])
                  return (
                    h('span', { className: "jcc-roster-unit", key: hero, title: hero,}
                      , portrait && h('img', { src: portrait, alt: hero, width: 30, height: 30,
                        onError: event => { event.currentTarget.style.display = "none" },} )
                      , h('span', null, hero)
                    )
                  )
                })
              )
              , items.length > 0 && (
                h('div', { className: "jcc-guide-items",}
                  , items.map((item, index) => {
                    const icon = _optionalChain([main, 'optionalAccess', _22 => _22.item_icons, 'optionalAccess', _23 => _23.find, 'call', _24 => _24(entry => entry.name === item), 'optionalAccess', _25 => _25.url])
                    return (
                      h('span', { key: `${index}-${item}`, title: item,}
                        , icon && h('img', { src: icon, width: 22, height: 22, alt: "", onError: event => { event.currentTarget.style.display = "none" },} )
                        , item
                      )
                    )
                  })
                )
              )
              , h(_pluginui.ActionButton, { action: pick, values: { lineup_id: lineup.lineup_id }, tone: "default", onResult: onResult, onError: onError,}
                , t("tactics.pickLineup")
              )
              , h(_tacticskit.Explain, { details: explain, topic: `preview.${lineup.lineup_id}`,} )
            )
          )
        })
      )
    )
  )
} exports.SeasonPicks = SeasonPicks;

function LineupCard({ lineup, t, actions, targeted, onResult, onError, onVideos }








) {
  const fit = lineup.fit
  const matchedCarry = [_optionalChain([fit, 'optionalAccess', _26 => _26.carry_form]), _optionalChain([fit, 'optionalAccess', _27 => _27.carry])].filter(Boolean).join(" ")
  return (
    h(_tacticskit.Pane, { icon: targeted ? "⭐" : "🧩", title: lineup.name, extra: targeted ? h(_tacticskit.Chip, { tone: "accent",}, t("tactics.targeted")) : undefined,}
      , h(_pluginui.Stack, { gap: 8,}
        , _optionalChain([lineup, 'access', _28 => _28.board, 'optionalAccess', _29 => _29.length]) ? h(BoardGrid, { units: lineup.board, t: t,} ) : null
        , lineup.units.length > 0 && h(_pluginui.Text, null, t("tactics.roster", { units: lineup.units.join(" · ") }))
        , fit && fit.matching_units.length > 0 && (
          h(_pluginui.Text, null, t("tactics.inHand", { units: fit.matching_units.join(" · ") }))
        )
        , _optionalChain([fit, 'optionalAccess', _30 => _30.missing_units]) && fit.missing_units.length > 0 && (
          h(_pluginui.Text, null, t("tactics.missingUnits", { units: fit.missing_units.join(" · ") }))
        )
        , _optionalChain([fit, 'optionalAccess', _31 => _31.equipped_items]) && fit.equipped_items.length > 0 && (
          h(_pluginui.Text, null, t("tactics.lineupEquipped", { hero: matchedCarry, items: fit.equipped_items.join(" · ") }))
        )
        , _optionalChain([fit, 'optionalAccess', _32 => _32.ready_items]) && fit.ready_items.length > 0 && (
          h(_pluginui.Text, null, t("tactics.haveItems", { items: fit.ready_items.join(" · ") }))
        )
        , _optionalChain([fit, 'optionalAccess', _33 => _33.craftable_items]) && fit.craftable_items.length > 0 && (
          h(_pluginui.Text, null, t("tactics.craftItems", { items: fit.craftable_items.map(({ item }) => item).join(" · ") }))
        )
        , lineup.carries.map((carry) => {
          const hero = [carry.form, carry.hero].filter(Boolean).join(" ")
          return (
            h(_pluginui.Text, { key: hero,}
              , carry.items.length
                ? t("tactics.carryItems", { hero, items: carry.items.join(" · ") })
                : t("tactics.carry", { hero })
            )
          )
        })
        , (["early_game", "leveling", "positioning", "augments"] ).map((part) => (
          lineup[part] && h(_pluginui.Text, { key: part,}, t(`tactics.${part}`, { detail: lineup[part] }))
        ))
        , lineup.author && h(_pluginui.Text, null, t("tactics.author", { name: lineup.author }))
        , h(_pluginui.Inline, { gap: 8, wrap: true,}
          , actions.pick && !targeted && (
            h(_pluginui.ActionButton, { action: actions.pick, values: { lineup_id: lineup.lineup_id }, tone: "primary", onResult: onResult, onError: onError,}
              , t("tactics.pickLineup")
            )
          )
          , h(_tacticskit.Explain, { details: actions.explain, topic: `lineup.${lineup.lineup_id}`,} )
          , actions.ask && !actions.explain.action && (
            h(_pluginui.ActionButton, { action: actions.ask, values: { lineup_id: lineup.lineup_id }, onResult: onResult, onError: onError,}
              , t("tactics.askLineupDefault")
            )
          )
          , actions.videos && (
            h(_pluginui.ActionButton, {
              action: actions.videos,
              values: { query: lineup.name.slice(0, 30) },
              onResult: () => { onResult(); onVideos() },
              onError: onError,}

              , t("tactics.findVideos")
            )
          )
        )
      )
    )
  )
}

 function TargetLineupCard({ target, question, actions, role, t, onResult, onError }







) {
  const [text, setText] = _pluginui.useState.call(void 0, "")
  const { lineup, progress } = target
  const total = lineup.units.length
  return (
    h(_tacticskit.Pane, {
      icon: "⭐",
      title: t("tactics.targetTitle", { name: lineup.name }),
      extra: actions.pick && (
        h(_pluginui.ActionButton, { action: actions.pick, values: { lineup_id: "" }, onResult: onResult, onError: onError,}
          , t("tactics.clearTarget")
        )
      ),}

      , h(_pluginui.Stack, { gap: 8,}
        , _optionalChain([lineup, 'access', _34 => _34.board, 'optionalAccess', _35 => _35.length]) ? h(BoardGrid, { units: lineup.board, t: t,} ) : null
        , progress ? (
          h(Fragment, null
            , h(_tacticskit.ScoreBar, { label: t("tactics.targetProgress", { have: progress.have.length, total }), value: total ? Math.round(100 * progress.have.length / total) : 0,} )
            , progress.missing.length > 0 && h(_pluginui.Text, null, t("tactics.missingUnits", { units: progress.missing.join(" · ") }))
          )
        ) : h(_pluginui.Text, null, t("tactics.targetNoBoard"))
        , h(_tacticskit.Explain, { details: actions.explain, topic: `lineup.${lineup.lineup_id}`,} )
        , actions.ask && (
          h(_pluginui.Inline, { gap: 8, wrap: true, align: "end",}
            , h('label', { style: { flex: 1, minWidth: "180px" },}
              , t("tactics.askLineupLabel", { role })
              , h('input', {
                value: text,
                onChange: (event) => setText(event.currentTarget.value),
                maxLength: 80,
                placeholder: t("tactics.askLineupPlaceholder"),
                style: _tacticskit.fieldStyle,}
              )
            )
            , h(_pluginui.ActionButton, {
              action: actions.ask,
              values: { lineup_id: lineup.lineup_id, question: text.trim() },
              tone: "primary",
              onResult: () => { setText(""); onResult() },
              onError: onError,}

              , t("tactics.askLineupSend", { role })
            )
          )
        )
        , question && question.lineup_id === lineup.lineup_id && (
          h(_pluginui.Text, null, t(question.submitted ? "tactics.askLineupSubmitted" : "tactics.askLineupNotSubmitted", { role }))
        )
      )
    )
  )
} exports.TargetLineupCard = TargetLineupCard;

 function LineupSection({ state, find, actions, role, t, onResult, onError, onVideos, api }









) {
  const lineups = _optionalChain([state, 'optionalAccess', _36 => _36.lineups])
  const checkingMatch = _optionalChain([state, 'optionalAccess', _37 => _37.match_needs_confirmation]) === true
  const [query, setQuery] = _pluginui.useState.call(void 0, _nullishCoalesce(_optionalChain([lineups, 'optionalAccess', _38 => _38.query]), () => ( "")))
  const [selected, setSelected] = _pluginui.useState.call(void 0, "")
  const [loading, setLoading] = _pluginui.useState.call(void 0, false)
  const page = _nullishCoalesce(_optionalChain([lineups, 'optionalAccess', _39 => _39.page]), () => ( 1))
  const pages = _nullishCoalesce(_optionalChain([lineups, 'optionalAccess', _40 => _40.pages]), () => ( 1))
  const entries = _nullishCoalesce(_optionalChain([lineups, 'optionalAccess', _41 => _41.entries]), () => ( []))
  const active = _nullishCoalesce(entries.find(row => row.lineup_id === selected), () => ( entries[0]))
  const target = _optionalChain([state, 'optionalAccess', _42 => _42.target_lineup])
  async function load(mode, text = "", nextPage = 1) {
    if (loading) return
    setLoading(true)
    try {
      await api.call(find.id, { mode, query: text, page: nextPage })
      await api.refresh()
      setSelected("")
      setQuery(text)
      onResult()
    } catch (error) {
      onError(error instanceof Error ? error : new Error(t("panel.actionFailed")))
    } finally {
      setLoading(false)
    }
  }
  _pluginui.useEffect.call(void 0, () => {
    if (!lineups || lineups.status === "updated") void load("browse")
  }, [])
  function search() {
    const value = query.trim()
    void load(value ? "search" : "browse", value)
  }
  return (
    h(_pluginui.Stack, { gap: 12,}
      , h(_tacticskit.Pane, { icon: "💬", title: t("tactics.consultTitle"),}
        , h(_pluginui.Stack, { gap: 10,}
          , h(_pluginui.Inline, { gap: 8, wrap: true,}
            , h(_pluginui.Button, { disabled: loading, tone: _optionalChain([lineups, 'optionalAccess', _43 => _43.mode]) === "browse" ? "success" : "default",
              onClick: () => load("browse"),}, t("tactics.consultPath.browse"))
            , !checkingMatch && h(_pluginui.Button, { disabled: loading, tone: _optionalChain([lineups, 'optionalAccess', _44 => _44.mode]) === "fit" ? "success" : "default",
              onClick: () => load("fit"),}, t("tactics.consultPath.fit"))
            , _optionalChain([lineups, 'optionalAccess', _45 => _45.season]) && h(_pluginui.Text, null, t("tactics.guideVersion", { season: lineups.season, version: lineups.version }))
          )
          , h(_pluginui.Inline, { gap: 8, wrap: true, align: "end",}
            , h('label', { style: { flex: 1, minWidth: "180px" },}
              , t("tactics.consultQuery")
              , h('input', { className: "jcc-lineup-search", value: query, onInput: event => setQuery(event.currentTarget.value),
                onKeyDown: event => { if (event.key === "Enter" && !event.isComposing) search() },
                placeholder: t("tactics.consultPath.search"), maxLength: 30, style: _tacticskit.fieldStyle,} )
            )
            , h(_pluginui.Button, { disabled: loading, tone: "primary", onClick: search,}, t("tactics.consultSearch"))
          )
          , _optionalChain([lineups, 'optionalAccess', _46 => _46.mode]) === "fit" && _optionalChain([state, 'optionalAccess', _47 => _47.has_lineup_facts]) && h(_pluginui.Text, null, t("tactics.fitBasis"))
          , loading && h(_pluginui.Text, null, t("tactics.guidesLoading"))
          , _optionalChain([lineups, 'optionalAccess', _48 => _48.status]) === "ok" && h(_pluginui.Inline, { gap: 10, wrap: true, align: "center",}
            , h('strong', { className: "jcc-page-count",}, t("tactics.guideCount", { count: _nullishCoalesce(lineups.total, () => ( entries.length)), page, pages }))
            , pages > 1 && h(Fragment, null
              , h(_pluginui.Button, { disabled: loading || page <= 1, onClick: () => load(lineups.mode, lineups.query, page - 1),}, t("tactics.guidesPrev"))
              , h(_pluginui.Button, { disabled: loading || page >= pages, onClick: () => load(lineups.mode, lineups.query, page + 1),}, t("tactics.guidesNext"))
            )
          )
        )
      )
      , _optionalChain([lineups, 'optionalAccess', _49 => _49.status]) === "ok" && active ? (
        h(Fragment, null
          , lineups.stale && h(_pluginui.Alert, { tone: "warning", message: t(lineups.bundled ? "tactics.bundledLookup" : "tactics.cache"),} )
          , h('div', { className: "jcc-library-grid", style: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(280px,100%),1fr))", gap: "8px" },}
            , entries.map(lineup => {
              const main = _optionalChain([lineup, 'access', _50 => _50.board, 'optionalAccess', _51 => _51.find, 'call', _52 => _52(unit => unit.carry)])
              const carry = lineup.carries[0]
              const items = _optionalChain([main, 'optionalAccess', _53 => _53.items, 'access', _54 => _54.length]) ? main.items : _optionalChain([carry, 'optionalAccess', _55 => _55.items])
              return h('article', { key: lineup.lineup_id, className: "jcc-library-row", 'data-selected': lineup === active ? "true" : "false",}
                , h('button', { type: "button", 'aria-pressed': lineup === active ? "true" : "false", onClick: () => setSelected(lineup.lineup_id),}
                  , _optionalChain([main, 'optionalAccess', _56 => _56.portrait_url]) && h('img', { src: main.portrait_url, width: 43, height: 43, alt: "",
                    onError: event => { event.currentTarget.style.display = "none" },} )
                  , h('span', null, h('strong', null, lineup.name)
                    , h('small', null, [_nullishCoalesce(_optionalChain([main, 'optionalAccess', _57 => _57.hero]), () => ( _optionalChain([carry, 'optionalAccess', _58 => _58.hero]))), ...(_nullishCoalesce(items, () => ( [])))].filter(Boolean).join(" · ") || lineup.units.join(" · "))
                    , !!_optionalChain([lineup, 'access', _59 => _59.fit, 'optionalAccess', _60 => _60.matching_units, 'access', _61 => _61.length]) && h('small', null, t("tactics.inHand", { units: lineup.fit.matching_units.join(" · ") }))
                  )
                )
                , h(_pluginui.Inline, { gap: 8, wrap: true, align: "center",}
                  , h(_pluginui.Button, { onClick: () => {
                    setSelected(lineup.lineup_id)
                    requestAnimationFrame(() => _optionalChain([document, 'access', _62 => _62.querySelector, 'call', _63 => _63(".jcc-library-detail"), 'optionalAccess', _64 => _64.scrollIntoView, 'call', _65 => _65({ block: "start" })]))
                  },}, t("tactics.guideDetail"))
                  , _optionalChain([target, 'optionalAccess', _66 => _66.lineup, 'access', _67 => _67.lineup_id]) === lineup.lineup_id ? h(_tacticskit.Chip, { tone: "accent",}, t("tactics.targeted"))
                    : actions.pick && !checkingMatch && h(_pluginui.ActionButton, { action: actions.pick, values: { lineup_id: lineup.lineup_id },
                      onResult: onResult, onError: onError,}, t("tactics.pickLineup"))
                )
              )
            })
          )
          , h('div', { className: "jcc-library-detail",}
            , h(LineupCard, { key: active.lineup_id, lineup: active, t: t, actions: actions,
              targeted: _optionalChain([target, 'optionalAccess', _68 => _68.lineup, 'access', _69 => _69.lineup_id]) === active.lineup_id, onResult: onResult, onError: onError, onVideos: onVideos,} )
          )
        )
      ) : lineups ? (
        h(_pluginui.Text, null, t(`tactics.lineupStatus.${lineups.status}`))
      ) : null
      , target && h(TargetLineupCard, { target: target, question: _optionalChain([state, 'optionalAccess', _70 => _70.lineup_question]), actions: actions, role: role, t: t, onResult: onResult, onError: onError,} )
    )
  )
} exports.LineupSection = LineupSection;

return module.exports;
})();
modules["./tactics-advisor"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }var _pluginui = require('@neko/plugin-ui');
var _tacticstypes = require('./tactics-types');

var _tacticskit = require('./tactics-kit');

 function MatchupSection({ result, scout, action, checkingMatch, t, onResult, onError, explain }








) {
  const [opponentText, setOpponentText] = _pluginui.useState.call(void 0, "")
  const [preferScout, setPreferScout] = _pluginui.useState.call(void 0, true)
  const manual = result
  const usingScout = Boolean(scout && (preferScout || !manual))
  result = usingScout ? scout : manual
  const opponent = opponentText
    .split(/[、,，\n]+/)
    .map((name) => name.trim())
    .filter(Boolean)
    .slice(0, 12)
    .map((name) => ({ name }))
  return (
    h(_pluginui.Stack, { gap: 12,}
      , h(_tacticskit.Pane, { icon: "⚔️", title: t("tactics.matchup"),}
        , h(_pluginui.Text, null, t("tactics.matchupHint"))
        , scout && (
          h(_pluginui.Inline, { gap: 8, wrap: true,}
            , h(_pluginui.Button, { tone: usingScout ? "success" : "default", onClick: () => { setPreferScout(true) },}
              , t("tactics.scouted")
            )
            , manual && (
              h(_pluginui.Button, { tone: !usingScout ? "success" : "default", onClick: () => { setPreferScout(false) },}
                , t("tactics.manualOpponent")
              )
            )
          )
        )
        , h('label', { style: { display: "flex", flexDirection: "column", gap: "5px" },}
          , t("tactics.matchupInput")
          , h('textarea', {
            value: opponentText,
            onChange: (event) => setOpponentText(event.currentTarget.value),
            maxLength: 420,
            placeholder: t("tactics.matchupInputHint"),
            style: _tacticskit.fieldStyle,}
          )
        )
        , !checkingMatch && action && (
          h(_pluginui.Inline, { gap: 8,}
            , h(_pluginui.ActionButton, {
              action: action,
              values: { topic: "matchup", opponent },
              tone: "primary",
              onResult: () => { setPreferScout(false); onResult() },
              onError: onError,}

              , t("tactics.matchupRun")
            )
          )
        )
        , checkingMatch && h(_pluginui.Alert, { tone: "info", message: t("tactics.confirmMatch"),} )
        , _optionalChain([result, 'optionalAccess', _ => _.message]) && h(_pluginui.Text, null, result.message)
        , _optionalChain([result, 'optionalAccess', _2 => _2.question]) && h(_pluginui.Text, null, result.question)
        , _optionalChain([result, 'optionalAccess', _3 => _3.threat_summary]) && h(_pluginui.Text, null, result.threat_summary)
        , h(_tacticskit.Explain, { details: explain, topic: usingScout ? "scout" : "matchup",} )
        , _optionalChain([result, 'optionalAccess', _4 => _4.next]) && h('div', { style: { borderLeft: "3px solid #7252d8", padding: "8px 10px", background: "rgba(114,82,216,0.06)" },}, result.next)
        , _optionalChain([result, 'optionalAccess', _5 => _5.version]) && (
          h(_pluginui.Text, null, t("tactics.analysisSource", {
            season: _nullishCoalesce(result.season, () => ( "")),
            version: result.version,
            checked: _nullishCoalesce(result.version_checked_at, () => ( "")),
          }))
        )
        , _optionalChain([result, 'optionalAccess', _6 => _6.stale]) && h(_pluginui.Alert, { tone: "warning", message: t("tactics.searchCache"),} )
        , _optionalChain([result, 'optionalAccess', _7 => _7.basis]) && h(_pluginui.Text, null, result.basis)
      )
      , !!_optionalChain([result, 'optionalAccess', _8 => _8.opponent_units, 'optionalAccess', _9 => _9.length]) && (
        h(_tacticskit.Pane, { icon: "👁️", title: t("tactics.matchupOpponents"),}
          , h(_pluginui.Inline, { gap: 6, wrap: true,}, result.opponent_units.map((name) => h(_tacticskit.Chip, { key: name,}, name)))
          , !!_optionalChain([result, 'access', _10 => _10.threats, 'optionalAccess', _11 => _11.length]) && (
            h(_tacticskit.TileGrid, null
              , result.threats.map((threat) => (
                h(_tacticskit.Tile, { key: `${threat.champion}-${_nullishCoalesce(threat.stars, () => ( 0))}`,}
                  , h('div', { style: { display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" },}
                    , h('strong', null, threat.champion)
                    , threat.stars != null && threat.stars > 0 && h(_tacticskit.Chip, null, t("tactics.stars", { count: threat.stars }))
                    , threat.role && h(_tacticskit.Chip, null, threat.role)
                    , threat.damage && h(_tacticskit.Chip, null, threat.damage)
                  )
                  , !!_optionalChain([threat, 'access', _12 => _12.equipment, 'optionalAccess', _13 => _13.length]) && (
                    h(_pluginui.Inline, { gap: 5, wrap: true,}, threat.equipment.map((item) => h(_tacticskit.Chip, { key: item,}, item)))
                  )
                )
              ))
            )
          )
          , !!_optionalChain([result, 'access', _14 => _14.active_traits, 'optionalAccess', _15 => _15.length]) && (
            h(_pluginui.Inline, { gap: 6, wrap: true,}
              , result.active_traits.map((trait) => (
                h(_tacticskit.Chip, { key: trait.name,}
                  , trait.name, " " , trait.count, trait.active_tier != null ? ` · ${t("tactics.activeTraitTier", { tier: trait.active_tier })}` : ""
                )
              ))
            )
          )
        )
      )
      , !!_optionalChain([result, 'optionalAccess', _16 => _16.counter_items, 'optionalAccess', _17 => _17.length]) && (
        h(_tacticskit.Pane, { icon: "🛡️", title: t("tactics.matchupItems"),}
          , result.counter_items.map((need) => (
            h('div', { key: need.need, style: { display: "flex", flexDirection: "column", gap: "7px" },}
              , h('strong', null, need.need)
              , h(_pluginui.Text, null, need.reason)
              , !!need.items.length && (
                h(_tacticskit.TileGrid, null
                  , need.items.map((item) => (
                    h(_tacticskit.Tile, { key: item.item,}
                      , h('div', { style: { display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" },}
                        , h('strong', null, item.item)
                        , item.ready && h(_tacticskit.Chip, { tone: "good",}, t("tactics.itemReady"))
                        , !item.ready && item.craftable_now && h(_tacticskit.Chip, { tone: "accent",}, t("tactics.itemCraftable"))
                      )
                      , item.champion && h(_pluginui.Text, null, t("tactics.itemTarget", { hero: item.champion }))
                      , !!item.recipe.length && (
                        h(_pluginui.Inline, { gap: 5, wrap: true,}, item.recipe.map((part, index) => h(_tacticskit.Chip, { key: `${part}-${index}`,}, part)))
                      )
                      , item.fit != null && h(_tacticskit.ScoreBar, { label: t("tactics.scoreFit"), value: item.fit,} )
                    )
                  ))
                )
              )
            )
          ))
        )
      )
      , !!_optionalChain([result, 'optionalAccess', _18 => _18.contested, 'optionalAccess', _19 => _19.length]) && (
        h(_pluginui.Alert, { tone: "warning", message: t("tactics.contestedUnits", { units: result.contested.join(" · ") }),} )
      )
      , _optionalChain([result, 'optionalAccess', _20 => _20.contested_note]) && h(_pluginui.Text, null, result.contested_note)
      , !!_optionalChain([result, 'optionalAccess', _21 => _21.unmatched_opponents, 'optionalAccess', _22 => _22.length]) && (
        h(_pluginui.Alert, { tone: "warning", message: t("tactics.unmatchedOpponents", { units: result.unmatched_opponents.join(" · ") }),} )
      )
    )
  )
} exports.MatchupSection = MatchupSection;

function advisorRows(topic, result) {
  switch (topic) {
    case "craft": return _optionalChain([result, 'access', _23 => _23.plan, 'optionalAccess', _24 => _24.length]) ? result.plan : _nullishCoalesce(result.craftable, () => ( []))
    case "loadout": return _nullishCoalesce(result.champions, () => ( []))
    case "strength": return _nullishCoalesce(result.entries, () => ( []))
    case "augments": return _nullishCoalesce(result.candidates, () => ( []))
    case "emblems": return _nullishCoalesce(result.options, () => ( []))
    case "stars": return _nullishCoalesce(result.levels, () => ( []))
  }
}

function AdvisorTile({ row, index, topic, t }

) {
  const title = _nullishCoalesce(_nullishCoalesce(_nullishCoalesce(_nullishCoalesce(_nullishCoalesce(row.item, () => ( row.champion)), () => ( row.name)), () => ( row.emblem)), () => ( row.trait)), () => ( (
    row.stars != null ? t("tactics.stars", { count: row.stars }) : t("tactics.analysisEntry", { index: index + 1 })
  )))
  const score = _nullishCoalesce(_nullishCoalesce(row.score, () => ( row.fit)), () => ( row.popularity))
  const pairing = topic === "augments" ? row.pairing : undefined
  const detail = _nullishCoalesce(_nullishCoalesce(_nullishCoalesce(_nullishCoalesce(row.timing, () => ( row.detail)), () => ( row.effect)), () => ( row.ability_effect)), () => ( row.note))
  const tags = [
    row.fit_grade,
    row.role,
    row.to_tier != null ? t("tactics.emblemTier", { tier: row.to_tier }) : "",
    ...(Array.isArray(row.tags) ? row.tags : []),
  ].filter((tag) => Boolean(tag))
  const statFields = [
    "health", "starting_mana", "max_mana", "attack_damage", "attack_speed",
    "armor", "magic_resist", "attack_range", "crit_chance",
  ]
  const stats = statFields
    .filter((key) => row[key] != null)
    .map((key) => t(`tactics.starStat.${key}`, { value: row[key] }))
  const secondary = _nullishCoalesce(_nullishCoalesce(row.reasons, () => ( row.notes)), () => ( []))
  const items = Array.isArray(row.items)
    ? row.items.map((item) => typeof item === "string" ? item : `${_nullishCoalesce(item.item, () => ( ""))}${item.fit != null ? ` ${item.fit}` : ""}`).filter(Boolean)
    : []
  const recipe = Array.isArray(row.recipe) ? row.recipe : Array.isArray(row.components_used) ? row.components_used : []
  const holders = Array.isArray(row.holders) ? row.holders.filter((holder) => holder.champion) : []
  return (
    h(_tacticskit.Tile, { key: `${String(title)}-${index}`,}
      , h('div', { style: { display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" },}
        , h('strong', null, String(title))
        , tags.map((tag) => h(_tacticskit.Chip, { key: tag,}, tag))
        , score != null || pairing != null ? (
          h(_tacticskit.Chip, { tone: "accent",}
            , t(pairing != null ? "tactics.scoreSynergy" : "tactics.scoreValue"), " "
            , pairing != null ? `${pairing > 0 ? "+" : ""}${pairing}` : score
          )
        ) : null
      )
      , detail && h(_pluginui.Text, null, String(detail))
      , topic === "strength" && row.guide_uses != null && (
        h(_pluginui.Text, null, t("tactics.guideItemEvidence", {
          count: row.guide_uses,
          carries: _nullishCoalesce(row.carry_uses, () => ( 0)),
        }))
      )
      , topic === "strength" && row.guide_mentions != null && (
        h(_pluginui.Text, null, t("tactics.guideAugmentEvidence", { count: row.guide_mentions }))
      )
      , topic === "loadout" && row.location && (
        h(_tacticskit.Chip, null, t(`tactics.location.${row.location}`, { defaultValue: row.location }))
      )
      , topic === "loadout" && row.free_slots != null && (
        h(_pluginui.Text, null, t("tactics.freeSlots", { count: row.free_slots }))
      )
      , topic === "loadout" && !!_optionalChain([row, 'access', _25 => _25.guide_items_missing, 'optionalAccess', _26 => _26.length]) && (
        h(_pluginui.Text, null, t("tactics.guideItemsMissing", { items: row.guide_items_missing.join(" · ") }))
      )
      , topic === "emblems" && row.emblems_needed != null && (
        h(_pluginui.Text, null, t("tactics.emblemsNeeded", {
          count: row.emblems_needed,
          from: _nullishCoalesce(row.from_tier, () => ( "—")),
          to: _nullishCoalesce(row.to_tier, () => ( "—")),
        }))
      )
      , topic === "emblems" && row.next_effect && h(_pluginui.Text, null, row.next_effect)
      , topic === "emblems" && row.trait && h(_pluginui.Text, null, t("tactics.emblemTrait", { trait: row.trait }))
      , topic === "emblems" && row.is_target && h(_tacticskit.Chip, { tone: "accent",}, t("tactics.targetTrait"))
      , topic === "emblems" && row.ready && h(_tacticskit.Chip, { tone: "good",}, t("tactics.itemReady"))
      , topic === "emblems" && !row.ready && row.craftable_now && h(_tacticskit.Chip, { tone: "accent",}, t("tactics.itemCraftable"))
      , topic === "augments" && row.status === "unresolved" && (
        h(_pluginui.Text, null, t("tactics.unresolvedAugment", { variants: _nullishCoalesce(_optionalChain([row, 'access', _27 => _27.variants, 'optionalAccess', _28 => _28.join, 'call', _29 => _29(" · ")]), () => ( "")) }))
      )
      , topic === "augments" && !!_optionalChain([row, 'access', _30 => _30.pairs_well, 'optionalAccess', _31 => _31.length]) && (
        h(_pluginui.Text, null, t("tactics.augmentPairsWell", { reasons: row.pairs_well.join(" · ") }))
      )
      , topic === "augments" && !!_optionalChain([row, 'access', _32 => _32.conflicts, 'optionalAccess', _33 => _33.length]) && (
        h(_pluginui.Text, null, t("tactics.augmentConflicts", { reasons: row.conflicts.join(" · ") }))
      )
      , topic === "craft" && row.stats && h(_pluginui.Text, null, row.stats)
      , topic === "loadout" && !!_optionalChain([row, 'access', _34 => _34.items, 'optionalAccess', _35 => _35.length]) && (
        h(_pluginui.Stack, { gap: 5,}
          , row.items.map((item, itemIndex) => (
            h('div', { key: `${item.item}-${itemIndex}`, style: { paddingLeft: "8px", borderLeft: `2px solid ${_tacticskit.theme.line}` },}
              , h(_pluginui.Inline, { gap: 6, wrap: true, align: "center",}
                , h('strong', null, item.item)
                , h(_tacticskit.Chip, { tone: "accent",}, t("tactics.scoreFit"), " " , item.fit)
                , item.fit_grade && h(_tacticskit.Chip, null, item.fit_grade)
              )
              , !!_optionalChain([item, 'access', _36 => _36.reasons, 'optionalAccess', _37 => _37.length]) && h(_pluginui.Text, null, item.reasons.join(" · "))
            )
          ))
        )
      )
      , !!stats.length && h(_pluginui.Text, null, stats.join(" · "))
      , !!recipe.length && h(_pluginui.Inline, { gap: 5, wrap: true,}, recipe.map((item, itemIndex) => h(_tacticskit.Chip, { key: `${item}-${itemIndex}`,}, item)))
      , topic !== "loadout" && !!items.length && h(_pluginui.Text, null, items.join(" · "))
      , !!holders.length && (
        h(_pluginui.Inline, { gap: 5, wrap: true,}
          , h(_pluginui.Text, null, t("tactics.possibleHolders"))
          , holders.map((holder) => (
            h(_tacticskit.Chip, { key: holder.champion,}
              , holder.champion
              , holder.free_slots != null ? ` · ${t("tactics.freeSlots", { count: holder.free_slots })}` : ""
            )
          ))
        )
      )
      , !!secondary.length && h(_pluginui.Text, null, secondary.join(" · "))
    )
  )
}

function AdvisorResultCard({ topic, result, t }) {
  if (!result) return null
  const rows = advisorRows(topic, result)
  const craftAlternatives = topic === "craft"
    ? (_nullishCoalesce(result.craftable, () => ( []))).filter((entry) => !_optionalChain([result, 'access', _38 => _38.plan, 'optionalAccess', _39 => _39.some, 'call', _40 => _40((planned) => planned.item === entry.item)])).slice(0, 6)
    : []
  return (
    h(_pluginui.Card, null
      , h(_pluginui.Stack, { gap: 9,}
        , result.version && (
          h(_pluginui.Text, null, t("tactics.analysisSource", {
            season: _nullishCoalesce(result.season, () => ( "")),
            version: result.version,
            checked: _nullishCoalesce(result.version_checked_at, () => ( "")),
          }))
        )
        , result.stale && h(_pluginui.Alert, { tone: "warning", message: t("tactics.searchCache"),} )
        , result.message && h(_pluginui.Text, null, result.message)
        , result.question && h(_pluginui.Text, null, result.question)
        , result.next && h('div', { style: { borderLeft: "3px solid #7252d8", padding: "8px 10px", background: "rgba(114,82,216,0.06)" },}, result.next)
        , result.basis && h(_pluginui.Text, null, result.basis)
        , result.note && h(_pluginui.Text, null, result.note)
        , topic === "stars" && result.champion && (
          h(_pluginui.Text, null, result.ability ? `${result.champion} · ${result.ability}` : result.champion)
        )
        , topic === "augments" && !!_optionalChain([result, 'access', _41 => _41.picked, 'optionalAccess', _42 => _42.length]) && (
          h(_pluginui.Inline, { gap: 6, wrap: true,}
            , h(_pluginui.Text, null, t("tactics.pickedAugments"))
            , result.picked.map((pick) => h(_tacticskit.Chip, { key: pick.name,}, pick.name))
          )
        )
        , topic === "augments" && !!_optionalChain([result, 'access', _43 => _43.notes, 'optionalAccess', _44 => _44.length]) && (
          h(_pluginui.Stack, { gap: 4,}, result.notes.map((note, index) => h(_pluginui.Text, { key: index,}, note)))
        )
        , topic === "augments" && !!_optionalChain([result, 'access', _45 => _45.lineup_augments, 'optionalAccess', _46 => _46.length]) && (
          h(_pluginui.Stack, { gap: 4,}
            , h(_pluginui.Text, null, t("tactics.guideAugments"))
            , result.lineup_augments.map((guide) => (
              h(_pluginui.Text, { key: `${guide.lineup}-${guide.augments.join("-")}`,}
                , guide.lineup, " · "  , guide.augments.join(" · ")
              )
            ))
          )
        )
        , topic === "craft" && !!_optionalChain([result, 'access', _47 => _47.leftover_components, 'optionalAccess', _48 => _48.length]) && (
          h(_pluginui.Text, null, t("tactics.remainingComponents", { items: result.leftover_components.join(" · ") }))
        )
        , topic === "craft" && !!_optionalChain([result, 'access', _49 => _49.components, 'optionalAccess', _50 => _50.length]) && (
          h(_pluginui.Inline, { gap: 6, wrap: true,}
            , h(_pluginui.Text, null, t("tactics.componentsAvailable"))
            , result.components.map((item, index) => h(_tacticskit.Chip, { key: `${item}-${index}`,}, item))
          )
        )
        , topic === "craft" && !!_optionalChain([result, 'access', _51 => _51.ready_items, 'optionalAccess', _52 => _52.length]) && (
          h(_pluginui.Inline, { gap: 6, wrap: true,}
            , h(_pluginui.Text, null, t("tactics.readyItems"))
            , result.ready_items.map((item, index) => h(_tacticskit.Chip, { key: `${item}-${index}`,}, item))
          )
        )
        , topic === "craft" && !!_optionalChain([result, 'access', _53 => _53.one_away, 'optionalAccess', _54 => _54.length]) && (
          h(_pluginui.Text, null, t("tactics.oneAway", { items: result.one_away.map((entry) => t("tactics.oneAwayItem", {
            item: entry.item, missing: entry.missing,
          })).join(" · ") }))
        )
        , topic === "loadout" && !!_optionalChain([result, 'access', _55 => _55.swaps, 'optionalAccess', _56 => _56.length]) && (
          h(_pluginui.Stack, { gap: 4,}
            , h(_pluginui.Text, null, t("tactics.loadoutSwapHint"))
            , result.swaps.map((swap) => (
              h(_pluginui.Text, { key: `${swap.item}-${swap.from}-${swap.to}`,}
                , swap.item, "：", swap.from, " → "  , swap.to
                , swap.fit_now != null && swap.fit_after != null ? ` · ${t("tactics.swapFit", { before: swap.fit_now, after: swap.fit_after })}` : ""
                , swap.note ? ` · ${swap.note}` : ""
              )
            ))
          )
        )
        , topic === "craft" && !!Object.keys(_nullishCoalesce(result.contested_components, () => ( {}))).length && (
          h(_pluginui.Text, null, t("tactics.contestedComponents", {
            items: Object.entries(_nullishCoalesce(result.contested_components, () => ( {})))
              .map(([item, names]) => `${item}（${names.join("、")}）`)
              .join(" · "),
          }))
        )
        , !!_optionalChain([(_nullishCoalesce(result.unmatched, () => ( result.unmatched_champions))), 'optionalAccess', _57 => _57.length]) && (
          h(_pluginui.Alert, { tone: "warning", message: t("tactics.unmatchedChampions", {
            units: (_nullishCoalesce(_nullishCoalesce(result.unmatched, () => ( result.unmatched_champions)), () => ( []))).join(" · "),
          }),} )
        )
        , !!_optionalChain([result, 'access', _58 => _58.unresolved, 'optionalAccess', _59 => _59.length]) && (
          h(_pluginui.Alert, { tone: "info", message: t("tactics.unresolvedAugments", {
            names: result.unresolved.map((entry) => entry.name).join(" · "),
          }),} )
        )
        , rows.map((row, index) => (
          h(AdvisorTile, { key: `${topic}-${index}`, row: row, index: index, topic: topic, t: t,} )
        ))
        , craftAlternatives.length > 0 && (
          h(_pluginui.Stack, { gap: 5,}
            , h(_pluginui.Text, null, t("tactics.craftableAlternatives"))
            , craftAlternatives.map((entry) => (
              h(_pluginui.Inline, { key: entry.item, gap: 6, wrap: true, align: "center",}
                , h('strong', null, entry.item)
                , entry.champion && h(_pluginui.Text, null, t("tactics.itemTarget", { hero: entry.champion }))
                , entry.fit != null && h(_tacticskit.Chip, { tone: "accent",}, t("tactics.scoreFit"), " " , entry.fit)
                , entry.timing && h(_pluginui.Text, null, entry.timing)
                , !!_optionalChain([entry, 'access', _60 => _60.recipe, 'optionalAccess', _61 => _61.length]) && entry.recipe.map((item, index) => (
                  h(_tacticskit.Chip, { key: `${item}-${index}`,}, item)
                ))
                , !!_optionalChain([entry, 'access', _62 => _62.reasons, 'optionalAccess', _63 => _63.length]) && h(_pluginui.Text, null, entry.reasons.join(" · "))
              )
            ))
          )
        )
        , !rows.length && !result.message && !result.question && !result.next && (
          h(_pluginui.Text, null, t(result.status === "not_found" ? "tactics.emptyResult.not_found" : "tactics.emptyResult.unknown"))
        )
      )
    )
  )
}

 function AdvisorSection({ action, results, checkingMatch, t, onResult, onError, explain }







) {
  const [topic, setTopic] = _pluginui.useState("craft")
  const [champion, setChampion] = _pluginui.useState.call(void 0, "")
  const [namesText, setNamesText] = _pluginui.useState.call(void 0, "")
  const [kind, setKind] = _pluginui.useState("equipment")
  const names = namesText.split(/[、,，\n]+/).map((name) => name.trim()).filter(Boolean).slice(0, 6)
  const result = _optionalChain([results, 'optionalAccess', _64 => _64[topic]])
  const values = {
    topic,
    ...(topic === "strength" ? { kind, champion: champion.trim() || undefined, names } : {}),
    ...(topic === "augments" ? { names } : {}),
    ...(topic === "stars" ? { champion: champion.trim() } : {}),
  }
  return (
    h(_pluginui.Stack, { gap: 10,}
      , h(_tacticskit.Pane, { icon: "🧠", title: t("tactics.analyze"),}
        , h(_pluginui.Inline, { gap: 8, wrap: true, align: "end",}
          , h('label', null
            , t("tactics.analysisTopic")
            , h('select', { value: topic, onChange: (event) => setTopic(event.currentTarget.value ), style: _tacticskit.fieldStyle,}
              , _tacticstypes.advisorTopics.map((option) => (
                h('option', { key: option, value: option,}, t(`tactics.analysis.${option}`))
              ))
            )
          )
          , topic === "strength" && (
            h(Fragment, null
              , h('label', null
                , t("tactics.strengthKind")
                , h('select', { value: kind, onChange: (event) => setKind(event.currentTarget.value ), style: _tacticskit.fieldStyle,}
                  , h('option', { value: "equipment",}, t("tactics.searchCategoryOption.equipment"))
                  , h('option', { value: "augment",}, t("tactics.searchCategoryOption.augment"))
                )
              )
              , h('label', null
                , t("tactics.equipmentChampion")
                , h('input', { value: champion, onChange: (event) => setChampion(event.currentTarget.value), maxLength: 36, style: _tacticskit.fieldStyle,} )
              )
            )
          )
          , topic === "stars" && (
            h('label', null
              , t("tactics.starChampion")
              , h('input', { value: champion, onChange: (event) => setChampion(event.currentTarget.value), maxLength: 36, style: _tacticskit.fieldStyle,} )
            )
          )
          , (topic === "strength" || topic === "augments") && (
            h('label', null
              , t("tactics.analysisNames")
              , h('input', { value: namesText, onChange: (event) => setNamesText(event.currentTarget.value), maxLength: 180, style: _tacticskit.fieldStyle,} )
            )
          )
          , !checkingMatch && action && (
            h(_pluginui.ActionButton, { action: action, values: values, tone: "primary", onResult: onResult, onError: onError,}
              , t("tactics.analysisRun")
            )
          )
        )
        , checkingMatch && h(_pluginui.Alert, { tone: "info", message: t("tactics.confirmMatch"),} )
      )
      , h(AdvisorResultCard, { topic: topic, result: result, t: t,} )
      , h(_tacticskit.Explain, { details: explain, topic: topic,} )
    )
  )
} exports.AdvisorSection = AdvisorSection;

return module.exports;
})();
modules["./tactics-roster"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }var _pluginui = require('@neko/plugin-ui');
var _tacticslineups = require('./tactics-lineups');
var _tacticskit = require('./tactics-kit');


function useRosterVisibility(group) {
  const deadline = group.until_ms
  const gearDeadline = _nullishCoalesce(group.gear_until_ms, () => ( deadline))
  const showGroup = _tacticskit.useReadingVisible.call(void 0, deadline)
  const separateGear = _tacticskit.useReadingVisible.call(void 0, gearDeadline < deadline ? gearDeadline : 0)
  return { showGroup, showGear: gearDeadline >= deadline ? showGroup : separateGear }
}

function visibleGear(unit, showGear, t) {
  const current = showGear || _optionalChain([unit, 'access', _ => _.confirmed_fields, 'optionalAccess', _2 => _2.includes, 'call', _3 => _3("equipment")])
  const items = current ? _nullishCoalesce(unit.items, () => ( [])) : []
  const label = items.length ? items.map(item => item.name).join(" · ")
    : t(current && unit.equipment_complete ? "tactics.roster.empty" : "tactics.roster.unknown")
  return { items, label }
}

 function ArenaRow({ group, location, t, origin }

) {
  const { showGroup, showGear } = useRosterVisibility(group)
  if (!showGroup || !group.members.length) return null
  const source = (url) => origin ? new URL(url, origin).href : url
  return (
    h('span', { className: "jcc-arena-row", 'data-location': location,}
      , h('span', { className: "jcc-arena-label",}
        , t(`tactics.roster.${location}`, { count: group.members.length })
        , location === "board" && !group.complete && h('small', null, t("tactics.roster.partial"))
      )
      , h('span', { className: "jcc-arena-pieces",}
        , group.members.map((unit, index) => {
          const name = [unit.form, unit.name].filter(Boolean).join(" ")
          const { items, label } = visibleGear(unit, showGear, t)
          return (
            h('span', { className: "jcc-piece", key: `${index}-${name}`, title: `${name} · ${label}`,}
              , unit.stars && h('b', null, "★".repeat(unit.stars))
              , unit.portrait_url && h('img', { alt: "", key: unit.portrait_url,
                src: source(unit.portrait_url),
                onError: event => { event.currentTarget.style.display = "none" },} )
              , h('span', null, name)
              , !!items.length && h('span', { className: "jcc-piece-gear",}
                , items.map((item, slot) => item.url && (
                  h('img', { key: `${slot}-${item.url}`, src: source(item.url), alt: item.name,
                    onError: event => { event.currentTarget.style.display = "none" },} )
                ))
              )
            )
          )
        })
      )
    )
  )
} exports.ArenaRow = ArenaRow;

 function UnitGroup({ group, location, t, origin }

) {
  const { showGroup, showGear } = useRosterVisibility(group)
  if (!group.members.length || !showGroup) return null
  const source = (url) => origin ? new URL(url, origin).href : url
  return (
    h('div', { className: "jcc-unit-group", 'data-location': location, style: { marginTop: "12px" },}
      , h('div', { style: { display: "flex", flexWrap: "wrap", gap: "6px", alignItems: "baseline", marginBottom: "7px" },}
        , h('strong', { style: { fontSize: "13px", color: "#8ee3cf" },}
          , t(`tactics.roster.${location}`, { count: group.members.length })
        )
        , h('span', { style: { fontSize: "12px", color: "#bcc9d2" },}
          , t(location === "guide" ? "tactics.guideAge" : "tactics.roster.age", { age: group.age_seconds })
          , location === "board" && !group.complete && ` · ${t("tactics.roster.partial")}`
        )
      )
      , h('div', { style: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(172px, 100%), 1fr))", gap: "6px" },}
        , group.members.map((unit, index) => {
          const { items, label } = visibleGear(unit, showGear, t)
          return (
            h('div', { key: `${index}-${unit.name}-${_nullishCoalesce(unit.form, () => ( ""))}`, className: "jcc-unit-card",
              style: { display: "flex", gap: "9px", minWidth: 0, alignItems: "center", padding: "8px", background: "#18262e",
                border: "1px solid #3a4b54", borderRadius: "7px", overflowWrap: "anywhere" },}
              , unit.portrait_url && (
                h('img', { src: source(unit.portrait_url), width: 46, height: 46, alt: "", key: unit.portrait_url,
                  onError: event => { event.currentTarget.style.display = "none" },
                  style: { objectFit: "cover", flexShrink: 0, borderRadius: "6px", border: "1px solid #61737b" },} )
              )
              , h('div', { style: { minWidth: 0 },}
                , h('div', { style: { display: "flex", alignItems: "baseline", gap: "5px", flexWrap: "wrap", fontSize: "14px" },}
                  , h('strong', null, [unit.form, unit.name].filter(Boolean).join(" "))
                  , unit.carry && h('span', { style: { color: "#ffcf73", fontSize: "12px" },}, t("tactics.boardCarryUnit"))
                  , unit.stars && h('span', { style: { color: "#ffcf73", letterSpacing: "1px", fontSize: "12px" },}, "★".repeat(unit.stars))
                )
                , h('div', { style: { display: "flex", gap: "4px 7px", marginTop: "4px", flexWrap: "wrap", fontSize: "12px", color: "#c8d6dc" },}
                  , items.map((item, slot) => (
                    h('span', { key: `${slot}-${item.name}`, style: { display: "inline-flex", alignItems: "center", gap: "4px" },}
                      , item.url && h('img', { src: source(item.url), alt: "", width: 20, height: 20, key: item.url,
                        onError: event => { event.currentTarget.style.display = "none" }, style: { borderRadius: "4px" },} )
                      , item.name
                    )
                  ))
                  , !items.length && label
                  , _optionalChain([unit, 'access', _4 => _4.confirmed_fields, 'optionalAccess', _5 => _5.length]) && (
                    h('span', { style: { color: "#8ee3cf" },}, t("tactics.playerConfirmed", {
                      fields: unit.confirmed_fields.map(field => t(`tactics.confirmed.${field}`)).join(" · "),
                    }))
                  )
                )
              )
            )
          )
        })
      )
    )
  )
} exports.UnitGroup = UnitGroup;

 function GuideReading({ guide, t, origin }

) {
  const [row, setRow] = _pluginui.useState.call(void 0, 0)
  const fresh = _tacticskit.useReadingVisible.call(void 0, guide.until_ms)
  if (!fresh) return null
  const options = _nullishCoalesce(guide.options, () => ( []))
  const current = _nullishCoalesce(_nullishCoalesce(options.find(option => option.row === row), () => ( options[0])), () => ( guide))
  const source = (url) => origin ? new URL(url, origin).href : url
  const board = []
  for (const unit of current.members) {
    if (!unit.row || !unit.col) continue
    board.push({
      hero: [unit.form, unit.name].filter(Boolean).join(" "), carry: Boolean(unit.carry),
      row: unit.row - 1, col: unit.col - 1,
      portrait_url: unit.portrait_url ? source(unit.portrait_url) : undefined,
      items: unit.items.map(item => item.name),
      item_icons: unit.items.flatMap(item => item.url ? [{ name: item.name, url: source(item.url) }] : []),
    })
  }
  return (
    h('div', { className: "jcc-guide-reading",}
      , options.length > 0 && h('div', { style: { display: "grid", gap: "6px" },}
        , h('strong', { style: { color: "#ffda88" },}, t("tactics.guideOptions"))
        , options.map(option => {
          const carry = option.members.find(member => member.carry)
          const selected = current === option
          return (
            h('button', { key: option.row, type: "button", 'aria-pressed': selected, onClick: () => setRow(option.row),
              style: { display: "flex", gap: "6px 10px", flexWrap: "wrap", alignItems: "center", cursor: "pointer",
                padding: "8px 10px", borderRadius: "8px", textAlign: "left", color: "#ecf4f6", font: "inherit",
                border: selected ? "1px solid #70dbc1" : "1px solid #405461", background: selected ? "#1e4244" : "#14242e" },}
              , h('strong', null, t("tactics.guideRow", { row: option.row }))
              , carry && h('span', { style: { color: "#ffda88" },}, t("tactics.boardCarryUnit"), " · "  , carry.name)
              , h('span', { style: { display: "flex", flexWrap: "wrap", gap: "3px" },}
                , option.members.map((member, index) => member.portrait_url ? (
                  h('img', { key: index, src: source(member.portrait_url), alt: member.name, title: member.name, width: 27, height: 27,
                    style: { borderRadius: "4px", border: member.carry ? "1px solid #ffda88" : "1px solid transparent" },} )
                ) : h('span', { key: index,}, member.name))
              )
              , !!_optionalChain([option, 'access', _6 => _6.matching_units, 'optionalAccess', _7 => _7.length]) && h('span', { style: { color: "#8ee3cf" },}
                , t("tactics.guideMatches", { names: option.matching_units.join(" · ") })
              )
            )
          )
        })
      )
      , board.length > 0 && h(_tacticslineups.BoardGrid, { units: board, t: t, observed: true,} )
      , !!_optionalChain([guide, 'access', _8 => _8.steps, 'optionalAccess', _9 => _9.length]) && h('div', { className: "jcc-guide-steps", style: { display: "grid", gap: "5px", marginTop: "10px" },}
        , h('strong', { style: { color: "#ffda88" },}, t("tactics.guideSteps"))
        , guide.steps.map(step => (
          h('div', { key: step.step, style: { display: "flex", alignItems: "baseline", gap: "9px", background: "#14252f", padding: "6px 9px", borderRadius: "6px" },}
            , h('strong', { style: { whiteSpace: "nowrap", color: "#90e2d0" },}, step.level
              ? t("tactics.guideLevel", { level: step.level }) : t("tactics.guideStep", { step: step.step }))
            , h('span', null, step.units.join(" · "))
          )
        ))
      )
      , h(UnitGroup, { group: current, location: "guide", origin: origin, t: t,} )
    )
  )
} exports.GuideReading = GuideReading;

 function MatchRoster({ roster, t, origin }) {
  return (
    h('div', { className: "jcc-match-roster",}
      , roster.board && h(UnitGroup, { group: roster.board, location: "board", origin: origin, t: t,} )
      , roster.bench && h(UnitGroup, { group: roster.bench, location: "bench", origin: origin, t: t,} )
    )
  )
} exports.MatchRoster = MatchRoster;

return module.exports;
})();
modules["./tactics-figures"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }var _pluginui = require('@neko/plugin-ui');


var _tacticskit = require('./tactics-kit');

const chip = { padding: "6px 10px", borderRadius: "8px", fontSize: "13px", cursor: "pointer",
  background: "#192b42", color: "#e2ecfa", border: "1px solid #52617a" }
const field = { color: "#fff", background: "#192b42", border: "1px solid #7089a3",
  borderRadius: "7px", minWidth: 0, flex: "1 1 130px", padding: "8px", fontSize: "14px" }

 function FigureReading({ frame, action, api, explain }


) {
  const { t } = explain
  const [index, choose] = _pluginui.useState.call(void 0, frame.held ? Math.max(0, _nullishCoalesce(_optionalChain([frame, 'access', _ => _.positions, 'optionalAccess', _2 => _2.findIndex, 'call', _3 => _3(point => !point.confirmed)]), () => ( 0))) : -1)
  const [name, setName] = _pluginui.useState.call(void 0, "")
  const [query, setQuery] = _pluginui.useState.call(void 0, "")
  const [removing, setRemoving] = _pluginui.useState.call(void 0, false)
  const [busy, setBusy] = _pluginui.useState.call(void 0, false)
  const [now, setNow] = _pluginui.useState.call(void 0, Date.now())
  const visible = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(frame.until_ms, () => ( 0)))
  const live = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(frame.live_until_ms, () => ( 0)))
  _pluginui.useEffect.call(void 0, () => {
    if (!frame.held || !visible) return
    setNow(Date.now())
    const timer = setInterval(() => setNow(Date.now()), 500)
    return () => clearInterval(timer)
  }, [frame.held, visible])
  _pluginui.useEffect.call(void 0, () => {
    if (!frame.held && !busy) {
      choose(-1)
      setRemoving(false)
    }
  }, [frame.held, busy])
  if (frame.status === "unavailable") return h('div', { role: "status",}, t("tactics.figureUnavailable"))
  if (!visible) return null
  if (frame.status !== "ready") return h('div', { role: "status", style: { marginTop: "10px", color: "#c7d6e7", fontSize: "13px" },}
    , t("tactics.figureTitle"), " · "  , frame.status === "catalogue" ? t("tactics.figureCatalogue")
      : frame.status === "bars" ? t("tactics.figureBars") : t("tactics.figureObscured")
  )
  if (!_optionalChain([frame, 'access', _4 => _4.positions, 'optionalAccess', _5 => _5.length])) return null
  const points = frame.positions
  const current = points[index]
  const remaining = Math.max(0, Math.ceil(((_nullishCoalesce(frame.until_ms, () => ( 0))) - now) / 1000))
  const names = _nullishCoalesce(frame.names, () => ( []))
  const filtered = names.filter(item => item.toLowerCase().includes(query.trim().toLowerCase()))
  const roster = _optionalChain([explain, 'access', _6 => _6.state, 'optionalAccess', _7 => _7.roster])
  const goal = _optionalChain([explain, 'access', _8 => _8.state, 'optionalAccess', _9 => _9.target_lineup, 'optionalAccess', _10 => _10.lineup])
  const quick = [...new Set([
    ...[_optionalChain([roster, 'optionalAccess', _11 => _11.board]), _optionalChain([roster, 'optionalAccess', _12 => _12.bench])].flatMap(group => group && group.until_ms > Date.now()
      ? group.members.map(unit => unit.name) : []),
    ...(_nullishCoalesce(_optionalChain([goal, 'optionalAccess', _13 => _13.carries, 'access', _14 => _14.map, 'call', _15 => _15(carry => carry.hero)]), () => ( []))),
    ...(_nullishCoalesce(frame.learned, () => ( []))),
    ...(_nullishCoalesce(_optionalChain([goal, 'optionalAccess', _16 => _16.units, 'access', _17 => _17.map, 'call', _18 => _18(unit => names.includes(unit) ? unit : _nullishCoalesce(unit.split(" ").at(-1), () => ( "")))]), () => ( []))),
  ])].filter(item => names.includes(item)).slice(0, 12)

  async function edit(operation) {
    if (!api || busy) return false
    setBusy(true)
    try {
      await api.call("tactics_figure_edit", { token: frame.token, operation, ...(operation === "forget" ? { name } : {}) })
      await api.refresh()
      explain.onResult()
      return true
    } catch (problem) {
      explain.onError(problem instanceof Error ? problem : new Error(String(problem)))
      return false
    } finally {
      setBusy(false)
    }
  }
  function pick(value) {
    setRemoving(false)
    setName(value)
    setQuery("")
  }
  async function select(i) {
    if (!frame.held && !await edit("hold")) return
    choose(i)
    pick(_nullishCoalesce(_nullishCoalesce(points[i].confirmed, () => ( points[i].name)), () => ( "")))
  }
  function nextUnmarked() {
    const next = points.findIndex((p, i) => i > index && !p.confirmed && !p.name)
    const first = points.findIndex((p, i) => i !== index && !p.confirmed && !p.name)
    choose(next >= 0 ? next : first)
    pick("")
    explain.onResult()
  }
  return (
    h('div', { className: "jcc-figures", style: { marginTop: "12px", padding: "12px", background: "#0b1728cc",
      border: "1px solid #91ded338", borderRadius: "12px", fontSize: "13px", color: "#e5edf8", minWidth: 0 },}
      , h('div', { style: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px", flexWrap: "wrap" },}
        , h('strong', { style: { color: "#97eddd" },}, t("tactics.figureTitle"), " · "  , frame.round)
        , h('span', { style: { color: "#9cdecf" },}, t("tactics.figureCount", { count: _nullishCoalesce(frame.known, () => ( 0)) }))
        , frame.held && h('button', { type: "button", disabled: busy, style: { ...chip, color: "#a1fadd" },
          onClick: () => edit("release"),}, t("tactics.figureResume"))
      )
      , h('div', { style: { margin: "6px 0 9px", lineHeight: 1.5, color: frame.held || !live ? "#ffda92" : "#c0cfe3" },}
        , frame.held ? t("tactics.figureHeld", { seconds: remaining }) : live ? t("tactics.figureHint") : t("tactics.figureFrozen")
      )
      , h('div', { style: { display: "flex", flexWrap: "wrap", gap: "6px" },}
        , points.map((point, i) => (
          h('button', { type: "button", key: i, 'aria-pressed': index === i ? "true" : "false", disabled: !action || !api || busy,
            title: t("tactics.figurePosition", { x: point.x, y: point.y }), onClick: () => select(i),
            style: { ...chip, background: index === i ? "#255564" : "#192b42",
              color: point.confirmed ? "#a1fadd" : point.name ? "#ffdc98" : "#d0daec",
              border: index === i ? "1px solid #70efcf" : "1px solid #52617a" },}
            , i + 1, " · "  , point.confirmed ? "✓ " + point.confirmed
              : point.name ? t("tactics.figureMaybe", { name: point.name }) : t("tactics.figureUnknown")
          )
        ))
      )
      , current && action && frame.held && h('div', { style: { marginTop: "12px", display: "flex", gap: "16px",
        flexWrap: "wrap", alignItems: "center" },}
        , h('div', { role: "group", 'aria-label': t("tactics.figureMap"), style: { position: "relative", flex: "1 1 296px",
          minWidth: 0, maxWidth: "416px", aspectRatio: "16 / 9", overflow: "hidden", borderRadius: "9px",
          background: "repeating-linear-gradient(0deg,#a3dbff12 0 1px,transparent 1px 20%),repeating-linear-gradient(90deg,#a3dbff12 0 1px,transparent 1px 12.5%),radial-gradient(ellipse at 50% 50%,#214356,#112035)" },}
          , points.map((p, i) => h('button', { type: "button", key: i, onClick: () => select(i), disabled: busy,
            'aria-pressed': index === i ? "true" : "false", 'aria-label': `${i + 1} · ${t("tactics.figurePosition", { x: p.x, y: p.y })}`,
            style: { position: "absolute", left: `${p.x}%`, top: `${p.y}%`, padding: 0, cursor: "pointer",
            transform: "translate(-50%, -50%)", background: index === i ? "#82f1ce" : p.confirmed ? "#20685f" : p.name ? "#805a27" : "#425670",
            color: index === i ? "#132b31" : "#edf4ff", zIndex: index === i ? 2 : 1, fontWeight: 700,
            width: "23px", lineHeight: "21px", border: "1px solid #98bfce99", borderRadius: "50%",
            fontSize: "13px", textAlign: "center" },}, i + 1))
        )
        , h('div', { style: { flex: "2 1 280px", minWidth: 0, display: "grid", gap: "10px" },}
          , h('strong', { style: { color: "#c9e8f6" },}, index + 1, " · "  , t("tactics.figurePosition", { x: current.x, y: current.y }))
          , quick.length > 0 && h('div', { style: { display: "flex", alignItems: "center", flexWrap: "wrap", gap: "6px" },}
            , h('span', { style: { color: "#adc2d7" },}, t("tactics.figureQuick"))
            , quick.map(item => h('button', { key: item, type: "button", disabled: busy, onClick: () => pick(item),
              style: { ...chip, color: name === item ? "#9fffe3" : "#d4dff0" },}, item))
          )
          , h('div', { style: { display: "flex", flexWrap: "wrap", gap: "7px" },}
            , h('input', { type: "search", value: query, style: field, autoComplete: "off", disabled: busy,
              'aria-label': t("tactics.figureFind"), placeholder: t("tactics.figureFind"),
              onInput: event => {
                const text = event.currentTarget.value
                setQuery(text)
                setRemoving(false)
                const hits = names.filter(item => item.toLowerCase().includes(text.trim().toLowerCase()))
                setName(hits.length === 1 ? hits[0] : "")
              },} )
            , h('select', { 'aria-label': t("tactics.figurePick"), value: name || "__empty__", disabled: busy || !filtered.length,
              onChange: event => pick(names.includes(event.currentTarget.value) ? event.currentTarget.value : ""), style: field,}
              , h('option', { value: "__empty__", selected: !name,}, filtered.length ? t("tactics.figurePick") : t("tactics.figureNoResults"))
              , filtered.map(item => h('option', { key: item, value: item, selected: item === name,}, item))
            )
          )
          , name && !removing && h('div', { style: { display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" },}
            , !busy && h(_pluginui.ActionButton, { action: action, values: { token: frame.token, index, name },
              onResult: nextUnmarked, onError: explain.onError,}
              , t("tactics.figureConfirm")
            )
            , _optionalChain([frame, 'access', _19 => _19.learned, 'optionalAccess', _20 => _20.includes, 'call', _21 => _21(name)]) && h('button', { type: "button", style: { ...chip, color: "#ffd2a4" }, disabled: busy,
              onClick: () => setRemoving(true),}, t("tactics.figureForget", { name }))
          )
          , removing && h('div', { style: { display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" },}
            , h('span', { style: { color: "#ffd2a4" },}, t("tactics.figureForgetAsk", { name }))
            , h('button', { type: "button", style: chip, disabled: busy, onClick: () => setRemoving(false),}, t("tactics.figureCancel"))
            , h('button', { type: "button", style: { ...chip, color: "#ffc09e" }, disabled: busy, onClick: async () => {
              if (await edit("forget")) pick("")
            },}, t("tactics.figureForgetYes"))
          )
        )
      )
    )
  )
} exports.FigureReading = FigureReading;

return module.exports;
})();
modules["./tactics-augments"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }var _tacticskit = require('./tactics-kit');


 function AugmentReading({ panel, t, origin }

) {
  if (!_tacticskit.useReadingVisible.call(void 0, panel.until_ms)) return null
  const rules = panel.rules
  const labels = ["tactics.hexLeft", "tactics.hexMiddle", "tactics.hexRight"]
  return (
    h('section', { className: "jcc-live-augments", 'aria-label': t("tactics.hexHeading"),}
      , h('div', { style: { display: "flex", flexWrap: "wrap", alignItems: "baseline", gap: "6px 14px", marginBottom: "10px" },}
        , h('strong', { style: { color: "#ffda88", fontSize: "15px" },}, t("tactics.hexHeading"))
        , h('span', { style: { color: "#cbdae1" },}, t(panel.cards.length === 3 ? "tactics.hexVerified" : "tactics.hexPartial"))
      )
      , h('div', { style: { display: "grid", gap: "9px", gridTemplateColumns: "repeat(auto-fit, minmax(min(240px, 100%), 1fr))" },}
        , labels.map((label, index) => {
          const card = panel.cards.find(item => item.slot === index + 1)
          const picked = card && card.name === rules.option
          const detail = _optionalChain([rules, 'access', _ => _.comparison, 'optionalAccess', _2 => _2.find, 'call', _3 => _3(item => item.name === _optionalChain([card, 'optionalAccess', _4 => _4.name]))])
          return (
            h('div', { key: label, 'data-slot': index + 1, style: { borderRadius: "9px", padding: "11px 13px", minWidth: 0,
              border: picked ? "1px solid #70d9c1" : "1px solid #455461", background: picked ? "#183c3f" : "#14242e" },}
              , h('div', { style: { display: "flex", justifyContent: "space-between", gap: "8px", color: "#b7cbd5", fontSize: "12px" },}
                , h('span', null, t(label), card && " · " + card.rarity)
                , picked && h('strong', { style: { color: "#8befd5" },}, t("tactics.hexPreferred"))
              )
              , card ? h(Fragment, null
                , h('div', { style: { display: "flex", alignItems: "center", gap: "10px", margin: "8px 0" },}
                  , card.image_url && h('img', { width: 42, height: 42, alt: "", key: card.image_url,
                    src: origin ? new URL(card.image_url, origin).href : card.image_url,
                    onError: event => { event.currentTarget.style.display = "none" },} )
                  , h('strong', { style: { fontSize: "16px", lineHeight: 1.35 },}, card.name)
                )
                , h('div', { style: { color: "#dae6ec" },}, _nullishCoalesce(card.effect, () => ( t("tactics.hexUnknownEffect"))))
                , !!_optionalChain([detail, 'optionalAccess', _5 => _5.notes, 'access', _6 => _6.length]) && h('div', { style: { marginTop: "8px", color: "#93dacd" },}, detail.notes[0])
              ) : h('div', { style: { color: "#bdcbd4", marginTop: "9px" },}, t("tactics.hexMissing"))
            )
          )
        })
      )
      , h('div', { style: { marginTop: "9px", color: "#b9e4df" },}, rules.reason || rules.next || rules.question)
    )
  )
} exports.AugmentReading = AugmentReading;

return module.exports;
})();
modules["./tactics-shop-feedback"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }var _pluginui = require('@neko/plugin-ui');





 function shopReportText(report, t) {
  const names = report.picks.map(pick => {
    const name = [pick.form, pick.name].filter(Boolean).join(" ")
    const count = pick.count > 1 ? ` ×${pick.count}` : ""
    const prices = pick.prices
    const cost = _optionalChain([prices, 'optionalAccess', _ => _.length]) === pick.count && prices.every(price => price != null)
      ? t("tactics.shopPrice", { price: prices.reduce((sum, price) => sum + (_nullishCoalesce(price, () => ( 0))), 0) })
      : t("tactics.planSkip.price")
    return `${name}${count} (${cost})`
  }).join(" · ")
  const action = report.status === "bought" ? t("tactics.shopBought", { names }) : t("tactics.shopSkipped")
  if (!report.outcome) return action
  return action + "  ·  " + t(report.outcome === "still_losing" ? "tactics.shopLosing" : "tactics.shopStable")
} exports.shopReportText = shopReportText;

 function toggleShopSlot(selected, slot) {
  return selected.includes(slot) ? selected.filter(index => index !== slot) : [...selected, slot].sort((a, b) => a - b)
} exports.toggleShopSlot = toggleShopSlot;

const shopInputFields = [
  { key: "gold", label: "tactics.shopGoldNow", limit: 999 },
  { key: "reserve_gold", label: "tactics.shopReserve", limit: 999 },
  { key: "bench_slots", label: "tactics.shopBenchSlots", limit: 12 },
]

 function ShopFacts({ action, token, explain, inputs, balanceOnly = false }

) {
  const { t, onResult, onError } = explain
  const [draft, setDraft] = _pluginui.useState({})
  const fields = balanceOnly ? shopInputFields.slice(0, 1) : shopInputFields
  const values = {}
  let valid = true
  for (const { key, limit } of fields) {
    const text = draft[key]
    if (!text) continue
    const number = Number(text)
    if (number > limit) valid = false
    else if (number !== inputs[key]) values[key] = number
  }
  return (
    h('div', { className: "jcc-shop-edit jcc-shop-inputs" ,}
      , fields.map(({ key, label, limit }) => (
        h('label', { key: key,}, t(label)
          , h('input', { type: "text", inputMode: "numeric", maxLength: String(limit).length,
            value: _nullishCoalesce(draft[key], () => ( (inputs[key] == null ? "" : String(inputs[key])))),
            'aria-invalid': draft[key] != null && Number(draft[key]) > limit ? "true" : undefined,
            placeholder: "—", onInput: event => setDraft({
              ...draft, [key]: event.currentTarget.value.replace(/\D/g, ""),
            }),} )
        )
      ))
      , valid && Object.keys(values).length > 0
        ? h(_pluginui.ActionButton, { action: action, values: { token, status: balanceOnly ? "balance" : "inputs", ...values },
          onResult: () => { setDraft({}); onResult() },
          onError: onError,}, t(balanceOnly ? "tactics.shopSaveGold" : "tactics.shopRecalculate"))
        : h(_pluginui.Button, { disabled: true,}, t(balanceOnly ? "tactics.shopSaveGold" : "tactics.shopRecalculate"))
    )
  )
} exports.ShopFacts = ShopFacts;

 function ShopReport({ feedback, action, explain, hasPlan }

) {
  const { t, onError, onResult, state } = explain
  const [editing, setEditing] = _pluginui.useState.call(void 0, false)
  const initial = _nullishCoalesce(feedback.selected, () => ( []))
  const [selected, setSelected] = _pluginui.useState.call(void 0, initial)
  const { token, outcome, status } = feedback
  const bought = status === "bought"
  const currentGold = _optionalChain([state, 'optionalAccess', _2 => _2.facts, 'optionalAccess', _3 => _3.gold])
  const canBalance = feedback.can_balance && (editing || currentGold == null)
  const submit = (status, label) => action && (
    h(_pluginui.ActionButton, { action: action, values: { token, status }, tone: "default", onResult: onResult, onError: onError,}, t(label))
  )
  return (
    h('div', { className: "jcc-shop-report",}
      , h(_pluginui.Inline, { wrap: true, gap: 10, align: "center",}
        , h('strong', { role: "status",}, feedback.round, "　", shopReportText(feedback, t))
        , action && h('button', { type: "button", className: "neko-button", 'data-tone': "default",
          onClick: () => { setSelected(initial); setEditing(!editing) }, 'aria-expanded': editing ? "true" : "false",}
          , t(editing ? "tactics.shopClose" : "tactics.shopEdit")
        )
      )
      , action && editing && _optionalChain([feedback, 'access', _4 => _4.offers, 'optionalAccess', _5 => _5.length]) > 0 && (
        h('div', { className: "jcc-shop-corrections", role: "group", 'aria-label': t("tactics.shopCorrectCards"),}
          , h('span', null, t("tactics.shopCorrectCards"))
          , h('div', { className: "jcc-shop-correction-cards",}
            , feedback.offers.map((card, index) => (
              h('button', { key: index, type: "button", className: "jcc-shop-chip",
                'aria-pressed': selected.includes(index) ? "true" : "false",
                onClick: () => setSelected(toggleShopSlot(selected, index)),}
                , [card.form, card.name].filter(Boolean).join(" ")
                , h('span', null, card.cost == null ? "—" : t("tactics.shopPrice", { price: card.cost }))
              )
            ))
          )
          , selected.join() === initial.join()
            ? h(_pluginui.Button, { disabled: true,}, t("tactics.shopSaveCorrection"))
            : h(_pluginui.ActionButton, { action: action, values: { token, status: selected.length ? "bought" : "skipped", slots: selected },
              onResult: onResult, onError: onError,}, t("tactics.shopSaveCorrection"))
        )
      )
      , action && canBalance && (
        h(ShopFacts, { action: action, token: token, explain: explain, balanceOnly: true,
          inputs: { gold: typeof currentGold === "number" ? currentGold : undefined },} )
      )
      , action && (!outcome || editing) && (
        h(_pluginui.Inline, { wrap: true, gap: 8, align: "center",}
          , h('span', null, t("tactics.shopBattle", { round: feedback.round }))
          , outcome !== "stabilized" && submit("stabilized", "tactics.shopStable")
          , outcome !== "still_losing" && submit("still_losing", "tactics.shopLosing")
          , outcome && submit("pending", "tactics.shopUnknown")
        )
      )
      , !hasPlan && h('span', { className: "jcc-shop-hint",}, t(outcome === "still_losing" ? "tactics.shopPrioritize"
        : outcome === "stabilized" ? "tactics.shopResume" : bought
          ? currentGold == null ? "tactics.shopRecheck" : "tactics.shopRecheckStars"
          : "tactics.shopWait"))
    )
  )
} exports.ShopReport = ShopReport;

return module.exports;
})();
modules["./tactics-shop"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }var _pluginui = require('@neko/plugin-ui');
var _tacticskit = require('./tactics-kit');
var _tacticsshopfeedback = require('./tactics-shop-feedback');





 function orderTitle(plan, t) {
  if (plan.gold == null) return t("tactics.planGold")
  const first = plan.buys[0]
  if (!first) return t("tactics.shopHold")
  const name = [first.form, first.name].filter(Boolean).join(" ")
  if (first.stars === 1) return t("tactics.shopFill", { name })
  return t(first.available > first.count && first.count === 1 ? "tactics.shopCheaper" : "tactics.shopFirst",
    { name, count: first.count, price: first.cost, stars: first.stars })
} exports.orderTitle = orderTitle;

function shopOffers(plan) {
  return [...plan.buys, ...plan.deferred].flatMap((row, order) => {
    const pick = "reason" in row ? null : row
    const slots = _nullishCoalesce(row.slots, () => ( []))
    const selected = _nullishCoalesce(_optionalChain([pick, 'optionalAccess', _ => _.buy_slots]), () => ( (pick ? slots.filter(([, price]) => price != null)
      .sort(([a, left], [b, right]) => (_nullishCoalesce(left, () => ( Infinity))) - (_nullishCoalesce(right, () => ( Infinity))) || a - b)
      .slice(0, pick.count).map(([position]) => position) : [])))
    return slots.map(([position, price]) => ({
      position, price, row, pick: selected.includes(position) ? pick : null, order,
    }))
  }).sort((left, right) => left.position - right.position)
}

function ShopRow({ offers, t, origin, selected, onPick }


) {
  const CardElement = onPick ? "button" : "div"
  const reporting = selected.length > 0
  return (
    h('div', { className: "jcc-shop-order", role: "group", 'aria-label': t("tactics.shopCandidates"),}
      , offers.map(({ position, row, price, pick: recommended, order }) => {
        const pick = reporting ? null : recommended
        const name = [row.form, row.name].filter(Boolean).join(" ")
        let note = ""
        if (price == null) note = t("tactics.planSkip.price")
        else if (pick) note = pick.stars > 1 ? t("tactics.planStar", { stars: pick.stars }) : t("tactics.planMissing")
        else if (!reporting && "reason" in row && row.reason !== "other" && row.reason !== "gold") {
          note = t(`tactics.planSkip.${row.reason}`, { short: _nullishCoalesce(row.short, () => ( 0)) })
        } else if (!reporting && !("reason" in row)) note = t("tactics.shopExtra")
        return (
          h(CardElement, { className: pick ? "jcc-offer jcc-shop-pick" : "jcc-offer", key: position,
            'data-priority': pick ? order === 0 ? "first" : "next" : "hold",
            ...(onPick ? { type: "button", "aria-pressed": String(selected.includes(position)), onClick: () => onPick(position) } : {}),}
            , h('span', { className: "jcc-offer-art",}
              , row.portrait_url && h('img', { key: row.portrait_url, alt: "", width: 88, height: 88,
                src: origin ? new URL(row.portrait_url, origin).href : row.portrait_url,
                onError: event => { event.currentTarget.style.display = "none" },} )
              , pick && h('small', null, t(order === 0 ? "tactics.shopPriority" : "tactics.shopThen"))
              , selected.includes(position) && h('small', { className: "jcc-offer-mark",}, t("tactics.shopSelected"))
            )
            , h('span', { className: "jcc-offer-label",}, h('strong', null, name)
              , h('b', null, price == null ? "—" : t("tactics.shopPrice", { price }))
            )
            , note && h('span', { className: "jcc-offer-note",}, note)
            , pick && h('span', { className: "jcc-offer-step",}, t("tactics.planStep", { prices: pick.prices.join(" + "), left: pick.remaining }))
          )
        )
      })
    )
  )
}

function SelectedPurchase({ cards, plan, t }) {
  const counts = new Map()
  let cost = 0
  for (const { row, price } of cards) {
    const name = [row.form, row.name].filter(Boolean).join(" ")
    counts.set(name, (_nullishCoalesce(counts.get(name), () => ( 0))) + 1)
    cost = price == null || cost == null ? null : cost + price
  }
  const names = [...counts].map(([name, count]) => count > 1 ? `${name} ×${count}` : name).join(" · ")
  const left = plan.gold != null && cost != null ? plan.gold - cost : null
  let balance = t("tactics.shopPriceUnclear")
  if (cost != null) {
    balance = left == null || left < 0
      ? t("tactics.shopCheckBalance", { cost })
      : t("tactics.shopSelectedPrimary", { cost, left })
  }
  return (
    h('div', { className: "jcc-shop-selected-call", 'aria-live': "polite",}
      , h('h2', null, t("tactics.shopSelectedTitle", { names }))
      , h('strong', null, balance)
      , left != null && left >= 0 && left < plan.floor && h('span', null, t("tactics.shopFloor", { gold: plan.floor }))
      , h('span', null, t("tactics.shopTellYui"))
    )
  )
}

function BuyOrder({ state, action, explain, origin, plan }) {
  const { t, onResult, onError } = explain
  const { shop_token: token, shop_feedback: feedback } = state
  const [selected, setSelected] = _pluginui.useState([])
  const first = plan.buys[0]
  const changingPace = _optionalChain([feedback, 'optionalAccess', _2 => _2.outcome]) === "still_losing" && plan.deferred.some(row => row.reason === "pressure")
  const offers = shopOffers(plan)
  const canReport = Boolean(action && token)
  return (
    h(Fragment, null
      , selected.length > 0 && h(SelectedPurchase, { cards: offers.filter(offer => selected.includes(offer.position)),
        plan: plan, t: t,} )
      , h(ShopRow, { offers: offers, t: t, origin: origin, selected: selected,
        onPick: canReport ? slot => setSelected(_tacticsshopfeedback.toggleShopSlot.call(void 0, selected, slot)) : undefined,} )
      , canReport && h('div', { className: "jcc-shop-prompt", 'aria-live': "polite",}
        , selected.length ? t("tactics.shopSelectedCount", { count: selected.length }) : t("tactics.shopTapCards")
      )
      , h('div', { className: "jcc-shop-actions",}
        , action && token && h(Fragment, null
          , (first || selected.length > 0) && h(_pluginui.ActionButton, { action: action,
            values: { token, status: "bought", ...(selected.length ? { slots: selected } : {}) },
            tone: "primary", onResult: onResult, onError: onError,}
            , t(selected.length ? "tactics.shopRecordSelection" : "tactics.shopFeedback.bought")
          )
          , h(_pluginui.ActionButton, { action: action, values: { token, status: "skipped" }, tone: "default", onResult: onResult, onError: onError,}
            , t("tactics.shopTellYuiSkip")
          )
        )
        , h(_tacticskit.Explain, { details: explain, topic: "shop",} )
      )
      , h('details', { className: "jcc-shop-plan-details", open: selected.length === 0,}
        , h('summary', null, t("tactics.shopFullPlan"))
        , h('div', { className: "jcc-shop-call",}
          , h('h2', null, orderTitle(plan, t))
          , plan.gold != null && h('strong', null, t("tactics.planBalance", {
            gold: plan.gold, cost: plan.spend, left: plan.remaining, floor: plan.floor,
          }))
        )
        , h('div', { className: "jcc-shop-why",}
          , changingPace ? t("tactics.shopPressure", { round: _optionalChain([feedback, 'optionalAccess', _3 => _3.round]) }) : first && t(first.stars > 1
            ? first.on_board ? "tactics.shopField" : "tactics.shopMerge"
            : first.carry ? "tactics.shopCarry" : "tactics.shopTarget", { count: first.count })
          , plan.check_slots > 0 && h('strong', null, t("tactics.planSpace", { count: plan.check_slots }))
        )
      )
    )
  )
}

 function PurchasePlan({ state, action, explain, origin }) {
  const { t } = explain
  const { shop_plan: plan, shop_token: token, shop_feedback: feedback, shop_inputs: inputs } = state
  const fresh = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(_nullishCoalesce(state.shop_input_until_ms, () => ( _optionalChain([plan, 'optionalAccess', _4 => _4.until_ms]))), () => ( 0)))
  const active = fresh && plan
  const edit = fresh && action && token && inputs
  if (!active && !feedback && !edit) return null
  const known = active && [...plan.buys, ...plan.deferred].reduce((sum, row) => sum + (_nullishCoalesce(_optionalChain([row, 'access', _5 => _5.slots, 'optionalAccess', _6 => _6.length]), () => ( 0))), 0)
  return (
    h('section', { className: "jcc-shop-plan", 'aria-label': t("tactics.planTitle"),
      style: { marginTop: "14px", color: "#eef3fc", fontSize: "14px", lineHeight: 1.55, overflowWrap: "anywhere" },}
      , h('header', { className: "jcc-shop-head",}
        , h('div', { className: "jcc-shop-byline",}
          , h('i', { 'aria-hidden': "true",} )
          , h('strong', null, _nullishCoalesce(state.role, () => ( "Yui")))
          , h('span', null, t(active || edit ? "tactics.planTitle" : "tactics.shopFeedback"))
        )
        , (active || edit) && state.shop_source && h('span', { className: "jcc-shop-source",}
          , t(state.shop_source === "screen" ? "tactics.shopScreen" : "tactics.shopSpoken")
          , known && known < 5 ? ` · ${t("tactics.shopPartial", { count: known })}` : ""
        )
      )
      , active && h(BuyOrder, { key: _nullishCoalesce(state.shop_row_key, () => ( "read")), state: state, plan: active, action: action, explain: explain, origin: origin,} )
      , edit && h('details', { className: "jcc-shop-facts", open: inputs.gold == null || undefined,}
        , h('summary', null, t(inputs.gold == null ? "tactics.planGold" : "tactics.shopEditInputs"))
        , h(_tacticsshopfeedback.ShopFacts, { key: state.shop_row_key, action: action, token: token, explain: explain, inputs: inputs,} )
      )
      , feedback && h(_tacticsshopfeedback.ShopReport, { key: feedback.token, feedback: feedback, action: action, explain: explain, hasPlan: !!active,} )
    )
  )
} exports.PurchasePlan = PurchasePlan;

 function TargetMembers({ progress, t }) {
  if (!progress.has_records) return null
  return (
    h('div', { className: "jcc-target-members", style: { display: "flex", flexWrap: "wrap", gap: "5px 18px", marginTop: "11px",
      fontSize: "13px", lineHeight: 1.6, overflowWrap: "anywhere" },}
      , (["board", "bench", "reported", "pending"] ).map(area => progress[area].length > 0 && (
        h('div', { key: area,}, h('strong', { style: { color: area === "pending" ? "#ffdb92" : "#8ee3cf" },}, t(`tactics.planArea.${area}`))
          , "　", progress[area].join(" · ")
        )
      ))
      , !!_optionalChain([progress, 'access', _7 => _7.gaps, 'optionalAccess', _8 => _8.length]) && h('div', { style: { flexBasis: "100%" },}
        , h('strong', { style: { color: "#8ee3cf" },}, t("tactics.planGaps")), "　"
        , progress.gaps.map(gap => t("tactics.planGap", { name: gap.name, count: gap.count, stars: gap.stars })).join(" · ")
      )
    )
  )
} exports.TargetMembers = TargetMembers;

return module.exports;
})();
modules["./tactics-next"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }var _pluginui = require('@neko/plugin-ui');
var _tacticskit = require('./tactics-kit');


 function NextMove({ state, explain, equipment, onEquipment, onLineup, origin }


) {
  const { t, onResult, onError } = explain
  const lineup = _optionalChain([state, 'access', _ => _.target_lineup, 'optionalAccess', _2 => _2.lineup])
  const progress = state.target_progress
  const carry = _optionalChain([lineup, 'optionalAccess', _3 => _3.carries, 'access', _4 => _4[0]])
  const carryName = carry && [carry.form, carry.hero].filter(Boolean).join(" ")
  const artwork = _optionalChain([lineup, 'optionalAccess', _5 => _5.board, 'optionalAccess', _6 => _6.find, 'call', _7 => _7(unit => unit.carry && unit.hero === carryName)])
  const board = _optionalChain([state, 'access', _8 => _8.roster, 'optionalAccess', _9 => _9.board])
  const boardVisible = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(_optionalChain([board, 'optionalAccess', _10 => _10.until_ms]), () => ( 0)))
  const gearVisible = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(_nullishCoalesce(_optionalChain([board, 'optionalAccess', _11 => _11.gear_until_ms]), () => ( _optionalChain([board, 'optionalAccess', _12 => _12.until_ms]))), () => ( 0)))
  if (!lineup || !progress || !carry || !state.shop_feedback || state.shop_feedback.round !== _optionalChain([state, 'access', _13 => _13.facts, 'optionalAccess', _14 => _14.round])) return null

  const matches = boardVisible ? _nullishCoalesce(_optionalChain([board, 'optionalAccess', _15 => _15.members, 'access', _16 => _16.filter, 'call', _17 => _17(unit =>
    unit.name === carry.hero && (!carry.form || !unit.form || unit.form === carry.form))]), () => ( [])) : []
  const actual = matches.length === 1 && (!carry.form || matches[0].form === carry.form) ? matches[0] : undefined
  const worn = actual && (gearVisible || _optionalChain([actual, 'access', _18 => _18.confirmed_fields, 'optionalAccess', _19 => _19.includes, 'call', _20 => _20("equipment")])) ? actual.items : []
  const checked = new Set(state.shop_feedback.picks.map(pick => [pick.form, pick.name].filter(Boolean).join(" ")))
  const pending = progress.pending.filter(name => !checked.has(name))
  const source = (url) => origin ? new URL(url, origin).href : url
  return (
    h('section', { className: "jcc-next-move", 'aria-label': t("tactics.nextMove"),}
      , _optionalChain([artwork, 'optionalAccess', _21 => _21.portrait_url]) && h('img', { className: "jcc-next-portrait", src: source(artwork.portrait_url), width: 54, height: 54, alt: "",
        onError: event => { event.currentTarget.hidden = true },} )
      , h('div', { className: "jcc-next-carry",}
        , h('strong', null, t("tactics.nextCarry", { name: carryName }))
        , h('div', { className: "jcc-next-items",}
          , h('span', null, t("tactics.nextGuideItems"))
          , carry.items.slice(0, 3).map(item => {
            const icon = _optionalChain([artwork, 'optionalAccess', _22 => _22.item_icons, 'optionalAccess', _23 => _23.find, 'call', _24 => _24(icon => icon.name === item)])
            return h('span', { className: "jcc-next-item", key: item,}
              , icon && h('img', { src: source(icon.url), width: 22, height: 22, alt: "",
                onError: event => { event.currentTarget.hidden = true },} ), item
            )
          })
        )
        , h('div', { className: "jcc-next-worn",}
          , worn.length ? t("tactics.nextWorn", { names: worn.map(item => item.name).join(" · ") })
            : t(matches.length > 1 ? "tactics.gearMultiple"
              : _optionalChain([actual, 'optionalAccess', _25 => _25.equipment_complete]) && gearVisible ? "tactics.gearEmpty" : "tactics.gearUnknown")
          , !!worn.length && !_optionalChain([actual, 'optionalAccess', _26 => _26.equipment_complete]) && h('span', null, " · "  , t("tactics.gearPartial"))
        )
      )
      , h('div', { className: "jcc-next-actions",}
        , equipment && h(_pluginui.ActionButton, { action: equipment, tone: "default",
          values: { champion: carry.hero, form: _nullishCoalesce(carry.form, () => ( "")), options: carry.items.slice(0, 3) },
          onResult: () => { onResult(); onEquipment() }, onError: onError,}, t("tactics.nextCompare"))
        , h(_pluginui.Button, { tone: "default", onClick: onLineup,}, t("tactics.nextLineup"))
        , pending.length > 0 && h('small', null, t("tactics.nextPending", { names: pending.slice(0, 2).join(" · ") }))
      )
    )
  )
} exports.NextMove = NextMove;

return module.exports;
})();
modules["./tactics"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }var _pluginui = require('@neko/plugin-ui');

var _tacticstypes = require('./tactics-types');

var _tacticskit = require('./tactics-kit');
var _tacticslibrary = require('./tactics-library');
var _tacticslineups = require('./tactics-lineups');
var _tacticsadvisor = require('./tactics-advisor');
var _tacticsshop = require('./tactics-shop');
var _tacticsshopfeedback = require('./tactics-shop-feedback');
var _tacticsnext = require('./tactics-next');
var _tacticsaugments = require('./tactics-augments');
var _tacticsroster = require('./tactics-roster');
var _tacticsfigures = require('./tactics-figures');

function ShopReading({ state, t }) {
  const fresh = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(state.shop_until_ms, () => ( 0)))
  const names = _optionalChain([state, 'access', _ => _.local_board, 'optionalAccess', _2 => _2.shop])
  const prices = _optionalChain([state, 'access', _3 => _3.local_board, 'optionalAccess', _4 => _4.shop_prices])
  if (!fresh || !_optionalChain([names, 'optionalAccess', _5 => _5.length]) || state.shop_feedback || state.shop_plan) return null
  return (
    h('div', { className: "jcc-shop-reading", style: { margin: "8px 0" },}
      , h('strong', { style: { color: "#88dfcd" },}, t("tactics.shopCandidates"))
      , h('div', { style: { display: "flex", gap: "6px", flexWrap: "wrap", marginTop: "4px" },}
        , names.map((name, index) => {
          const price = _optionalChain([prices, 'optionalAccess', _6 => _6[index]])
          return (
            h('span', { key: index, style: { background: "#16232b", padding: "3px 8px", borderRadius: "5px" },}
              , name, h('strong', { style: { color: "#ffdb91", marginLeft: "6px" },}, price == null
                ? t("tactics.planSkip.price") : t("tactics.shopPrice", { price }))
            )
          )
        })
      )
      , _optionalChain([state, 'access', _7 => _7.shop_upgrades, 'optionalAccess', _8 => _8.map, 'call', _9 => _9((offer, index) => {
        const label = [offer.form, offer.name].filter(Boolean).join(" ")
        const balance = offer.remaining < 0
          ? t("tactics.shopShort", { gold: -offer.remaining })
          : t("tactics.shopLeft", { gold: offer.remaining })
        return (
          h('div', { className: "jcc-shop-upgrade", key: index, style: { marginTop: "6px" },}
            , t("tactics.shopUpgrade", { name: label, count: offer.count, stars: offer.stars, cost: offer.cost })
            , h('strong', { style: { color: offer.remaining >= offer.floor ? "#88dfcd" : "#ffdb91" },}, " · "  , balance)
            , offer.remaining >= 0 && offer.remaining < offer.floor && h('span', null, " · "  , t("tactics.shopFloor", { gold: offer.floor }))
          )
        )
      })])
    )
  )
}

function RecipeOptions({ state, t }) {
  const fresh = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(state.recipes_until_ms, () => ( 0)))
  const recipes = state.possible_recipes
  if (!_optionalChain([recipes, 'optionalAccess', _10 => _10.length]) || !fresh) return null
  return (
    h('div', { className: "jcc-recipe-options", style: { marginTop: "8px", padding: "8px 10px", borderRadius: "6px", background: "#14262e" },}
      , h('strong', { style: { color: "#88dfcd" },}, t("tactics.recipeOptions"))
      , recipes.map(({ item, recipe }) => (
        h('div', { key: item,}, recipe.join(" + "), " → "  , h('strong', { style: { color: "#ffdb91" },}, item))
      ))
      , recipes.length > 1 && h('small', null, t("tactics.sharedParts"))
    )
  )
}

function LocalReading({ reading, state, t, origin }

) {
  const visible = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(_nullishCoalesce(state.worn_until_ms, () => ( state.recipes_until_ms)), () => ( 0)))
  const numbers = (["round", "gold", "health"] )
    .filter(key => reading[key] != null)
    .map(key => `${t(`tactics.metricLabel.${key}`)} ${reading[key]}`)
  const hasPlan = state.shop_plan || state.shop_feedback
  if (reading.status === "unclear" && state.shop_source === "player") return null
  if (hasPlan && reading.status === "read" && !_optionalChain([reading, 'access', _11 => _11.item_bar, 'optionalAccess', _12 => _12.length]) && !_optionalChain([reading, 'access', _13 => _13.equipment, 'optionalAccess', _14 => _14.length])
    && !_optionalChain([reading, 'access', _15 => _15.worn_groups, 'optionalAccess', _16 => _16.length]) && !_optionalChain([state, 'access', _17 => _17.possible_recipes, 'optionalAccess', _18 => _18.length])) return null
  return (
    h('div', { className: "jcc-local-reading", style: { marginTop: "12px", borderTop: "1px solid #ffffff30", paddingTop: "10px", fontSize: "13px", lineHeight: 1.65, overflowWrap: "anywhere" },}
      , reading.status === "read" ? (
        h(Fragment, null
          , h('span', { style: { color: "#88dfcd" },}, t("tactics.localReading", { age: _nullishCoalesce(reading.age, () => ( 0)) }))
          , !hasPlan && h(Fragment, null
            , !!numbers.length && h('div', null, numbers.join(" · "))
            , h(ShopReading, { state: state, t: t,} )
          )
          , visible && !!_optionalChain([reading, 'access', _19 => _19.item_bar, 'optionalAccess', _20 => _20.length]) && h('div', null, t("tactics.itemBar", { names: reading.item_bar.join(" · ") }))
          , visible && !!_optionalChain([reading, 'access', _21 => _21.equipment, 'optionalAccess', _22 => _22.length]) && h('div', null, t("tactics.localEquipment", { names: reading.equipment.join(" · ") }))
          , visible && !!_optionalChain([reading, 'access', _23 => _23.worn_groups, 'optionalAccess', _24 => _24.length]) && (
            h('div', { className: "jcc-gear-groups", style: { marginTop: "6px" },}
              , h('strong', { style: { color: "#ffdb91" },}, t("tactics.gearGroups"))
              , h('div', { style: { display: "flex", flexWrap: "wrap", gap: "5px" },}
                , reading.worn_groups.map((group, index) => (
                  h('span', { key: index, style: { background: "#13232b", padding: "3px 8px", borderRadius: "5px" },}
                    , group.equipment.join(" · ")
                    , group.crowded && h('span', { style: { color: "#ffdb91" },}, " · "  , t("tactics.crowded"))
                  )
                ))
              )
            )
          )
          , h(RecipeOptions, { state: state, t: t,} )
        )
      ) : reading.status === "augments" ? (
        state.augment_panel && h(_tacticsaugments.AugmentReading, { panel: state.augment_panel, t: t, origin: origin,} )
      ) : reading.status === "reference" ? (
        state.guide ? h(_tacticsroster.GuideReading, { guide: state.guide, t: t, origin: origin,} )
          : h('span', null, t("tactics.referencePage"))
      ) : reading.status === "lobby" ? (
        h('span', null, t("panel.lobby"))
      ) : reading.status === "backend_missing" ? (
        h('span', null, t("panel.diagnostic.board.backendMissing"), " · "  , t("panel.diagnostic.board.backendMissingHint"))
      ) : reading.status === "reading" ? (
        h('span', null, t("panel.diagnostic.board.reading"))
      ) : _tacticskit.scanHint.call(void 0, state, t) ? (
        h('span', null, _tacticskit.scanHint.call(void 0, state, t))
      ) : reading.status === "unclear" ? (
        h('span', null, t("tactics.localUnclear"))
      ) : (
        h('span', null, t(reading.status === "unavailable" ? "tactics.localUnavailable" : "tactics.localWaiting"))
      )
    )
  )
}

function HeroHeader({ state, role, t, extra, origin, explain, shopFeedbackAction, identify, figureApi, equipment, onEquipment, onLineup, inPlay }









) {
  const facts = _nullishCoalesce(_optionalChain([state, 'optionalAccess', _25 => _25.facts]), () => ( {}))
  const winStreak = Number(_nullishCoalesce(facts.win_streak, () => ( 0)))
  const lossStreak = Number(_nullishCoalesce(facts.loss_streak, () => ( 0)))
  const streak = winStreak > 0
    ? { kind: "win", count: winStreak }
    : lossStreak > 0 ? { kind: "loss", count: lossStreak } : null
  const target = _optionalChain([state, 'optionalAccess', _26 => _26.target_lineup])
  const checking = _optionalChain([state, 'optionalAccess', _27 => _27.match_needs_confirmation]) === true
  const ended = !checking && _optionalChain([state, 'optionalAccess', _28 => _28.match_outcome])
  const showMetrics = !checking && _tacticstypes.metrics.some(key => facts[key] != null)
  const readings = _tacticstypes.metrics.filter(key => facts[key] != null).map(key => _optionalChain([state, 'optionalAccess', _29 => _29.match_fact_provenance, 'optionalAccess', _30 => _30[key]]))
  const common = readings[0] && readings.every(reading => _optionalChain([reading, 'optionalAccess', _31 => _31.source]) === _optionalChain([readings, 'access', _32 => _32[0], 'optionalAccess', _33 => _33.source])
    && _optionalChain([reading, 'optionalAccess', _34 => _34.age_seconds]) === _optionalChain([readings, 'access', _35 => _35[0], 'optionalAccess', _36 => _36.age_seconds])) ? readings[0] : null
  const hasRoster = !!(_optionalChain([state, 'optionalAccess', _37 => _37.roster, 'optionalAccess', _38 => _38.board]) || _optionalChain([state, 'optionalAccess', _39 => _39.roster, 'optionalAccess', _40 => _40.bench]))
  let heading = target ? t("tactics.heroTarget", { name: target.lineup.name }) : t("tactics.heroNoTarget")
  if (ended) heading = t(ended === "match_win" ? "tactics.outcome.match_win" : "tactics.matchEnded")
  else if (checking) heading = t("tactics.confirmMatch")
  else if (!showMetrics && !target && !_optionalChain([state, 'optionalAccess', _41 => _41.local_board]) && !hasRoster) heading = t("tactics.preMatch")
  return (
    h('div', { className: "jcc-match-hero", 'data-stage': ended ? "ended" : showMetrics ? "live" : "ready", style: { borderRadius: "8px", padding: "16px", background: "#253039", color: "#fff" },}
      , h('div', { className: "jcc-match-heading", style: { display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap" },}
        , h('div', null
          , !_optionalChain([state, 'optionalAccess', _42 => _42.shop_plan]) && !_optionalChain([state, 'optionalAccess', _43 => _43.shop_feedback]) && h('div', { style: { fontSize: "12px", opacity: 0.85 },}, t("tactics.heroCompanion", { role }))
          , h('div', { className: "jcc-match-title", style: { fontSize: "18px", fontWeight: 700 },}, heading)
          , !checking && !ended && !showMetrics && !target && !_optionalChain([state, 'optionalAccess', _44 => _44.local_board]) && !hasRoster && h('p', { className: "jcc-opening-line",}, t("tactics.noFacts"))
        )
        , h('div', { style: { display: "flex", gap: "6px", flexWrap: "wrap", alignItems: "center" },}
          , streak && !checking && !ended && (
            h('span', { style: { padding: "3px 10px", borderRadius: "999px", fontSize: "12px", fontWeight: 700, background: "rgba(255,255,255,0.22)" },}
              , t(`tactics.streak.${streak.kind}`, { count: streak.count })
            )
          )
          , extra
        )
      )
      , !checking && !ended && state && (
        h(Fragment, null
          , h(_tacticsshop.PurchasePlan, { state: state, action: shopFeedbackAction, explain: explain, origin: origin,} )
          , h(_tacticsnext.NextMove, { state: state, explain: explain, origin: origin, equipment: equipment,
            onEquipment: onEquipment, onLineup: onLineup,} )
        )
      )
      , !checking && !ended && _optionalChain([state, 'optionalAccess', _45 => _45.local_board]) && (
        h(LocalReading, { reading: state.local_board, state: state, t: t, origin: origin,} )
      )
      , !checking && !ended && _optionalChain([state, 'optionalAccess', _46 => _46.figures]) && (
        h(_tacticsfigures.FigureReading, { key: state.figures.token, frame: state.figures, action: identify, api: figureApi, explain: explain,} )
      )
      , !checking && !ended && !_optionalChain([state, 'optionalAccess', _47 => _47.roster]) && !!_optionalChain([state, 'optionalAccess', _48 => _48.worn_equipment, 'optionalAccess', _49 => _49.length]) && (
        h('div', { className: "jcc-worn-items", style: { marginTop: "10px", fontSize: "13px", lineHeight: 1.65, overflowWrap: "anywhere" },}
          , h('strong', { style: { color: "#88dfcd" },}, t("tactics.wornItems"))
          , state.worn_equipment.map((unit, index) => (
            h('div', { key: `${unit.name}-${index}`,}
              , h('strong', null, [unit.form, unit.name].filter(Boolean).join(" ")), "　", unit.equipment.join(" · ")
            )
          ))
        )
      )
      , showMetrics && (
        h('div', { className: "jcc-metrics", style: { display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(112px, 100%), 1fr))", gap: "8px", marginTop: "12px" },}
          , _tacticstypes.metrics.map(key => {
            const origin = _optionalChain([state, 'optionalAccess', _50 => _50.match_fact_provenance, 'optionalAccess', _51 => _51[key]])
            return (
              h('div', { key: key, className: "jcc-metric", 'data-metric': key, style: { padding: "8px 10px" },}
                , h('div', { style: { fontSize: "12px", opacity: 0.85 },}, t(`tactics.metricLabel.${key}`))
                , h('strong', { style: { fontSize: "23px" },}, facts[key] == null ? "—" : String(facts[key]))
                , origin && !common && facts[key] != null && (
                  h('small', { style: { display: "block" },}, t("tactics.metricAge", {
                    source: t(`panel.source.${origin.source}`, { defaultValue: origin.source }), age: origin.age_seconds,
                  }))
                )
              )
            )
          })
          , common && h('small', { className: "jcc-metric-source",}, t("tactics.metricAge", {
            source: t(`panel.source.${common.source}`, { defaultValue: common.source }), age: common.age_seconds,
          }))
        )
      )
      , !checking && !ended && state && (hasRoster || _optionalChain([state, 'access', _52 => _52.target_progress, 'optionalAccess', _53 => _53.has_records])) && (
        h('details', { className: "jcc-roster-detail", open: !state.shop_plan && !state.shop_feedback,}
          , h('summary', null
            , inPlay && _optionalChain([state, 'access', _54 => _54.roster, 'optionalAccess', _55 => _55.board]) && h(_tacticsroster.ArenaRow, { group: state.roster.board, location: "board", origin: origin, t: t,} )
            , inPlay && _optionalChain([state, 'access', _56 => _56.roster, 'optionalAccess', _57 => _57.bench]) && h(_tacticsroster.ArenaRow, { group: state.roster.bench, location: "bench", origin: origin, t: t,} )
            , h('span', { className: "jcc-roster-link",}, t("tactics.rosterDetail"))
          )
          , state.target_progress && h(_tacticsshop.TargetMembers, { progress: state.target_progress, t: t,} )
          , state.roster && hasRoster && h(_tacticsroster.MatchRoster, { roster: state.roster, t: t, origin: origin,} )
        )
      )
    )
  )
}

function NeedsPane({ result, action, checkingMatch, t, onResult, onError }






) {
  return (
    h(_tacticskit.Pane, {
      icon: "📋",
      title: t("tactics.needs"),
      extra: action && !checkingMatch && (
        h(_pluginui.ActionButton, { action: action, values: { topic: "needs" }, tone: "primary", onResult: onResult, onError: onError,}
          , t("tactics.analyzeNeeds")
        )
      ),}

      , !result && !checkingMatch && h(_pluginui.Text, null, t("tactics.analysisNotRun"))
      , !result && checkingMatch && h(_pluginui.Alert, { tone: "info", message: t("tactics.confirmMatch"),} )
      , _optionalChain([result, 'optionalAccess', _58 => _58.message]) && h(_pluginui.Text, null, result.message)
      , _optionalChain([result, 'optionalAccess', _59 => _59.question]) && h(_pluginui.Text, null, result.question)
      , _optionalChain([result, 'optionalAccess', _60 => _60.next]) && h('div', { style: { borderLeft: "3px solid #7252d8", padding: "8px 10px", background: "rgba(114,82,216,0.06)" },}, result.next)
      , _optionalChain([result, 'optionalAccess', _61 => _61.needs, 'optionalAccess', _62 => _62.map, 'call', _63 => _63((need, index) => (
        h('div', { key: `${need.need}-${index}`, style: { display: "flex", gap: "7px", alignItems: "flex-start" },}
          , h('span', null, _nullishCoalesce(_tacticskit.needIcons[need.need], () => ( "•")))
          , h('div', { style: { display: "flex", flexDirection: "column", gap: "3px" },}
            , h('span', { style: { fontWeight: 600 },}, need.need)
            , h('span', { style: { fontSize: "12px", opacity: 0.8 },}, need.detail)
            , !!_optionalChain([need, 'access', _64 => _64.candidates, 'optionalAccess', _65 => _65.length]) && (
              h(_pluginui.Inline, { gap: 5, wrap: true,}
                , h(_pluginui.Text, null, t("tactics.traitCandidates"))
                , need.candidates.map((candidate) => h(_tacticskit.Chip, { key: candidate,}, candidate))
              )
            )
          )
        )
      ))])
      , !!_optionalChain([result, 'optionalAccess', _66 => _66.wanted_components, 'optionalAccess', _67 => _67.length]) && (
        h(_pluginui.Inline, { gap: 6, wrap: true,}
          , h(_pluginui.Text, null, t("tactics.wantedComponents"))
          , result.wanted_components.map((item) => h(_tacticskit.Chip, { key: item,}, item))
        )
      )
      , _optionalChain([result, 'optionalAccess', _68 => _68.stale]) && h(_pluginui.Alert, { tone: "warning", message: t("tactics.searchCache"),} )
    )
  )
}

function CarouselPane({ result, action, checkingMatch, t, onResult, onError }






) {
  return (
    h(_tacticskit.Pane, {
      icon: "🎠",
      title: t("tactics.carousel"),
      extra: action && !checkingMatch && (
        h(_pluginui.ActionButton, { action: action, values: { topic: "carousel" }, tone: "primary", onResult: onResult, onError: onError,}
          , t("tactics.analyzeCarousel")
        )
      ),}

      , !result && !checkingMatch && h(_pluginui.Text, null, t("tactics.analysisNotRun"))
      , !result && checkingMatch && h(_pluginui.Alert, { tone: "info", message: t("tactics.confirmMatch"),} )
      , _optionalChain([result, 'optionalAccess', _69 => _69.message]) && h(_pluginui.Text, null, result.message)
      , _optionalChain([result, 'optionalAccess', _70 => _70.question]) && h(_pluginui.Text, null, result.question)
      , _optionalChain([result, 'optionalAccess', _71 => _71.next]) && h('div', { style: { borderLeft: "3px solid #7252d8", padding: "8px 10px", background: "rgba(114,82,216,0.06)" },}, result.next)
      , _optionalChain([result, 'optionalAccess', _72 => _72.slots, 'optionalAccess', _73 => _73.map, 'call', _74 => _74((pick, index) => (
        h(_tacticskit.Tile, { key: `${pick.champion}-${pick.item}-${index}`, highlight: index === 0,}
          , h('div', { style: { display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" },}
            , index === 0 && h(_tacticskit.Chip, { tone: "accent",}, t("tactics.carouselBest"))
            , h('span', { style: { fontWeight: 700 },}, pick.champion)
            , pick.item && h(_tacticskit.Chip, null, pick.item)
          )
          , h(_tacticskit.ScoreBar, { label: t("tactics.scoreValue"), value: pick.score,} )
          , !!_optionalChain([pick, 'access', _75 => _75.reasons, 'optionalAccess', _76 => _76.length]) && h('span', { style: { fontSize: "12px", opacity: 0.8 },}, pick.reasons.join(" · "))
        )
      ))])
      , !!_optionalChain([result, 'optionalAccess', _77 => _77.wanted_components, 'optionalAccess', _78 => _78.length]) && (
        h(_pluginui.Inline, { gap: 6, wrap: true,}
          , h(_pluginui.Text, null, t("tactics.wantedComponents"))
          , result.wanted_components.map((item) => h(_tacticskit.Chip, { key: item,}, item))
        )
      )
      , _optionalChain([result, 'optionalAccess', _79 => _79.stale]) && h(_pluginui.Alert, { tone: "warning", message: t("tactics.searchCache"),} )
    )
  )
}

function MatchRecap({ rows, t, role }) {
  return (
    h('section', { className: "jcc-recap",}
      , h('h2', { style: { fontSize: "16px", margin: "0 0 12px" },}, t("tactics.recapTitle"))
      , rows.map(row => (
        h('details', { key: row.round, className: "jcc-recap-row",}
          , h('summary', null
            , h('strong', null, row.round)
            , row.action || (row.shop_feedback && _tacticsshopfeedback.shopReportText.call(void 0, row.shop_feedback, t)) || row.picked.join(" · ")
              || row.outcome || row.advice[row.advice.length - 1] || t("tactics.recapTitle")
          )
          , row.action && h('p', null, t("tactics.recapAction", { action: row.action }))
          , row.shop_feedback && h('p', null, _tacticsshopfeedback.shopReportText.call(void 0, row.shop_feedback, t))
          , row.spent != null && h('p', null, t("tactics.recapSpent", { gold: row.spent }))
          , !!row.picked.length && h('p', null, t("tactics.recapAugments", { names: row.picked.join(" · ") }))
          , row.advice.map((text, index) => h('p', { key: index,}, t("tactics.recapAdvice", { role, text })))
          , row.outcome && h('p', null, t("tactics.recapResult", { result: row.outcome }))
        )
      ))
    )
  )
}

 function Tactics(props

) {
  const { actions, state, t } = props
  const [error, setError] = _pluginui.useState.call(void 0, "")
  const [displayMode, setDisplayMode] = _pluginui.useState("normal")
  const [reactionActionId, setReactionActionId] = _pluginui.useState(null)
  const [reactionFeedback, setReactionFeedback] = _pluginui.useState




(null)
  const [localSection, setLocalSection] = _pluginui.useState("match")
  const section = _nullishCoalesce(_optionalChain([props, 'access', _80 => _80.workspace, 'optionalAccess', _81 => _81.section]), () => ( localSection))
  const setSection = _nullishCoalesce(_optionalChain([props, 'access', _82 => _82.workspace, 'optionalAccess', _83 => _83.onSectionChange]), () => ( setLocalSection))
  const findLineups = actions.find(({ id }) => id === "tactics_lineups")
  const loadEquipment = actions.find(({ id }) => id === "tactics_equipment")
  const reportOutcome = actions.find(({ id }) => id === "tactics_reaction")
  const askReaction = actions.find(({ id }) => id === "tactics_ask_reaction")
  const searchCatalogue = actions.find(({ id }) => id === "tactics_search")
  const refreshCatalogue = actions.find(({ id }) => id === "tactics_refresh_catalogue")
  const pickLineup = actions.find(({ id }) => id === "tactics_pick_lineup")
  const askLineup = actions.find(({ id }) => id === "tactics_ask_lineup")
  const findVideos = actions.find(({ id }) => id === "tactics_videos")
  const analyze = actions.find(({ id }) => id === "tactics_analyze")
  const explainAction = actions.find(({ id }) => id === "tactics_explain")
  const shopFeedbackAction = actions.find(({ id }) => id === "tactics_shop_feedback")
  const autoExplain = actions.find(({ id }) => id === "tactics_auto_explain")
  const [savingExplain, setSavingExplain] = _pluginui.useState.call(void 0, false)
  const enabled = Boolean(findLineups)
  const role = _nullishCoalesce(_optionalChain([state, 'optionalAccess', _84 => _84.role]), () => ( "YUI"))
  const showError = (problem) => setError(problem.message || t("panel.actionFailed"))
  const clearError = () => setError("")
  const explain = { action: explainAction, state: _nullishCoalesce(state, () => ( undefined)), t, onResult: clearError, onError: showError }
  const lineupActions = { pick: pickLineup, ask: askLineup, videos: findVideos, explain }
  const visibleMetrics = _tacticstypes.metrics.filter((key) => _optionalChain([state, 'optionalAccess', _85 => _85.facts, 'optionalAccess', _86 => _86[key]]) != null)
  const reaction = _optionalChain([state, 'optionalAccess', _87 => _87.reaction])
  const reactionDelivery = _optionalChain([state, 'optionalAccess', _88 => _88.reaction_delivery])
  const reactionFeedbackSynced = Boolean(reactionFeedback && reactionFeedback.phase === "success" && (
    reactionFeedback.action === "outcome"
      ? _optionalChain([reaction, 'optionalAccess', _89 => _89.outcome]) === reactionFeedback.outcome
      : reactionDelivery
  ))
  const showReactionFeedback = Boolean(reactionFeedback && (
    reactionFeedback.phase === "pending" || !reactionFeedbackSynced
  ))
  const checkingMatch = _optionalChain([state, 'optionalAccess', _90 => _90.match_needs_confirmation]) === true
  const target = _optionalChain([state, 'optionalAccess', _91 => _91.target_lineup])
  const ended = Boolean(_optionalChain([state, 'optionalAccess', _92 => _92.match_outcome])) && !checkingMatch
  const delivery = _nullishCoalesce(_optionalChain([reactionDelivery, 'optionalAccess', _93 => _93.status]), () => ( (reactionDelivery ? reactionDelivery.submitted ? "submitted" : "failed" : "recorded")))
  const deliveryLabels = {
    submitted: "tactics.responseSubmitted", failed: "tactics.responseNotSubmitted",
    pending: "tactics.responsePending", recorded: "tactics.responseRecorded", muted: "tactics.responseMuted",
    previewed: "panel.narrationOutcome.previewed", retry_wait: "panel.narrationOutcome.retry_wait",
  }
  const hasBoard = Boolean(visibleMetrics.length || _optionalChain([state, 'optionalAccess', _94 => _94.has_lineup_facts]) || target)
  const inPlay = Boolean(props.workspace && section === "match" && !ended && !checkingMatch && hasBoard)
  const visibleSections = _tacticstypes.sections.filter(option => actions.some(action => action.id === _tacticstypes.sectionAction[option]))
  const current = visibleSections.includes(section) ? section : visibleSections[0]

  async function runReactionAction(
    action,
    kind,
    values,
    outcome,
  ) {
    if (!action || reactionActionId) return
    setReactionActionId(action.id)
    setReactionFeedback({ action: kind, outcome, phase: "pending", message: t("tactics.actionSubmitting") })
    clearError()
    try {
      const result = await props.api.call(action.entry_id || action.id, values, { userInitiated: true })
      try {
        await props.api.refresh()
      } catch (e) {
        // The action already completed. A transient context refresh failure
        // should not turn a recorded result into a visible action error.
      }
      const submitted = kind === "ask" || _optionalChain([result, 'optionalAccess', _95 => _95.response_submitted]) === true
      setReactionFeedback({
        action: kind,
        outcome,
        phase: "success",
        message: t(submitted ? "tactics.responseSubmitted" : "tactics.responseRecorded", { role }),
      })
    } catch (problem) {
      setReactionFeedback(null)
      showError(problem instanceof Error ? problem : new Error(String(problem)))
    } finally {
      setReactionActionId(null)
    }
  }

  async function toggleExplain(enabled) {
    if (!autoExplain || savingExplain) return
    setSavingExplain(true)
    try {
      await props.api.call(autoExplain.id, { enabled })
      await props.api.refresh()
      clearError()
    } catch (problem) {
      showError(problem instanceof Error ? problem : new Error(String(problem)))
    } finally {
      setSavingExplain(false)
    }
  }

  _pluginui.useEffect.call(void 0, () => {
    let mounted = true
    let unsubscribe = () => {}
    props.api.display.getState()
      .then((display) => {
        if (mounted) setDisplayMode(display.mode)
      })
      .catch(() => {})
    unsubscribe = props.api.display.onStateChange((display) => {
      if (mounted) setDisplayMode(display.mode)
    })
    return () => {
      mounted = false
      unsubscribe()
    }
  }, [props.api])

  _pluginui.useEffect.call(void 0, () => {
    if (!enabled || props.workspace) return
    let refreshing = false
    const timer = setInterval(async () => {
      if (refreshing) return
      refreshing = true
      try {
        await props.api.refresh()
      } catch (e2) {
        // Leave the last visible result available during a transient failure.
      } finally {
        refreshing = false
      }
    }, 5000)
    return () => clearInterval(timer)
  }, [enabled, props.api, Boolean(props.workspace)])

  async function toggleFocusMode() {
    setError("")
    try {
      const result = displayMode === "normal"
        ? await props.api.display.requestMode("focus")
        : await props.api.display.exit()
      setDisplayMode(result.state.mode)
      if (result.status !== "applied") {
        setError(t(`panel.focusResult.${result.status}`, { defaultValue: t("panel.focusFailed") }))
      }
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem))
    }
  }

  return (
    h(_pluginui.Page, { title: props.workspace ? undefined : t("tactics.title"), subtitle: props.workspace ? undefined : t("tactics.subtitle"),}
      , h(_pluginui.Stack, { gap: 14,}
        , !enabled && h(_pluginui.Alert, { tone: "warning", message: t("panel.startPlugin"),} )
        , enabled && (!props.workspace || (current === "match" && !checkingMatch)) && (
          h(HeroHeader, {
            inPlay: inPlay,
            explain: explain,
            shopFeedbackAction: shopFeedbackAction,
            identify: actions.find(({ id }) => id === "tactics_identify"),
            figureApi: actions.some(({ id }) => id === "tactics_figure_edit") ? props.api : undefined,
            equipment: loadEquipment,
            onEquipment: () => setSection("equipment"),
            onLineup: () => setSection("lineup"),
            origin: _optionalChain([props, 'access', _96 => _96.host, 'optionalAccess', _97 => _97.origin]),
            state: state,
            role: role,
            t: t,
            extra: !props.workspace && (
              h(Fragment, null
                , h(_pluginui.Button, { tone: displayMode !== "normal" ? "success" : "default", onClick: toggleFocusMode,}
                  , t(displayMode === "normal" ? "panel.openFocus" : "panel.exitFocus")
                )
                , h(_pluginui.RefreshButton, { label: t("panel.refresh"), onRefresh: clearError, onError: showError,} )
              )
            ),}
          )
        )
        , enabled && !props.workspace && h(_tacticskit.TabBar, { options: visibleSections, current: current, t: t, onSelect: setSection,} )
        , error && h(_pluginui.Alert, { tone: "danger", message: error,} )
        , autoExplain && current !== "library" && current !== "videos" && (
          h('div', { className: "jcc-explain-controls", style: { display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap" },}
            , h(_pluginui.Switch, { checked: _optionalChain([state, 'optionalAccess', _98 => _98.auto_explain]) === true, disabled: savingExplain,
              label: t("tactics.autoExplain"), onChange: toggleExplain,} )
            , current === "match" && _optionalChain([state, 'optionalAccess', _99 => _99.analysis, 'optionalAccess', _100 => _100.scout]) && (
              h(_pluginui.Button, { tone: "primary", onClick: () => setSection("matchup"),}, t("tactics.scouted"))
            )
          )
        )
        , current === "match" && (
          h('details', { className: "jcc-match-extra", open: !inPlay,}
            , h('summary', { hidden: !inPlay,}, t("tactics.matchExtra"))
            , h(_pluginui.Stack, { gap: 14,}
            , !checkingMatch && !ended && (
              h('div', { className: "jcc-shortcuts", style: { display: "flex", gap: "10px", flexWrap: "wrap" },}
                , findLineups && (
                  h(_pluginui.ActionButton, { action: findLineups, values: { mode: _optionalChain([state, 'optionalAccess', _101 => _101.has_lineup_facts]) ? "fit" : "browse" },
                    tone: "primary", onResult: () => { clearError(); setSection("lineup") }, onError: showError,}
                    , t(_optionalChain([state, 'optionalAccess', _102 => _102.has_lineup_facts]) ? "tactics.fit" : "tactics.browse")
                  )
                )
                , loadEquipment && h(_pluginui.Button, { tone: "default", onClick: () => setSection("equipment"),}, t("tactics.quickGear"))
                , searchCatalogue && h(_pluginui.Button, { tone: "default", onClick: () => setSection("library"),}, t("tactics.quickSearch"))
              )
            )
            , !hasBoard && !checkingMatch && !ended && pickLineup && _optionalChain([state, 'optionalAccess', _103 => _103.preview_lineups, 'optionalAccess', _104 => _104.length]) ? (
              h(_tacticslineups.SeasonPicks, { entries: state.preview_lineups, pick: pickLineup, t: t, onResult: clearError, onError: showError, explain: explain,} )
            ) : null
            , ended && _optionalChain([state, 'optionalAccess', _105 => _105.recap, 'optionalAccess', _106 => _106.length]) ? h(MatchRecap, { rows: state.recap, role: role, t: t,} ) : null
            , !ended && _optionalChain([state, 'optionalAccess', _107 => _107.recent_events, 'optionalAccess', _108 => _108.length]) ? (
              h(_tacticskit.Pane, { icon: "⚡", title: t("panel.recentEvents"),}
                , state.recent_events.map((event, index) => (
                  h(_pluginui.Inline, { key: `${event.type}-${index}`, gap: 8, align: "center", wrap: true,}
                    , h(_pluginui.StatusBadge, { tone: event.priority === "critical" ? "warning" : "info",}
                      , t(`panel.eventPriority.${event.priority}`)
                    )
                    , h(_pluginui.Text, null, event.summary)
                  )
                ))
              )
            ) : null
            , _optionalChain([state, 'optionalAccess', _109 => _109.event_narration]) && (state.event_narration.pending_count > 0 || Boolean(state.event_narration.last_outcome)) && !ended && (
              h(_tacticskit.Pane, { icon: "🔊", title: t("panel.eventNarration"),}
                , h(_pluginui.Text, null
                  , t("panel.eventNarrationSummary", {
                    pending: state.event_narration.pending_count,
                    deferred: state.event_narration.deferred_count,
                    duplicates: state.event_narration.dropped_duplicates,
                  })
                )
                , state.event_narration.last_outcome && (
                  h(_pluginui.Stack, { gap: 4,}
                    , h(_pluginui.Text, null, t(`panel.narrationOutcome.${state.event_narration.last_outcome.status}`))
                    , h(_pluginui.Text, null, state.event_narration.last_outcome.summaries.join(" · "))
                  )
                )
              )
            )
            , !ended && _optionalChain([state, 'optionalAccess', _110 => _110.advice, 'optionalAccess', _111 => _111.length]) ? (
              h(_tacticskit.Pane, { icon: "💡", title: t("tactics.advice", { round: state.advice_round }),}
                , state.advice.map((advice, index) => (
                  h('div', { key: index, style: { borderLeft: "3px solid #55b6a4", paddingLeft: "10px", display: "flex", flexDirection: "column", gap: "2px" },}
                    , h('span', { style: { fontWeight: 600 },}, advice.next)
                    , advice.reason && h('span', { style: { fontSize: "12px", opacity: 0.8 },}, advice.reason)
                    , advice.recheck && h('span', { style: { fontSize: "12px", opacity: 0.8 },}, advice.recheck)
                  )
                ))
              )
            ) : null
            , !checkingMatch && !ended && hasBoard && (
              h('div', { className: "jcc-analysis-pair", style: { display: "grid", gap: "14px" },}
                , h(NeedsPane, {
                  result: _optionalChain([state, 'optionalAccess', _112 => _112.analysis, 'optionalAccess', _113 => _113.needs]),
                  action: analyze,
                  checkingMatch: checkingMatch,
                  t: t,
                  onResult: clearError,
                  onError: showError,}
                )
                , h(CarouselPane, {
                  result: _optionalChain([state, 'optionalAccess', _114 => _114.analysis, 'optionalAccess', _115 => _115.carousel]),
                  action: analyze,
                  checkingMatch: checkingMatch,
                  t: t,
                  onResult: clearError,
                  onError: showError,}
                )
              )
            )
            , target && !ended ? (
              h(_tacticslineups.TargetLineupCard, { target: target, question: _optionalChain([state, 'optionalAccess', _116 => _116.lineup_question]), actions: lineupActions, role: role, t: t, onResult: clearError, onError: showError,} )
            ) : findLineups && !ended && !checkingMatch && hasBoard && (
              h(_tacticskit.Pane, { icon: "🧩", title: t("tactics.noTarget"), extra: h(_pluginui.Button, { tone: "success", onClick: () => { setSection("lineup") },}, t("tactics.goConsult")),} )
            )
            , reportOutcome && !checkingMatch && (
              h(_tacticskit.Pane, { icon: "🎉", title: t("tactics.cheers"),}
                , h(_pluginui.Stack, { gap: 10,}
                  , h('div', { className: "jcc-result-actions", style: { display: "flex", flexWrap: "wrap", gap: "8px" },}
                    , _tacticstypes.outcomes.filter(outcome => !ended || outcome.startsWith("match_")).map((outcome) => (
                      h(_pluginui.Button, {
                        key: outcome,
                        disabled: reactionActionId !== null,
                        tone: _optionalChain([reaction, 'optionalAccess', _117 => _117.outcome]) === outcome ? "primary" : "default",
                        onClick: () => runReactionAction(reportOutcome, "outcome", { outcome }, outcome),}

                        , reactionActionId === reportOutcome.id
                          ? t("tactics.actionSubmitting")
                          : t(`tactics.outcome.${outcome}`)
                      )
                    ))
                  )
                  , showReactionFeedback && reactionFeedback && (
                    h('div', { role: "status", className: "jcc-delivery", 'data-status': reactionFeedback.phase,}
                      , reactionFeedback.message
                    )
                  )
                  , reaction && (
                    h(Fragment, null
                      , reaction.round && h(_pluginui.Text, null, t("tactics.reactionRound", { round: reaction.round }))
                      , h('div', { role: "status", className: "jcc-delivery", 'data-status': delivery,}
                        , t(deliveryLabels[delivery], { role })
                      )
                      , askReaction && delivery !== "pending" && delivery !== "retry_wait" && (
                        h(_pluginui.Inline, { gap: 8, align: "center", wrap: true,}
                          , h(_pluginui.Button, {
                            disabled: reactionActionId !== null,
                            onClick: () => runReactionAction(askReaction, "ask", {}),}

                            , reactionActionId === askReaction.id
                              ? t("tactics.actionSubmitting")
                              : t("tactics.askAgain", { role })
                          )
                        )
                      )
                    )
                  )
                )
              )
            )
            )
          )
        )
        , current === "lineup" && findLineups && (
          h(_tacticslineups.LineupSection, {
            state: state,
            api: props.api,
            find: findLineups,
            actions: lineupActions,
            role: role,
            t: t,
            onResult: clearError,
            onError: showError,
            onVideos: () => setSection("videos"),}
          )
        )
        , current === "equipment" && loadEquipment && (
          h(_pluginui.Stack, { gap: 12,}
            , checkingMatch
              ? h(_pluginui.Text, null, t("tactics.confirmMatch"))
              : h(_tacticslibrary.EquipmentCard, { action: loadEquipment, result: _optionalChain([state, 'optionalAccess', _118 => _118.equipment]), origin: _optionalChain([props, 'access', _119 => _119.host, 'optionalAccess', _120 => _120.origin]),
                  t: t, onResult: clearError, onError: showError, explain: explain,} )

            , h(_tacticsadvisor.AdvisorSection, {
              explain: explain,
              action: analyze,
              results: _optionalChain([state, 'optionalAccess', _121 => _121.analysis]),
              checkingMatch: checkingMatch,
              t: t,
              onResult: clearError,
              onError: showError,}
            )
          )
        )
        , current === "matchup" && (
          h(_tacticsadvisor.MatchupSection, { result: _optionalChain([state, 'optionalAccess', _122 => _122.analysis, 'optionalAccess', _123 => _123.matchup]), scout: _optionalChain([state, 'optionalAccess', _124 => _124.analysis, 'optionalAccess', _125 => _125.scout]), explain: explain,
            action: analyze, checkingMatch: checkingMatch, t: t, onResult: clearError, onError: showError,} )
        )
        , current === "videos" && findVideos && (
          h(_tacticslibrary.VideoSection, {
            result: _optionalChain([state, 'optionalAccess', _126 => _126.videos]),
            action: findVideos,
            suggestion: _nullishCoalesce(_optionalChain([target, 'optionalAccess', _127 => _127.lineup, 'access', _128 => _128.name]), () => ( t("tactics.videosDefault"))),
            t: t,
            onResult: clearError,
            onError: showError,}
          )
        )
        , current === "library" && (
          h(Fragment, null
            , searchCatalogue && (
              h(_tacticslibrary.SearchCard, { action: searchCatalogue, result: _optionalChain([state, 'optionalAccess', _129 => _129.search]), origin: _optionalChain([props, 'access', _130 => _130.host, 'optionalAccess', _131 => _131.origin]), role: role, t: t, onResult: clearError, onError: showError,} )
            )
            , h(_tacticslibrary.CatalogueCard, {
              action: refreshCatalogue,
              status: _optionalChain([state, 'optionalAccess', _132 => _132.catalogue]),
              icons: _optionalChain([state, 'optionalAccess', _133 => _133.item_icons]),
              refresh: _optionalChain([state, 'optionalAccess', _134 => _134.catalogue_refresh]),
              t: t,
              onResult: clearError,
              onError: showError,}
            )
          )
        )
      )
    )
  )
} exports.default = Tactics;

return module.exports;
})();
modules["./desktop-dock"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }var _pluginui = require('@neko/plugin-ui');
var _tacticskit = require('./tactics-kit');
var _tacticsshop = require('./tactics-shop');
var _tacticstypes = require('./tactics-types');







 function usePanelWindow(tactics, connected, overlay) {
  const [layout, setLayout] = _pluginui.useState(overlay ? "compact" : "full")
  const [follow, setFollow] = _pluginui.useState(null)
  const [busy, setBusy] = _pluginui.useState.call(void 0, false)
  const [notice, setNotice] = _pluginui.useState.call(void 0, "")
  const { t, api, actions } = tactics
  const available = connected && actions.some(item => item.id === "tactics_window")
  async function change(action) {
    if (busy) return
    const size = action === "full" || action === "compact" || action === "strip"
    if (size) setLayout(action)
    if (!available || (!overlay && action !== "open")) return
    setBusy(true)
    setNotice("")
    try {
      const result = await api.call("tactics_window", { action })
      if (_optionalChain([result, 'optionalAccess', _ => _.layout]) && typeof result.follow === "boolean") {
        setLayout(result.layout)
        setFollow(result.follow)
      } else if (_optionalChain([result, 'optionalAccess', _2 => _2.status]) !== "opened") {
        setFollow(null)
        setNotice(t("desktop.dockUnavailable"))
      }
    } catch (problem) {
      setFollow(null)
      setNotice(problem instanceof Error ? problem.message : t("desktop.dockUnavailable"))
    } finally {
      setBusy(false)
    }
  }
  _pluginui.useEffect.call(void 0, () => {
    if (overlay && available) void change("attach")
  }, [overlay, available])
  _pluginui.useEffect.call(void 0, () => { window.scrollTo(0, 0) }, [layout])
  const controls = (
    h('div', { className: "jcc-window-actions",}
      , available && (overlay ? (
        h('button', { type: "button", disabled: busy, 'aria-pressed': follow ? "true" : "false", title: t("desktop.pinHint"),
          onClick: () => change(follow == null ? "attach" : follow ? "unpin" : "pin"),}
          , t("desktop.pin")
        )
      ) : (
        h('button', { type: "button", disabled: busy, onClick: () => change("open"),}, t("desktop.overlay"))
      ))
      , layout !== "strip" && h('button', { type: "button", disabled: busy, onClick: () => change("strip"),}, t("desktop.strip"))
      , layout !== "compact" && h('button', { type: "button", disabled: busy, onClick: () => change("compact"),}, t("desktop.compact"))
      , layout !== "full" && h('button', { type: "button", disabled: busy, onClick: () => change("full"),}, t("desktop.full"))
    )
  )
  return { layout, change, controls, notice, busy }
} exports.usePanelWindow = usePanelWindow;



 function DockMetrics({ state, t }) {
  const reading = state.local_board
  const current = _optionalChain([reading, 'optionalAccess', _3 => _3.status]) === "read" && (!_optionalChain([state, 'access', _4 => _4.facts, 'optionalAccess', _5 => _5.round]) || !reading.round || state.facts.round === reading.round)
  return (
    h('dl', { className: "jcc-dock-metrics",}
      , _tacticstypes.metrics.map(key => {
        const local = current && key !== "level" ? reading[key] : undefined
        const candidate = _optionalChain([state, 'access', _6 => _6.facts, 'optionalAccess', _7 => _7[key]]) == null && local != null
        return h('div', { key: key, 'data-metric': key, title: candidate ? t("tactics.localReading", { age: _nullishCoalesce(_optionalChain([reading, 'optionalAccess', _8 => _8.age]), () => ( 0)) }) : undefined,}
          , h('dt', null, t(`tactics.metricLabel.${key}`))
          , h('dd', null, _nullishCoalesce(_optionalChain([state, 'access', _9 => _9.facts, 'optionalAccess', _10 => _10[key]]), () => ( (candidate ? `~${local}` : "—"))))
        )
      })
    )
  )
} exports.DockMetrics = DockMetrics;

 function DockTips({ state, t, watching }) {
  const reading = state.local_board
  const plan = state.shop_plan
  const planLive = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(_nullishCoalesce(state.shop_input_until_ms, () => ( _optionalChain([plan, 'optionalAccess', _11 => _11.until_ms]))), () => ( 0)))
  const shopLive = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(state.shop_until_ms, () => ( 0)))
  const gearLive = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(_optionalChain([state, 'access', _12 => _12.equipment, 'optionalAccess', _13 => _13.until_ms]), () => ( 0)))
  const recipeLive = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(state.recipes_until_ms, () => ( 0)))
  const augmentLive = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(_optionalChain([state, 'access', _14 => _14.augment_panel, 'optionalAccess', _15 => _15.until_ms]), () => ( 0)))
  const round = _nullishCoalesce(_optionalChain([state, 'access', _16 => _16.facts, 'optionalAccess', _17 => _17.round]), () => ( _optionalChain([reading, 'optionalAccess', _18 => _18.round])))
  const advice = state.advice_round === round && round ? _optionalChain([state, 'access', _19 => _19.advice, 'optionalAccess', _20 => _20.at, 'call', _21 => _21(-1), 'optionalAccess', _22 => _22.next]) : undefined
  const recipe = recipeLive && _optionalChain([state, 'access', _23 => _23.possible_recipes, 'optionalAccess', _24 => _24[0]])
  const gear = gearLive && _optionalChain([state, 'access', _25 => _25.equipment, 'optionalAccess', _26 => _26.advice])
  const buy = planLive && plan && !state.shop_feedback
  const shop = shopLive && !plan && !state.shop_feedback && _optionalChain([reading, 'optionalAccess', _27 => _27.shop, 'optionalAccess', _28 => _28.join, 'call', _29 => _29(" · ")])
  const special = _optionalChain([reading, 'optionalAccess', _30 => _30.status]) === "lobby" ? t("panel.lobby")
    : _optionalChain([reading, 'optionalAccess', _31 => _31.status]) === "reference" ? t("tactics.referencePage")
    : _optionalChain([reading, 'optionalAccess', _32 => _32.status]) === "augments" ? (augmentLive && _optionalChain([state, 'access', _33 => _33.augment_panel, 'optionalAccess', _34 => _34.rules, 'optionalAccess', _35 => _35.next])) || t("panel.diagnostic.board.augments")
    : ""
  const fallback = !watching ? t("desktop.quietHint")
    : _optionalChain([reading, 'optionalAccess', _36 => _36.status]) === "unavailable" || _optionalChain([reading, 'optionalAccess', _37 => _37.status]) === "backend_missing" ? t("tactics.localUnavailable")
    : _optionalChain([reading, 'optionalAccess', _38 => _38.status]) === "reading" ? t("panel.diagnostic.board.reading")
    : _tacticskit.scanHint.call(void 0, state, t) ? _tacticskit.scanHint.call(void 0, state, t)
    : _optionalChain([reading, 'optionalAccess', _39 => _39.status]) === "read" ? t("tactics.localReading", { age: _nullishCoalesce(reading.age, () => ( 0)) })
    : _optionalChain([reading, 'optionalAccess', _40 => _40.status]) === "unclear" ? t("tactics.localUnclear") : t("tactics.localWaiting")
  const panel = state.augment_panel
  if (!state.match_outcome && _optionalChain([reading, 'optionalAccess', _41 => _41.status]) === "augments" && augmentLive && panel) {
    const rules = panel.rules
    return h('div', { className: "jcc-dock-choices",}
      , ["tactics.hexLeft", "tactics.hexMiddle", "tactics.hexRight"].map((key, index) => {
        const card = panel.cards.find(c => c.slot === index + 1)
        const pick = !!card && rules.option === card.name
        return h('details', { key: key, 'data-slot': index + 1, 'data-pick': pick ? "true" : "false",}
          , h('summary', null
            , h('span', null, t(key))
            , h('strong', null, _nullishCoalesce(_optionalChain([card, 'optionalAccess', _42 => _42.name]), () => ( t("tactics.hexMissing"))))
            , h('b', null, pick ? t("tactics.hexPreferred") : _optionalChain([card, 'optionalAccess', _43 => _43.rarity]))
            , card && h('small', null, card.effect || t("tactics.hexUnknownEffect"))
          )
          , card && h('p', null, card.effect || t("tactics.hexUnknownEffect"))
        )
      })
      , h('div', { className: "jcc-choice-reason",}
        , panel.cards.length < 3 && h('strong', null, t("tactics.hexPartial"), " · "  )
        , rules.reason || rules.next || rules.question
      )
    )
  }
  if (special || state.match_outcome) return h('p', { className: "jcc-dock-note",}, state.match_outcome ? t("tactics.matchEnded") : special)
  const target = state.target_lineup
  return (
    h(Fragment, null
      , buy && h('div', { className: "jcc-dock-tip", 'data-kind': "buy",}
        , h('b', null, t("desktop.shop"))
        , h('div', null, h('strong', null, _tacticsshop.orderTitle.call(void 0, plan, t))
          , plan.check_slots > 0 && h('small', null, t("tactics.planSpace", { count: plan.check_slots }))
        )
      )
      , shop && h('div', { className: "jcc-dock-tip", 'data-kind': "shop",}, h('b', null, t("desktop.cards")), h('div', null, shop))
      , (gear || recipe) && h('div', { className: "jcc-dock-tip", 'data-kind': "gear",}
        , h('b', null, t(gear ? "desktop.gear" : "desktop.recipe"))
        , h('div', null, gear || (recipe && h(Fragment, null, recipe.recipe.join(" + "), " → "  , h('strong', null, recipe.item))))
      )
      , advice && h('div', { className: "jcc-dock-tip", 'data-kind': "next",}, h('b', null, t("desktop.next")), h('div', null, advice))
      , target && h('div', { className: "jcc-dock-target",}
        , h('strong', null, target.lineup.name.split("】")[0].replace("【", ""))
        , !!_optionalChain([target, 'access', _44 => _44.progress, 'optionalAccess', _45 => _45.missing, 'access', _46 => _46.length]) && h('span', null, t("tactics.missingUnits", { units: target.progress.missing.slice(0, 4).join(" · ") }))
      )
      , !buy && !shop && !gear && !recipe && !advice && h('p', { className: "jcc-dock-note",}, fallback)
    )
  )
} exports.DockTips = DockTips;

 function QuickHex({ tactics }) {
  const [text, setText] = _pluginui.useState.call(void 0, "")
  const [busy, setBusy] = _pluginui.useState.call(void 0, false)
  const [error, setError] = _pluginui.useState.call(void 0, false)
  const [searched, setSearched] = _pluginui.useState.call(void 0, "")
  const { t, api, state } = tactics
  const result = _optionalChain([state, 'optionalAccess', _47 => _47.search])
  async function lookup() {
    const query = text.trim()
    if (!query || busy) return
    setBusy(true)
    setError(false)
    try {
      await api.call("tactics_search", { category: "augment", query })
      await api.refresh()
      setSearched(query)
    } catch (e2) {
      setError(true)
    } finally {
      setBusy(false)
    }
  }
  return h('div', { className: "jcc-hex-lookup",}
    , h('div', null, h('input', { maxLength: 60, placeholder: t("desktop.hexPlaceholder"), 'aria-label': t("desktop.hexPlaceholder"),
      value: text, onInput: e => setText(e.currentTarget.value),
      onKeyDown: e => { if (e.key === "Enter" && !e.isComposing) void lookup() },} )
      , h('button', { type: "button", onClick: lookup, disabled: busy || !text.trim(),}, t("tactics.searchRun"))
    )
    , error && h('p', null, t("panel.actionFailed"))
    , searched && _optionalChain([result, 'optionalAccess', _48 => _48.category]) === "augment" && result.query === searched && h(Fragment, null
      , result.stale && h('small', null, t(result.bundled ? "tactics.bundledLookup" : "tactics.searchCache"))
      , result.entries.map((entry, i) => h('article', { key: `${entry.name}-${i}`,}
        , h('strong', null, entry.name, " · "  , entry.rarity)
        , h('div', null, entry.effect)
      ))
      , !result.entries.length && h('p', null, t("desktop.hexTryAgain"))
    )
  )
} exports.QuickHex = QuickHex;

return module.exports;
})();
modules["./desktop"] = (() => {
const { h, Fragment } = window.NekoUiKit;
const exports = {};
const module = { exports };
const require = (name) => name === "@neko/plugin-ui" ? window.NekoUiKit : modules[name];
"use strict";Object.defineProperty(exports, "__esModule", {value: true}); function _interopRequireDefault(obj) { return obj && obj.__esModule ? obj : { default: obj }; } function _nullishCoalesce(lhs, rhsFn) { if (lhs != null) { return lhs; } else { return rhsFn(); } } function _optionalChain(ops) { let lastAccessLHS = undefined; let value = ops[0]; let i = 1; while (i < ops.length) { const op = ops[i]; const fn = ops[i + 1]; i += 2; if ((op === 'optionalAccess' || op === 'optionalCall') && value == null) { return undefined; } if (op === 'access' || op === 'optionalAccess') { lastAccessLHS = value; value = fn(value); } else if (op === 'call' || op === 'optionalCall') { value = fn((...args) => value.call(lastAccessLHS, ...args)); lastAccessLHS = undefined; } } return value; }var _pluginui = require('@neko/plugin-ui');
var _panel = require('./panel'); var _panel2 = _interopRequireDefault(_panel);
var _tactics = require('./tactics'); var _tactics2 = _interopRequireDefault(_tactics);
var _desktopdock = require('./desktop-dock');
var _tacticskit = require('./tactics-kit');
var _tacticstypes = require('./tactics-types');

















function MatchControls({ companion, ended, compact }) {
  const { state, actions, t } = companion
  const control = actions.find(action => action.id === "companion_control")
  const vision = actions.find(action => action.id === "companion_vision")
  const answer = actions.find(action => action.id === "answer_launch_invitation")
  if (!control || !state) return null
  if (state.match_needs_confirmation) {
    return (
      h(Fragment, null
        , h(_pluginui.ActionButton, { action: control, values: { action: "resume_match" },}, t("panel.resumeMatch"))
        , h(_pluginui.ActionButton, { action: control, values: { action: "new_match" }, tone: "default", confirm: t("panel.newMatchConfirm"),}
          , t("panel.newMatch")
        )
      )
    )
  }
  const invitation = state.mode !== "watching" && state.launch_invitation
  if (invitation && answer) {
    return (
      h(Fragment, null
        , h(_pluginui.ActionButton, { action: answer, values: { token: invitation, decision: "watch", show_panel: true },}
          , t("panel.acceptAndWatch")
        )
        , h(_pluginui.ActionButton, { action: answer, values: { token: invitation, decision: "accept", show_panel: true }, tone: "default",}
          , t("panel.acceptQuietly")
        )
        , h(_pluginui.ActionButton, { action: answer, values: { token: invitation, decision: "skip" }, tone: "default",}
          , t("panel.skipInvite")
        )
      )
    )
  }
  if (ended) {
    return (
      h(Fragment, null
        , state.mode === "watching" && (
          h(_pluginui.ActionButton, { action: control, values: { action: "quiet" }, tone: "default",}, t("panel.pauseWatching"))
        )
        , h(_pluginui.ActionButton, { action: control, values: { action: "new_match" }, confirm: t("panel.newMatchConfirm"),}
          , t("panel.newMatch")
        )
      )
    )
  }
  return (
    h(Fragment, null
      , state.mode === "idle" && (
        h(_pluginui.ActionButton, { action: control, values: { action: "start" }, tone: "default",}, t("mode.quiet.label"))
      )
      , state.mode !== "idle" && vision && _optionalChain([state, 'access', _ => _.vision_tokens, 'optionalAccess', _2 => _2.look]) && !state.look_pending && (
        h(_pluginui.ActionButton, { action: vision, values: { action: "look", token: state.vision_tokens.look },
          confirm: state.mode === "watching" ? undefined : t("desktop.lookConfirm"), tone: "default",}
          , t(compact ? "desktop.look" : "panel.look")
        )
      )
      , state.mode === "watching" ? (
        h(_pluginui.ActionButton, { action: control, values: { action: "quiet" }, tone: "default",}, t(compact ? "desktop.pause" : "panel.pauseWatching"))
      ) : vision && _optionalChain([state, 'access', _3 => _3.vision_tokens, 'optionalAccess', _4 => _4.watch]) && !state.look_pending && (
        h(_pluginui.ActionButton, { action: vision, values: { action: "watch", token: state.vision_tokens.watch }, confirm: t("panel.watchConfirm"),}
          , t("mode.watching.label")
        )
      )
    )
  )
}

 function Desktop({ client, overlay = false }) {
  const [snapshot, setSnapshot] = _pluginui.useState.call(void 0, client.snapshot)
  const [selected, setSection] = _pluginui.useState("match")
  const [refreshing, setRefreshing] = _pluginui.useState.call(void 0, false)
  const [savingMouse, setSavingMouse] = _pluginui.useState.call(void 0, false)
  const [mouseError, setMouseError] = _pluginui.useState.call(void 0, "")
  const { companion, tactics, connected, error } = snapshot
  const dock = _desktopdock.usePanelWindow.call(void 0, tactics, connected, overlay)
  const [focusFigures, setFocusFigures] = _pluginui.useState.call(void 0, false)
  const [holding, setHolding] = _pluginui.useState.call(void 0, false)
  const [figureNotice, setFigureNotice] = _pluginui.useState.call(void 0, "")
  const [quickHex, setQuickHex] = _pluginui.useState.call(void 0, false)
  const figures = _optionalChain([tactics, 'access', _5 => _5.state, 'optionalAccess', _6 => _6.figures])
  const ready3D = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(_optionalChain([figures, 'optionalAccess', _7 => _7.until_ms]), () => ( 0))) && _optionalChain([figures, 'optionalAccess', _8 => _8.status]) === "ready" && !!_optionalChain([figures, 'access', _9 => _9.positions, 'optionalAccess', _10 => _10.length])
  const fresh3D = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(_optionalChain([figures, 'optionalAccess', _11 => _11.live_until_ms]), () => ( 0))) && ready3D && !_optionalChain([figures, 'optionalAccess', _12 => _12.held])
  const choosing = _tacticskit.useReadingVisible.call(void 0, _nullishCoalesce(_optionalChain([tactics, 'access', _13 => _13.state, 'optionalAccess', _14 => _14.augment_panel, 'optionalAccess', _15 => _15.until_ms]), () => ( 0))) && _optionalChain([tactics, 'access', _16 => _16.state, 'optionalAccess', _17 => _17.local_board, 'optionalAccess', _18 => _18.status]) === "augments"
  const navigation = [
    ..._tacticstypes.sections.filter(id => !connected || tactics.actions.some(action => action.id === _tacticstypes.sectionAction[id])),
    "companion",
  ]
  const section = navigation.includes(selected) ? selected : navigation[0]
  const t = tactics.t
  const role = _nullishCoalesce(_optionalChain([companion, 'access', _19 => _19.state, 'optionalAccess', _20 => _20.role]), () => ( "Yui"))
  const mode = _nullishCoalesce(_optionalChain([companion, 'access', _21 => _21.state, 'optionalAccess', _22 => _22.mode]), () => ( "idle"))
  const label = (id) => t(id === "companion" ? "desktop.companion" : `tactics.section.${id}`)
  const gameStatus = _optionalChain([companion, 'access', _23 => _23.state, 'optionalAccess', _24 => _24.board_window_available])
    ? "panel.boardDetected"
    : _optionalChain([companion, 'access', _25 => _25.state, 'optionalAccess', _26 => _26.game_detected]) ? "panel.launcherDetected" : "panel.gameNotDetected"
  // The companion panel does not poll inside this window, so refresh faster while a prompt waits for the player.
  const pending = companion.state
  const positionControl = companion.actions.find(action => action.id === "companion_control")
  const mouseAction = _optionalChain([pending, 'optionalAccess', _27 => _27.mouse_always_pass]) ? "pass_mouse" : "auto_mouse"
  const voice = _optionalChain([pending, 'optionalAccess', _28 => _28.voice])
  const persona = _optionalChain([pending, 'optionalAccess', _29 => _29.personas, 'optionalAccess', _30 => _30.find, 'call', _31 => _31(item => item.id === pending.persona)])
  const catalogue = _optionalChain([pending, 'optionalAccess', _32 => _32.catalogue])
  const activePrompt = _optionalChain([pending, 'optionalAccess', _33 => _33.match_needs_confirmation]) || (mode !== "watching" && _optionalChain([pending, 'optionalAccess', _34 => _34.launch_invitation]))
  const lookStatus = _optionalChain([pending, 'optionalAccess', _35 => _35.look_status])
    ? t(`look.${pending.look_status}`, { role, defaultValue: t("panel.waitingForBoard") })
    : _optionalChain([pending, 'optionalAccess', _36 => _36.look_feedback])
  const needsFastRefresh = Boolean(
    _optionalChain([pending, 'optionalAccess', _37 => _37.look_pending]) || _optionalChain([pending, 'optionalAccess', _38 => _38.look_status]) === "sent" || _optionalChain([pending, 'optionalAccess', _39 => _39.launch_invitation]) || _optionalChain([pending, 'optionalAccess', _40 => _40.position_seconds])
    || _optionalChain([voice, 'optionalAccess', _41 => _41.connection]) === "connected" || _optionalChain([voice, 'optionalAccess', _42 => _42.connection]) === "connecting" || (voice && voice.activity !== "idle")
    || _optionalChain([pending, 'optionalAccess', _43 => _43.match_needs_confirmation]) || _optionalChain([pending, 'optionalAccess', _44 => _44.waiting_for_board]) || _optionalChain([pending, 'optionalAccess', _45 => _45.event_narration, 'optionalAccess', _46 => _46.pending_count])
    || (mode === "watching" && (dock.layout !== "full" || section === "match" || section === "equipment")),
  )

  _pluginui.useEffect.call(void 0, () => client.subscribe(setSnapshot), [client])
  _pluginui.useEffect.call(void 0, () => {
    window.scrollTo(0, 0)
    _optionalChain([document, 'access', _47 => _47.querySelector, 'call', _48 => _48(".jcc-nav-button.is-active"), 'optionalAccess', _49 => _49.scrollIntoView, 'call', _50 => _50({ block: "nearest", inline: "nearest" })])
  }, [section])
  _pluginui.useEffect.call(void 0, () => {
    if (!focusFigures || dock.layout !== "full" || section !== "match") return
    const timer = setTimeout(() => {
      _optionalChain([document, 'access', _51 => _51.querySelector, 'call', _52 => _52(".jcc-figures"), 'optionalAccess', _53 => _53.scrollIntoView, 'call', _54 => _54({ block: "start" })])
      setFocusFigures(false)
    }, 100)
    return () => clearTimeout(timer)
  }, [focusFigures, dock.layout, section])
  _pluginui.useEffect.call(void 0, () => {
    const refresh = () => {
      if (document.visibilityState === "visible") void client.refresh().catch(() => {})
    }
    const timer = setInterval(refresh, _optionalChain([pending, 'optionalAccess', _55 => _55.position_seconds]) ? 1000 : needsFastRefresh ? 2000 : 5000)
    document.addEventListener("visibilitychange", refresh)
    return () => {
      clearInterval(timer)
      document.removeEventListener("visibilitychange", refresh)
    }
  }, [client, needsFastRefresh, Boolean(_optionalChain([pending, 'optionalAccess', _56 => _56.position_seconds]))])

  async function changeMouseMode(action) {
    if (!positionControl || savingMouse || action === mouseAction) return
    setSavingMouse(true)
    setMouseError("")
    try {
      await companion.api.call(positionControl.id, { action })
      await client.refresh()
    } catch (problem) {
      setMouseError(problem instanceof Error ? problem.message : t("panel.actionFailed"))
    } finally {
      setSavingMouse(false)
    }
  }

  async function refresh() {
    setRefreshing(true)
    try {
      await client.refresh()
    } catch (e) {
      // The shared connection state supplies the error and retry message.
    } finally {
      setRefreshing(false)
    }
  }

  async function openFigures() {
    if (holding || dock.busy) return
    setHolding(true)
    setFigureNotice("")
    try {
      if (fresh3D && _optionalChain([figures, 'optionalAccess', _57 => _57.token]) && tactics.actions.some(action => action.id === "tactics_figure_edit")) {
        await tactics.api.call("tactics_figure_edit", { token: figures.token, operation: "hold" })
        await tactics.api.refresh()
      }
      setSection("match")
      setFocusFigures(true)
      setQuickHex(false)
      await dock.change("full")
    } catch (err) {
      setFigureNotice(err instanceof Error ? err.message : t("panel.actionFailed"))
      await client.refresh().catch(() => {})
    } finally {
      setHolding(false)
    }
  }

  if (dock.layout !== "full") {
    const strip = dock.layout === "strip"
    const message = error || dock.notice || (activePrompt ? t(_optionalChain([pending, 'optionalAccess', _58 => _58.match_needs_confirmation]) ? "panel.confirmMatch" : "panel.invite") : "")
    const showFacts = connected && !_optionalChain([pending, 'optionalAccess', _59 => _59.match_needs_confirmation]) && !_optionalChain([tactics, 'access', _60 => _60.state, 'optionalAccess', _61 => _61.match_needs_confirmation])
    return (
      h('main', { className: "jcc-dock", 'data-layout': dock.layout,}
        , h('header', { className: "jcc-dock-header",}
          , h('div', { className: "jcc-dock-role",}
            , h('img', { src: "./spark-idol.webp", width: 26, height: 26, alt: "",} )
            , h('strong', null, role)
            , h('span', { 'data-online': connected ? "true" : "false",}, t(connected ? `mode.${mode}.label` : "desktop.retry"))
          )
          , dock.controls
        )
        , showFacts && (strip || (!quickHex && !choosing) || !!activePrompt) && h(_desktopdock.DockMetrics, { state: _nullishCoalesce(tactics.state, () => ( {})), t: t,} )
        , (!strip || !showFacts) && h('section', { className: "jcc-dock-feed", role: "status",}
          , message && h('p', { className: "jcc-dock-note", 'data-warning': "true",}, message)
          , figureNotice && h('p', { className: "jcc-dock-note", 'data-warning': "true",}, figureNotice)
          , showFacts && !activePrompt && h(Fragment, null
            , _optionalChain([pending, 'optionalAccess', _62 => _62.look_failed]) && h('p', { className: "jcc-dock-note", 'data-warning': "true",}, t("look.failed", { message: _nullishCoalesce(lookStatus, () => ( "")) }))
            , quickHex ? h(_desktopdock.QuickHex, { tactics: tactics,} ) : h(_desktopdock.DockTips, { state: _nullishCoalesce(tactics.state, () => ( {})), t: t, watching: mode === "watching",} )
          )
        )
        , !strip && h('footer', { className: "jcc-dock-controls",}
          , connected ? h(Fragment, null
            , h(MatchControls, { companion: companion, compact: true, ended: Boolean(_optionalChain([tactics, 'access', _63 => _63.state, 'optionalAccess', _64 => _64.match_outcome])),} )
            , !activePrompt && navigation.includes("lineup") && h('button', { type: "button", disabled: dock.busy,
              className: "jcc-dock-guides", onClick: () => {
                setSection("lineup")
                setQuickHex(false)
                void dock.change("full")
              },}, t("tactics.section.lineup"))
            , !activePrompt && navigation.includes("library") && h('button', { type: "button", className: "jcc-dock-lookup",
              onClick: () => setQuickHex(!quickHex),}, t(quickHex ? "desktop.backBoard" : "desktop.hex"))
            , !activePrompt && !_optionalChain([tactics, 'access', _65 => _65.state, 'optionalAccess', _66 => _66.match_outcome]) && h('button', { type: "button", disabled: dock.busy || holding,
              className: "jcc-dock-figures", 'data-ready': ready3D ? "true" : "false", title: t(ready3D ? "tactics.figureTitle" : "tactics.figureHint"),
              onClick: openFigures,}, t("desktop.figures"), fresh3D ? ` · ${_optionalChain([figures, 'optionalAccess', _67 => _67.positions, 'optionalAccess', _68 => _68.length])}` : "")
          ) : h('button', { type: "button", disabled: refreshing, onClick: refresh,}, t("desktop.retry"))
        )
      )
    )
  }

  return (
    h('div', { className: "jcc-workspace", 'data-section': section,}
      , h('header', { className: "jcc-topbar",}
        , h('div', { className: "jcc-brand",}
          , h('img', { className: "jcc-brand-mark", src: "./spark-idol.webp", width: 42, height: 42, alt: "",} )
          , h('div', null
            , h('strong', null, t("desktop.title"))
            , h('span', null, t("desktop.subtitle", { role }))
          )
        )
        , h('nav', { className: "jcc-navigation", 'aria-label': t("desktop.navigation"),}
          , navigation.map(id => (
            h('button', {
              key: id,
              type: "button",
              className: section === id ? "jcc-nav-button is-active" : "jcc-nav-button",
              'aria-current': section === id ? "page" : undefined,
              onClick: () => setSection(id),}

              , h('span', { 'aria-hidden': "true", className: `jcc-icon jcc-icon-${id}`,} )
              , label(id)
            )
          ))
        )
        , h('div', { className: "jcc-companion-status",}
          , h('span', { className: connected ? "jcc-connection is-connected" : "jcc-connection",}
            , t(connected ? "desktop.connected" : "desktop.disconnected")
          )
          , connected && (
            h(Fragment, null
              , h('strong', null, role)
              , persona && h('span', null, t(`persona.${persona.id}.label`, { defaultValue: persona.label }))
              , h('span', null, t(`mode.${mode}.label`))
              , h('span', null, t(gameStatus))
            )
          )
        )
      )
      , h('main', { className: "jcc-main", id: "jcc-main",}
        , h('header', { className: "jcc-toolbar",}
          , h('div', null
            , h('h1', null, label(section))
            , connected && voice && (
              h('div', { className: "jcc-toolbar-voice", role: "status", 'data-connection': voice.connection,}
                , h('span', null, t(`panel.voiceConnection.${voice.connection}`))
                , voice.activity !== "idle" && h('strong', null, t(`panel.voiceActivity.${voice.activity}`))
                , section !== "companion" && mode === "watching" && voice.connection === "connected" && !voice.receipts && (
                  h('span', null, t("panel.voiceWatchPaused"))
                )
                , section !== "companion" && _optionalChain([pending, 'optionalAccess', _69 => _69.last_board_source]) && (
                  h('span', null, t(pending.last_board_source === "shared" ? "panel.sharedBoard" : "panel.windowBoard", {
                    seconds: _nullishCoalesce(pending.last_board_age, () => ( 0)),
                  }))
                )
              )
            )
            , connected && catalogue && (
              h('span', { className: "jcc-toolbar-season",}
                , catalogue.season, " · "  , catalogue.version
                , (catalogue.stale || Boolean(_optionalChain([catalogue, 'access', _70 => _70.issues, 'optionalAccess', _71 => _71.length]))) && (
                  h('button', { type: "button", onClick: () => setSection("library"),}, t("desktop.catalogueWarning"))
                )
              )
            )
          )
          , h('div', { className: "jcc-toolbar-actions",}
            , dock.controls
            , connected && section !== "companion" && !activePrompt && (
              h(MatchControls, { companion: companion, ended: Boolean(_optionalChain([tactics, 'access', _72 => _72.state, 'optionalAccess', _73 => _73.match_outcome])),} )
            )
            , connected && section !== "companion" && positionControl && _optionalChain([pending, 'optionalAccess', _74 => _74.mouse_assist]) && !pending.mouse_passthrough_issue && (
              pending.position_seconds ? (
                h(_pluginui.ActionButton, { action: positionControl, tone: "primary", values: { action: "finish_position" },}
                  , t("panel.finishPosition", { seconds: pending.position_seconds })
                )
              ) : (
                h(_pluginui.SegmentedControl, { value: mouseAction, disabled: savingMouse, onChange: changeMouseMode,
                  options: [
                    { value: "auto_mouse", label: t("panel.directMouse") },
                    { value: "pass_mouse", label: t("panel.passMouse") },
                  ],} )
              )
            )
            , h('button', { type: "button", className: "jcc-refresh", disabled: refreshing, onClick: refresh,
              title: t(refreshing ? "desktop.refreshing" : "panel.refresh"), 'aria-label': t("panel.refresh"),}
              , h('span', { className: "jcc-icon jcc-icon-refresh" , 'aria-hidden': "true",} )
            )
          )
        )
        , connected && section !== "companion" && (_optionalChain([pending, 'optionalAccess', _75 => _75.position_seconds]) || _optionalChain([pending, 'optionalAccess', _76 => _76.position_active])) && (
          h('div', { className: "jcc-feedback", role: "status",}, t("panel.moving"))
        )
        , (error || mouseError || dock.notice) && (
          h('div', { className: "jcc-connection-error",}
            , h(_pluginui.Alert, { tone: "warning", message: error || mouseError || dock.notice,} )
          )
        )
        , connected && section !== "companion" && activePrompt && (
          h('div', { className: "jcc-urgent", role: "status",}
            , h('strong', null, t(_optionalChain([pending, 'optionalAccess', _77 => _77.match_needs_confirmation]) ? "panel.confirmMatch" : "panel.invite"))
            , h('div', { className: "jcc-toolbar-actions",}, h(MatchControls, { companion: companion,} ))
          )
        )
        , connected && section !== "companion" && !activePrompt && (lookStatus || _optionalChain([pending, 'optionalAccess', _78 => _78.look_pending]) || _optionalChain([pending, 'optionalAccess', _79 => _79.mouse_passthrough_issue])) && (
          h('div', { className: "jcc-feedback", role: "status",}
            , _optionalChain([pending, 'optionalAccess', _80 => _80.mouse_passthrough_issue])
              ? t(`mouse.${pending.mouse_passthrough_issue}`)
              : _optionalChain([pending, 'optionalAccess', _81 => _81.look_failed]) ? t("look.failed", { message: lookStatus }) : lookStatus || t("panel.waitingForBoard")
            , h(_pluginui.Button, { tone: "default", onClick: () => setSection("companion"),}, t("desktop.companion"))
          )
        )
        , h('div', { className: "jcc-content", inert: connected ? undefined : true,}
          , section === "companion"
            ? h(_panel2.default, { ...companion, desktop: true,} )
            : h(_tactics2.default, { ...tactics, workspace: { section, onSectionChange: setSection },} )

        )
      )
    )
  )
} exports.default = Desktop;

return module.exports;
})();
window.JccPanels = { Desktop: modules["./desktop"].default };
})();

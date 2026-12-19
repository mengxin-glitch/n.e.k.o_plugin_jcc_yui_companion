import {
  ActionButton,
  Alert,
  Button,
  Card,
  FileDownload,
  Columns,
  Heading,
  Inline,
  Page,
  RefreshButton,
  Stack,
  StatCard,
  StatusBadge,
  Text,
  useEffect,
  useState,
} from "@neko/plugin-ui"
import type { PluginSurfaceProps } from "@neko/plugin-ui"

const chatModes = ["auto", "game", "daily"] as const

type PersonaOption = { id: string; label: string; approach?: string; preview: string }
type RecentEvent = {
  type: string
  priority: "critical" | "normal"
  summary: string
  source: string
}
type FactProvenance = { source: string; age_seconds: number }
type EventNarrationState = {
  settings?: { preview: boolean; muted_events: string[] }
  event_types?: string[]
  pending_count: number
  pending_priority?: "critical" | "normal" | null
  deferred_count: number
  dropped_duplicates: number
  last_decision?: { action: string } | null
  last_outcome?: { status: "previewed" | "submitted" | "retry_wait" | "failed"; summaries: string[] } | null
}
type ChatMode = typeof chatModes[number]
type CatalogueIssue = { resource: string; status: "stale" | "unavailable"; checked_at?: string }
type DisplayMode = "normal" | "focus" | "fullscreen"
type CompanionState = {
  voice?: { connection: string; activity: string; receipts: boolean }
  live?: {
    in_progress: number
    background_queries?: number
    last_tool_call_seconds_ago: number | null
    recent: { tool: string; status: string; seconds: number | null }[]
  }
  dedicated_panel_available?: boolean
  mode?: "idle" | "quiet" | "watching"
  look_pending?: boolean
  look_status?: string
  look_failed?: boolean
  look_feedback?: string
  vision_acknowledged?: boolean
  sharing_supported?: boolean
  local_test?: string
  local_board?: { status: string }
  last_board_source?: "shared" | "window"
  last_board_age?: number
  vision_tokens?: { look: string; watch: string }
  match_needs_confirmation?: boolean
  match_confirmation_round?: string | null
  waiting_for_board?: boolean
  watch_expired?: boolean
  mouse_assist?: boolean
  mouse_always_pass?: boolean
  position_seconds?: number
  position_active?: boolean
  mouse_passthrough?: boolean
  mouse_passthrough_issue?: "host_layout" | "failed"
  invite_on_launch?: boolean
  launch_invitation?: string
  game_detected?: boolean
  game_chat?: { preference: ChatMode; active: boolean; detection_available: boolean; game?: { name: string } | null }
  board_window_available?: boolean
  game_installation?: {
    status: "board_available" | "launcher_only" | "not_found" | "configured_missing" | "unsupported" | "checking" | "unavailable"
  }
  match_facts?: { round?: string; health?: number; gold?: number; level?: number }
  match_fact_provenance?: Partial<Record<"round" | "health" | "gold" | "level", FactProvenance>>
  match_revision?: number
  recent_events?: RecentEvent[]
  recent_event_age_seconds?: number
  event_narration?: EventNarrationState
  persona?: string
  personas?: PersonaOption[]
  role?: string
  catalogue?: { season: string; version: string; checked_at: string; stale: boolean; issues?: CatalogueIssue[] } | null
  equipment_catalogue?: { status: "checking" | "current" | "stale" | "unavailable"; version?: string; checked_at?: string }
}

export default function Panel(props: PluginSurfaceProps<CompanionState> & { desktop?: boolean }) {
  const { state, actions, t } = props
  const [error, setError] = useState("")
  const [displayMode, setDisplayMode] = useState<DisplayMode>("normal")
  const control = actions.find((action) => action.id === "companion_control")
  const localTest = actions.find((action) => action.id === "test_local_board")
  const vision = actions.find((action) => action.id === "companion_vision")
  const invitation = actions.find((action) => action.id === "set_launch_invitation")
  const answerInvitation = actions.find((action) => action.id === "answer_launch_invitation")
  const changePersona = actions.find((action) => action.id === "set_companion_persona")
  const changeChatMode = actions.find((action) => action.id === "set_game_chat_mode")
  const changeNarration = actions.find((action) => action.id === "set_event_narration")
  const narration = state?.event_narration
  const narrationSettings = narration?.settings
  const toolStatus: Record<string, string> = {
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
  const statusLabel = (status: string) => {
    if (status.startsWith("invalid_") || status === "unknown_action") return t("panel.toolStatus.invalid")
    return Object.prototype.hasOwnProperty.call(toolStatus, status) ? toolStatus[status] : t("panel.toolStatus.other")
  }
  const personas = state?.personas ?? []
  const currentPersona = personas.find((persona) => persona.id === state?.persona)
  const equipment = state?.equipment_catalogue
  const mode = control ? state?.mode : undefined
  const gameChat = changeChatMode ? state?.game_chat : undefined
  const active = mode === "quiet" || mode === "watching"
  const matchNeedsConfirmation = state?.match_needs_confirmation === true
  const inviteToken = mode !== "watching" && !matchNeedsConfirmation && answerInvitation ? state?.launch_invitation : undefined
  const canStartWatching = !matchNeedsConfirmation && (mode === "idle" || mode === "quiet")
  const watchAction = inviteToken ? answerInvitation : canStartWatching && state?.vision_tokens?.watch ? vision : undefined
  const facts = state?.match_facts ?? {}
  const statusTone = mode === "watching" ? "success" : mode === "quiet" ? "info" : "default"
  const gameWindowStatus = state?.board_window_available
    ? "panel.boardDetected"
    : state?.game_detected
      ? "panel.launcherDetected"
      : "panel.gameNotDetected"
  const gameWindowTone = state?.board_window_available ? "success" : state?.game_detected ? "info" : "default"
  const installation = state?.board_window_available ? undefined : state?.game_installation
  const installationTone = installation?.status === "board_available"
    ? "success"
    : installation?.status === "launcher_only" || installation?.status === "configured_missing" ? "warning" : "default"
  const dedicatedUrl = !props.desktop && state?.dedicated_panel_available && props.host?.origin
    ? new URL(`/plugin/${encodeURIComponent(props.plugin.id)}/ui/`, props.host.origin)
    : undefined
  dedicatedUrl?.searchParams.set("locale", props.locale)

  let statusMessage = mode ? t(`mode.${mode}.hint`) : t("panel.startPlugin")
  if (matchNeedsConfirmation) {
    statusMessage = state?.match_confirmation_round
      ? t("panel.confirmEarlierRound", { round: state.match_confirmation_round })
      : t("panel.confirmMatch")
  } else if (inviteToken) {
    statusMessage = t("panel.invite")
  } else if (state?.waiting_for_board) {
    statusMessage = t("panel.waitingForBoard")
  } else if (state?.look_status) {
    statusMessage = t(`look.${state.look_status}`, {
      role: state.role ?? "Yui", defaultValue: t("panel.waitingForBoard"),
    })
    if (state.look_failed) statusMessage = t("look.failed", { message: statusMessage })
  } else if (state?.look_pending || state?.look_feedback) {
    statusMessage = state.look_feedback ?? t("panel.waitingForBoard")
  } else if (state?.local_board?.status === "lobby") {
    statusMessage = t("panel.lobby")
  } else if (installation?.status === "configured_missing") {
    statusMessage = t("panel.installationHint.configured_missing")
  } else if (mode === "idle" && state?.invite_on_launch && !state.board_window_available) {
    statusMessage = installation?.status === "launcher_only"
      ? t("panel.installationHint.launcher_only")
      : t(state.game_detected ? "panel.waitingForBoardWindow" : "panel.waitingForGameWindow")
  }

  const monitorStatus = mode !== undefined && (
    mode !== "idle" || state?.invite_on_launch === true || state?.look_pending === true || Boolean(state?.position_seconds)
    || Boolean(state?.look_status) || equipment?.status === "checking" || matchNeedsConfirmation
    || gameChat?.preference === "auto"
  )
  const showError = (problem: Error) => setError(problem.message || t("panel.actionFailed"))
  const clearError = () => setError("")
  const personaLabel = (persona: PersonaOption) => t(`persona.${persona.id}.label`, { defaultValue: persona.label })
  const sourceLabel = (source: string) => t(`panel.source.${source}`, { defaultValue: source })
  const latestFact = Object.values(state?.match_fact_provenance ?? {})
    .sort((left, right) => left.age_seconds - right.age_seconds)[0]
  // Show check times in the plugin language rather than the browser default.
  const formatTime = (value?: string) => {
    const date = value ? new Date(value) : undefined
    if (!date || Number.isNaN(date.getTime())) return ""
    try {
      return date.toLocaleString(props.locale)
    } catch {
      return date.toLocaleString()
    }
  }

  useEffect(() => {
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

  useEffect(() => {
    if (!monitorStatus || props.desktop) return
    let refreshing = false
    const timer = setInterval(async () => {
      if (refreshing) return
      refreshing = true
      try {
        await props.api.refresh()
      } catch {
        // The next tick can refresh again after a transient host failure.
      } finally {
        refreshing = false
      }
    }, state?.position_seconds ? 1000 : 2000)
    return () => clearInterval(timer)
  }, [props.api, monitorStatus, props.desktop, Boolean(state?.position_seconds)])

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
    <Page title={props.desktop ? undefined : t("panel.title")} subtitle={props.desktop ? undefined : t("panel.subtitle")}>
      <Stack gap={16}>
        <Card>
          <Stack gap={14}>
            <Inline gap={10} wrap align="center" justify="space-between">
              <Inline gap={10} wrap align="center">
                <StatusBadge tone={statusTone}>{mode ? t(`mode.${mode}.label`) : t("panel.waiting")}</StatusBadge>
                {gameChat && (
                  <StatusBadge tone={gameChat.active ? "info" : "default"}>
                    {t(gameChat.active ? "gameChat.activeGame" : "gameChat.activeDaily")}
                    {gameChat.active && gameChat.game?.name && ` · ${gameChat.game.name}`}
                  </StatusBadge>
                )}
                <StatusBadge tone={gameWindowTone}>
                  {t(gameWindowStatus)}
                </StatusBadge>
                {installation && installation.status !== "unsupported" && (
                  <StatusBadge tone={installationTone}>
                    {t(`panel.installation.${installation.status}`)}
                  </StatusBadge>
                )}
                {state?.position_seconds || state?.position_active
                  ? <StatusBadge tone="info">{t("panel.moving")}</StatusBadge>
                  : state?.mouse_passthrough && <StatusBadge tone="success">
                      {t(state.mouse_always_pass ? "panel.mouseReady" : "panel.dragReady")}
                    </StatusBadge>}
                {state?.role && <Text>{t("panel.role", { role: state.role })}</Text>}
              </Inline>
              <Inline gap={8} wrap>
                {dedicatedUrl && <FileDownload href={dedicatedUrl.href} label={t("panel.openTacticsBrowser")} tone="default" />}
                {!props.desktop && <Button tone={displayMode !== "normal" ? "success" : "default"} onClick={toggleFocusMode}>
                  {t(displayMode === "normal" ? "panel.openFocus" : "panel.exitFocus")}
                </Button>}
                {!props.desktop && <RefreshButton label={t("panel.refresh")} onRefresh={clearError} onError={showError} />}
              </Inline>
            </Inline>

            <Heading>{t("panel.companionTitle")}</Heading>
            {!props.desktop && control && !dedicatedUrl && <Text>{t("panel.dedicatedUnavailable")}</Text>}
            {matchNeedsConfirmation ? (
              <Alert tone="warning" message={statusMessage} />
            ) : (
              <Text>{statusMessage}</Text>
            )}
            {state?.watch_expired && mode === "quiet" && (
              <Alert tone="info" message={t("panel.watchExpired")} />
            )}
            {state?.last_board_source ? (
              <Text>{t(state.last_board_source === "shared" ? "panel.sharedBoard" : "panel.windowBoard", {
                seconds: state.last_board_age ?? 0,
              })}</Text>
            ) : mode === "watching" && (
              <Text>{t(state?.sharing_supported === false ? "panel.windowOnly" : "panel.awaitBoard")}</Text>
            )}
            {state?.mouse_passthrough_issue && (
              <Alert tone="warning" message={t(`mouse.${state.mouse_passthrough_issue}`)} />
            )}
            {(watchAction || active) && !state?.vision_acknowledged && (
              <Alert tone="info" message={t("panel.visionNotice")} />
            )}

            <Inline gap={8} wrap>
              {watchAction && (
                <ActionButton
                  action={watchAction}
                  values={inviteToken ? { token: inviteToken, decision: "watch", show_panel: true } : { action: "watch", token: state?.vision_tokens?.watch }}
                  confirm={inviteToken ? undefined : t("panel.watchConfirm")}
                  tone="primary"
                  onResult={clearError}
                  onError={showError}
                >
                  {t(inviteToken ? "panel.acceptAndWatch" : "mode.watching.label")}
                </ActionButton>
              )}
              {answerInvitation && inviteToken && (
                <>
                  <ActionButton
                    action={answerInvitation}
                    values={{ token: inviteToken, decision: "accept", show_panel: true }}
                    onResult={clearError}
                    onError={showError}
                  >
                    {t("panel.acceptQuietly")}
                  </ActionButton>
                  <ActionButton
                    action={answerInvitation}
                    values={{ token: inviteToken, decision: "skip" }}
                    onResult={clearError}
                    onError={showError}
                  >
                    {t("panel.skipInvite")}
                  </ActionButton>
                </>
              )}
              {control && mode === "idle" && !inviteToken && !matchNeedsConfirmation && (
                <ActionButton action={control} values={{ action: "start" }} onResult={clearError} onError={showError}>
                  {t("mode.quiet.label")}
                </ActionButton>
              )}
              {control && active && !inviteToken && !matchNeedsConfirmation && (
                <>
                  {vision && state?.vision_tokens?.look && (
                    <ActionButton
                      action={vision}
                      values={{ action: "look", token: state.vision_tokens.look }}
                      confirm={mode === "watching" ? undefined : t("desktop.lookConfirm")}
                      tone="primary"
                      onResult={clearError}
                      onError={showError}
                    >
                      {t("panel.look")}
                    </ActionButton>
                  )}
                  {mode === "watching" && (
                    <ActionButton action={control} values={{ action: "quiet" }} onResult={clearError} onError={showError}>
                      {t("panel.pauseWatching")}
                    </ActionButton>
                  )}
                  <ActionButton
                    action={control}
                    values={{ action: "new_match" }}
                    confirm={t("panel.newMatchConfirm")}
                    onResult={clearError}
                    onError={showError}
                  >
                    {t("panel.newMatch")}
                  </ActionButton>
                  <ActionButton
                    action={control}
                    values={{ action: "stop" }}
                    confirm={t("panel.stopConfirm")}
                    onResult={clearError}
                    onError={showError}
                  >
                    {t("panel.stop")}
                  </ActionButton>
                </>
              )}
              {control && state?.mouse_assist && (state.mouse_always_pass || state.position_seconds) && !state.mouse_passthrough_issue && (
                <ActionButton
                  action={control}
                  values={{ action: state.position_seconds ? "finish_position" : "adjust_position" }}
                  tone={state.position_seconds ? "primary" : "default"}
                  onResult={clearError}
                  onError={showError}
                >
                  <span className="jcc-move-label">
                    {props.desktop && <span aria-hidden="true" className={state.position_seconds ? "jcc-icon jcc-icon-done" : "jcc-icon jcc-icon-move"} />}
                    {state.position_seconds
                      ? t("panel.finishPosition", { seconds: state.position_seconds })
                      : t("panel.adjustPosition")}
                  </span>
                </ActionButton>
              )}
              {control && state && !state.position_seconds && !state.mouse_passthrough_issue && (
                <ActionButton
                  action={control}
                  values={{ action: state.mouse_assist && !state.mouse_always_pass ? "pass_mouse" : "auto_mouse" }}
                  onResult={clearError}
                  onError={showError}
                >
                  {t(state.mouse_assist && !state.mouse_always_pass ? "panel.passMouse" : "panel.autoMouse")}
                </ActionButton>
              )}
              {control && state?.mouse_assist && !state.position_seconds && (
                <ActionButton
                  action={control}
                  values={{ action: "restore_mouse" }}
                  onResult={clearError}
                  onError={showError}
                >
                  {t("panel.restoreMouse")}
                </ActionButton>
              )}
              {control && matchNeedsConfirmation && (
                <>
                  <ActionButton action={control} values={{ action: "resume_match" }} tone="primary" onResult={clearError} onError={showError}>
                    {t("panel.resumeMatch")}
                  </ActionButton>
                  <ActionButton
                    action={control}
                    values={{ action: "new_match" }}
                    confirm={t("panel.newMatchConfirm")}
                    onResult={clearError}
                    onError={showError}
                  >
                    {t("panel.newMatch")}
                  </ActionButton>
                </>
              )}
            </Inline>
          </Stack>
        </Card>

        {changeChatMode && gameChat && (
          <Card>
            <Inline gap={12} wrap align="center" justify="space-between">
              <Stack gap={4}>
                <Heading>{t("gameChat.title")}</Heading>
                <Text>{t(
                  gameChat.preference === "auto" && !gameChat.detection_available
                    ? "gameChat.detectionUnavailable"
                    : "gameChat.hint",
                )}</Text>
              </Stack>
              <Inline gap={8} wrap>
                {chatModes.map((option) => (
                  <ActionButton
                    key={option}
                    action={changeChatMode}
                    values={{ game_mode: option }}
                    tone={gameChat.preference === option ? "success" : "default"}
                    onResult={clearError}
                    onError={showError}
                  >
                    {t(`gameChat.${option}`)}
                  </ActionButton>
                ))}
              </Inline>
            </Inline>
          </Card>
        )}

        {state?.voice && (
          <div className="jcc-voice-status" role="status">
            <Inline gap={8} wrap align="center">
              <StatusBadge tone={state.voice.connection === "connected" ? "success" : "default"}>
                {t(`panel.voiceConnection.${state.voice.connection}`)}
              </StatusBadge>
              {state.voice.activity !== "idle" && <strong>{t(`panel.voiceActivity.${state.voice.activity}`)}</strong>}
              {!state.voice.receipts && (
                <Text>{state.mode === "watching" && state.voice.connection === "connected"
                  ? t("panel.voiceWatchHelp")
                  : t("panel.noPlaybackReceipt")}</Text>
              )}
            </Inline>
          </div>
        )}
        {localTest && (
          <Inline gap={8} wrap align="center">
            <ActionButton action={localTest} values={{}} tone="default" onResult={clearError} onError={showError}>
              {t("panel.localTest")}
            </ActionButton>
            {state?.local_test === "ready" && <StatusBadge tone="success">{t("panel.localReady")}</StatusBadge>}
            {state?.local_test === "failed" && <StatusBadge tone="warning">{t("panel.localFailed")}</StatusBadge>}
            {state?.local_test === "checking" && <Text>{t("panel.localChecking")}</Text>}
          </Inline>
        )}
        {state?.live && (
          <details className="jcc-call-history">
            <summary>
              {t("panel.toolActivity")} · {state.live.in_progress
                ? t("panel.toolRunning", { count: state.live.in_progress })
                : state.live.last_tool_call_seconds_ago == null
                  ? t("panel.toolIdle")
                  : t("panel.toolLast", { age: state.live.last_tool_call_seconds_ago })}
            </summary>
            <Stack gap={6}>
              {state.live.recent.slice().reverse().map((turn, index) => (
                <Inline key={`${turn.tool}-${index}`} gap={8} align="center" wrap>
                  <strong>{t(`panel.tool.${turn.tool}`, { defaultValue: turn.tool })}</strong>
                  <Text>{statusLabel(turn.status)}</Text>
                  {turn.seconds != null && <Text>{t("panel.toolDuration", { seconds: turn.seconds })}</Text>}
                </Inline>
              ))}
              {Boolean(state.live.background_queries) && (
                <Text>{t("panel.toolBackground", { count: state.live.background_queries })}</Text>
              )}
              <Text>{t("panel.toolBoundary")}</Text>
            </Stack>
          </details>
        )}
        {Object.keys(facts).length > 0 && <Columns cols={4} minWidth={120}>
          {(["round", "health", "gold", "level"] as const).map((key) => (
            <StatCard
              key={key}
              label={t(`panel.metric.${key}`)}
              value={facts[key] ?? "—"}
            />
          ))}
        </Columns>}
        {latestFact && (
          <Text>
            {t("panel.factSource", {
              source: sourceLabel(latestFact.source),
              age: latestFact.age_seconds,
            })}
          </Text>
        )}

        {state?.recent_events && state.recent_events.length > 0 && (
          <Card>
            <Stack gap={8}>
              <Inline gap={8} align="center" justify="space-between" wrap>
                <Heading>{t("panel.recentEvents")}</Heading>
                {typeof state.match_revision === "number" && (
                  <Text>{t("panel.matchRevision", { revision: state.match_revision })}</Text>
                )}
              </Inline>
              {state.recent_events.map((event, index) => (
                <Inline key={`${event.type}-${index}`} gap={8} align="center" wrap>
                  <StatusBadge tone={event.priority === "critical" ? "warning" : "info"}>
                    {t(`panel.eventPriority.${event.priority}`)}
                  </StatusBadge>
                  <Text>{event.summary}</Text>
                  <Text>{t("panel.eventSource", { source: sourceLabel(event.source) })}</Text>
                </Inline>
              ))}
            </Stack>
          </Card>
        )}
        {narration && (
          <Card>
            <Stack gap={10}>
              <Inline gap={8} align="center" justify="space-between" wrap>
                <Heading>{t("panel.eventNarration")}</Heading>
                <StatusBadge tone={narration.pending_count ? "info" : "default"}>
                  {t(
                    `panel.eventNarration.${narration.last_decision?.action ?? "idle"}`,
                    { defaultValue: t("panel.eventNarration.idle") },
                  )}
                </StatusBadge>
              </Inline>
              <Text>
                {t("panel.eventNarrationSummary", {
                  pending: narration.pending_count,
                  deferred: narration.deferred_count,
                  duplicates: narration.dropped_duplicates,
                })}
              </Text>
              {narration.last_outcome && (
                <Stack gap={4}>
                  <Text>{t(`panel.narrationOutcome.${narration.last_outcome.status}`)}</Text>
                  <Text>{narration.last_outcome.summaries.join(" · ")}</Text>
                </Stack>
              )}
              {changeNarration && narrationSettings && (
                <Stack gap={8}>
                  <Inline gap={8} align="center" wrap>
                    <ActionButton
                      action={changeNarration}
                      values={{ setting: "preview", enabled: !narrationSettings.preview }}
                      tone={narrationSettings.preview ? "info" : "default"}
                      onResult={clearError}
                      onError={showError}
                    >
                      {t(narrationSettings.preview ? "panel.narrationPreviewOn" : "panel.narrationPreviewOff")}
                    </ActionButton>
                    <Text>{t("panel.narrationPreviewHint")}</Text>
                  </Inline>
                  <Inline gap={8} wrap>
                    {narration.event_types?.map((event) => {
                      const enabled = !narrationSettings.muted_events.includes(event)
                      return (
                        <ActionButton
                          key={event}
                          action={changeNarration}
                          values={{ setting: event, enabled: !enabled }}
                          tone={enabled ? "success" : "default"}
                          onResult={clearError}
                          onError={showError}
                        >
                          {t(enabled ? "panel.narrationEventOn" : "panel.narrationEventOff", {
                            event: t(`panel.narrationEvent.${event}`, { defaultValue: event }),
                          })}
                        </ActionButton>
                      )
                    })}
                  </Inline>
                </Stack>
              )}
            </Stack>
          </Card>
        )}

        {invitation && typeof state?.invite_on_launch === "boolean" && (
          <Card>
            <Inline gap={12} wrap align="center" justify="space-between">
              <Stack gap={4}>
                <Heading>{t("panel.inviteTitle")}</Heading>
                <Text>{t("panel.inviteDescription")}</Text>
              </Stack>
              <ActionButton
                action={invitation}
                values={{ enabled: !state.invite_on_launch }}
                tone={state.invite_on_launch ? "success" : "default"}
                onResult={clearError}
                onError={showError}
              >
                {t(state.invite_on_launch ? "panel.disableInvite" : "panel.enableInvite")}
              </ActionButton>
            </Inline>
          </Card>
        )}

        {changePersona && currentPersona && (
          <Card>
            <Stack gap={10}>
              <Heading>{t("panel.personas")}</Heading>
              <Inline gap={8} wrap>
                {personas.map((persona) => (
                  <ActionButton
                    key={persona.id}
                    action={changePersona}
                    values={{ persona: persona.id }}
                    tone={persona.id === currentPersona.id ? "success" : "default"}
                    onResult={clearError}
                    onError={showError}
                  >
                    {personaLabel(persona)}
                  </ActionButton>
                ))}
              </Inline>
              <Text>{t(`persona.${currentPersona.id}.approach`, { defaultValue: currentPersona.approach })}</Text>
              <Text>{t("panel.personaExample", {
                label: personaLabel(currentPersona),
                preview: t(`persona.${currentPersona.id}.preview`, { defaultValue: currentPersona.preview }),
              })}</Text>
            </Stack>
          </Card>
        )}

        <Card>
          <Stack gap={8}>
            <Heading>{t("panel.dataTitle")}</Heading>
            {state?.catalogue
              ? <Text>{t(state.catalogue.stale ? "panel.catalogueStale" : "panel.catalogueVersion", {
                  season: state.catalogue.season,
                  version: state.catalogue.version,
                  time: formatTime(state.catalogue.checked_at),
                })}</Text>
              : <Text>{t("panel.catalogueUnchecked")}</Text>}
            {equipment && <Text>{t(`panel.equipmentCatalogue.${equipment.status}`, {
              version: equipment.version ?? "",
              time: formatTime(equipment.checked_at),
            })}</Text>}
            {control && state?.catalogue?.issues?.filter(({ resource }) => resource !== "equipurl").map((issue) => (
              <Text key={issue.resource}>{t(
                issue.status === "stale" && issue.checked_at ? "panel.catalogueTableStale" : "panel.catalogueTableUnavailable",
                {
                  table: t(`catalogue.${issue.resource}`, { defaultValue: issue.resource }),
                  time: formatTime(issue.checked_at),
                },
              )}</Text>
            ))}
          </Stack>
        </Card>

        {error && <Alert tone="danger" message={error} />}
      </Stack>
    </Page>
  )
}

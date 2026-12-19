import { ActionButton, Alert, Button, SegmentedControl, useEffect, useState } from "@neko/plugin-ui"
import Panel from "./panel"
import Tactics from "./tactics"
import { sectionAction, sections } from "./tactics-types"

type CompanionProps = Parameters<typeof Panel>[0]
type TacticsProps = Parameters<typeof Tactics>[0]
type TacticsSection = NonNullable<TacticsProps["workspace"]>["section"]
type Section = TacticsSection | "companion"
type Snapshot = {
  companion: CompanionProps
  tactics: TacticsProps
  error: string
  connected: boolean
}
type DesktopClient = {
  snapshot: () => Snapshot
  subscribe: (listener: (state: Snapshot) => void) => () => void
  refresh: () => Promise<unknown>
}

function MatchControls({ companion, ended }: { companion: CompanionProps; ended?: boolean }) {
  const { state, actions, t } = companion
  const control = actions.find(action => action.id === "companion_control")
  const vision = actions.find(action => action.id === "companion_vision")
  const answer = actions.find(action => action.id === "answer_launch_invitation")
  if (!control || !state) return null
  if (state.match_needs_confirmation) {
    return (
      <>
        <ActionButton action={control} values={{ action: "resume_match" }}>{t("panel.resumeMatch")}</ActionButton>
        <ActionButton action={control} values={{ action: "new_match" }} tone="default" confirm={t("panel.newMatchConfirm")}>
          {t("panel.newMatch")}
        </ActionButton>
      </>
    )
  }
  const invitation = state.mode !== "watching" && state.launch_invitation
  if (invitation && answer) {
    return (
      <>
        <ActionButton action={answer} values={{ token: invitation, decision: "watch", show_panel: true }}>
          {t("panel.acceptAndWatch")}
        </ActionButton>
        <ActionButton action={answer} values={{ token: invitation, decision: "accept", show_panel: true }} tone="default">
          {t("panel.acceptQuietly")}
        </ActionButton>
        <ActionButton action={answer} values={{ token: invitation, decision: "skip" }} tone="default">
          {t("panel.skipInvite")}
        </ActionButton>
      </>
    )
  }
  if (ended) {
    return (
      <>
        {state.mode === "watching" && (
          <ActionButton action={control} values={{ action: "quiet" }} tone="default">{t("panel.pauseWatching")}</ActionButton>
        )}
        <ActionButton action={control} values={{ action: "new_match" }} confirm={t("panel.newMatchConfirm")}>
          {t("panel.newMatch")}
        </ActionButton>
      </>
    )
  }
  return (
    <>
      {state.mode === "idle" && (
        <ActionButton action={control} values={{ action: "start" }} tone="default">{t("mode.quiet.label")}</ActionButton>
      )}
      {state.mode !== "idle" && vision && state.vision_tokens?.look && !state.look_pending && (
        <ActionButton action={vision} values={{ action: "look", token: state.vision_tokens.look }}
          confirm={state.mode === "watching" ? undefined : t("desktop.lookConfirm")} tone="default">
          {t("panel.look")}
        </ActionButton>
      )}
      {state.mode === "watching" ? (
        <ActionButton action={control} values={{ action: "quiet" }} tone="default">{t("panel.pauseWatching")}</ActionButton>
      ) : vision && state.vision_tokens?.watch && !state.look_pending && (
        <ActionButton action={vision} values={{ action: "watch", token: state.vision_tokens.watch }} confirm={t("panel.watchConfirm")}>
          {t("mode.watching.label")}
        </ActionButton>
      )}
    </>
  )
}

export default function Desktop({ client }: { client: DesktopClient }) {
  const [snapshot, setSnapshot] = useState(client.snapshot)
  const [selected, setSection] = useState<Section>("match")
  const [refreshing, setRefreshing] = useState(false)
  const [savingMouse, setSavingMouse] = useState(false)
  const [mouseError, setMouseError] = useState("")
  const { companion, tactics, connected, error } = snapshot
  const navigation: Section[] = [
    ...sections.filter(id => !connected || tactics.actions.some(action => action.id === sectionAction[id])),
    "companion",
  ]
  const section = navigation.includes(selected) ? selected : navigation[0]
  const t = tactics.t
  const role = companion.state?.role ?? "Yui"
  const mode = companion.state?.mode ?? "idle"
  const label = (id: Section) => t(id === "companion" ? "desktop.companion" : `tactics.section.${id}`)
  const gameStatus = companion.state?.board_window_available
    ? "panel.boardDetected"
    : companion.state?.game_detected ? "panel.launcherDetected" : "panel.gameNotDetected"
  // The companion panel does not poll inside this window, so refresh faster while a prompt waits for the player.
  const pending = companion.state
  const positionControl = companion.actions.find(action => action.id === "companion_control")
  const mouseAction = pending?.mouse_always_pass ? "pass_mouse" : "auto_mouse"
  const voice = pending?.voice
  const persona = pending?.personas?.find(item => item.id === pending.persona)
  const catalogue = pending?.catalogue
  const activePrompt = pending?.match_needs_confirmation || (mode !== "watching" && pending?.launch_invitation)
  const lookStatus = pending?.look_status
    ? t(`look.${pending.look_status}`, { role, defaultValue: t("panel.waitingForBoard") })
    : pending?.look_feedback
  const needsFastRefresh = Boolean(
    pending?.look_pending || pending?.look_status === "sent" || pending?.launch_invitation || pending?.position_seconds
    || voice?.connection === "connected" || voice?.connection === "connecting" || (voice && voice.activity !== "idle")
    || pending?.match_needs_confirmation || pending?.waiting_for_board || pending?.event_narration?.pending_count
    || (mode === "watching" && (section === "match" || section === "equipment")),
  )

  useEffect(() => client.subscribe(setSnapshot), [client])
  useEffect(() => {
    window.scrollTo(0, 0)
    document.querySelector(".jcc-nav-button.is-active")?.scrollIntoView({ block: "nearest", inline: "nearest" })
  }, [section])
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState === "visible") void client.refresh().catch(() => {})
    }
    const timer = setInterval(refresh, pending?.position_seconds ? 1000 : needsFastRefresh ? 2000 : 5000)
    document.addEventListener("visibilitychange", refresh)
    return () => {
      clearInterval(timer)
      document.removeEventListener("visibilitychange", refresh)
    }
  }, [client, needsFastRefresh, Boolean(pending?.position_seconds)])

  async function changeMouseMode(action: string) {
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
    } catch {
      // The shared connection state supplies the error and retry message.
    } finally {
      setRefreshing(false)
    }
  }

  return (
    <div className="jcc-workspace" data-section={section}>
      <header className="jcc-topbar">
        <div className="jcc-brand">
          <img className="jcc-brand-mark" src="./spark-idol.webp" width={42} height={42} alt="" />
          <div>
            <strong>{t("desktop.title")}</strong>
            <span>{t("desktop.subtitle", { role })}</span>
          </div>
        </div>
        <nav className="jcc-navigation" aria-label={t("desktop.navigation")}>
          {navigation.map(id => (
            <button
              key={id}
              type="button"
              className={section === id ? "jcc-nav-button is-active" : "jcc-nav-button"}
              aria-current={section === id ? "page" : undefined}
              onClick={() => setSection(id)}
            >
              <span aria-hidden="true" className={`jcc-icon jcc-icon-${id}`} />
              {label(id)}
            </button>
          ))}
        </nav>
        <div className="jcc-companion-status">
          <span className={connected ? "jcc-connection is-connected" : "jcc-connection"}>
            {t(connected ? "desktop.connected" : "desktop.disconnected")}
          </span>
          {connected && (
            <>
              <strong>{role}</strong>
              {persona && <span>{t(`persona.${persona.id}.label`, { defaultValue: persona.label })}</span>}
              <span>{t(`mode.${mode}.label`)}</span>
              <span>{t(gameStatus)}</span>
            </>
          )}
        </div>
      </header>
      <main className="jcc-main" id="jcc-main">
        <header className="jcc-toolbar">
          <div>
            <h1>{label(section)}</h1>
            {connected && voice && (
              <div className="jcc-toolbar-voice" role="status" data-connection={voice.connection}>
                <span>{t(`panel.voiceConnection.${voice.connection}`)}</span>
                {voice.activity !== "idle" && <strong>{t(`panel.voiceActivity.${voice.activity}`)}</strong>}
                {section !== "companion" && mode === "watching" && voice.connection === "connected" && !voice.receipts && (
                  <span>{t("panel.voiceWatchPaused")}</span>
                )}
                {section !== "companion" && pending?.last_board_source && (
                  <span>{t(pending.last_board_source === "shared" ? "panel.sharedBoard" : "panel.windowBoard", {
                    seconds: pending.last_board_age ?? 0,
                  })}</span>
                )}
              </div>
            )}
            {connected && catalogue && (
              <span className="jcc-toolbar-season">
                {catalogue.season} · {catalogue.version}
                {(catalogue.stale || Boolean(catalogue.issues?.length)) && (
                  <button type="button" onClick={() => setSection("library")}>{t("desktop.catalogueWarning")}</button>
                )}
              </span>
            )}
          </div>
          <div className="jcc-toolbar-actions">
            {connected && section !== "companion" && !activePrompt && (
              <MatchControls companion={companion} ended={Boolean(tactics.state?.match_outcome)} />
            )}
            {connected && section !== "companion" && positionControl && pending?.mouse_assist && !pending.mouse_passthrough_issue && (
              pending.position_seconds ? (
                <ActionButton action={positionControl} tone="primary" values={{ action: "finish_position" }}>
                  {t("panel.finishPosition", { seconds: pending.position_seconds })}
                </ActionButton>
              ) : (
                <SegmentedControl value={mouseAction} disabled={savingMouse} onChange={changeMouseMode}
                  options={[
                    { value: "auto_mouse", label: t("panel.directMouse") },
                    { value: "pass_mouse", label: t("panel.passMouse") },
                  ]} />
              )
            )}
            <button type="button" className="jcc-refresh" disabled={refreshing} onClick={refresh}
              title={t(refreshing ? "desktop.refreshing" : "panel.refresh")} aria-label={t("panel.refresh")}>
              <span className="jcc-icon jcc-icon-refresh" aria-hidden="true" />
            </button>
          </div>
        </header>
        {connected && section !== "companion" && (pending?.position_seconds || pending?.position_active) && (
          <div className="jcc-feedback" role="status">{t("panel.moving")}</div>
        )}
        {(error || mouseError) && (
          <div className="jcc-connection-error">
            <Alert tone="warning" message={error || mouseError} />
          </div>
        )}
        {connected && section !== "companion" && activePrompt && (
          <div className="jcc-urgent" role="status">
            <strong>{t(pending?.match_needs_confirmation ? "panel.confirmMatch" : "panel.invite")}</strong>
            <div className="jcc-toolbar-actions"><MatchControls companion={companion} /></div>
          </div>
        )}
        {connected && section !== "companion" && !activePrompt && (lookStatus || pending?.look_pending || pending?.mouse_passthrough_issue) && (
          <div className="jcc-feedback" role="status">
            {pending?.mouse_passthrough_issue
              ? t(`mouse.${pending.mouse_passthrough_issue}`)
              : pending?.look_failed ? t("look.failed", { message: lookStatus }) : lookStatus || t("panel.waitingForBoard")}
            <Button tone="default" onClick={() => setSection("companion")}>{t("desktop.companion")}</Button>
          </div>
        )}
        <div className="jcc-content" inert={connected ? undefined : true}>
          {section === "companion"
            ? <Panel {...companion} desktop />
            : <Tactics {...tactics} workspace={{ section, onSectionChange: setSection }} />
          }
        </div>
      </main>
    </div>
  )
}

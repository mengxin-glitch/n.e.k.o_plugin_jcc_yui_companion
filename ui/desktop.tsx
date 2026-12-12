import { Alert, Button, useEffect, useState } from "@neko/plugin-ui"
import Panel from "./panel"
import Tactics from "./tactics"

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

const sections: { id: Section; icon: string }[] = [
  { id: "match", icon: "◈" },
  { id: "lineup", icon: "♟" },
  { id: "equipment", icon: "✦" },
  { id: "matchup", icon: "⚔" },
  { id: "videos", icon: "▶" },
  { id: "library", icon: "▤" },
  { id: "companion", icon: "♡" },
]

export default function Desktop({ client }: { client: DesktopClient }) {
  const [snapshot, setSnapshot] = useState(client.snapshot)
  const [section, setSection] = useState<Section>("match")
  const [refreshing, setRefreshing] = useState(false)
  const { companion, tactics, connected, error } = snapshot
  const t = tactics.t
  const role = companion.state?.role ?? "Yui"
  const mode = companion.state?.mode ?? "idle"
  const label = (id: Section) => t(id === "companion" ? "desktop.companion" : `tactics.section.${id}`)
  const gameStatus = companion.state?.board_window_available
    ? "panel.boardDetected"
    : companion.state?.game_detected ? "panel.launcherDetected" : "panel.gameNotDetected"
  // The companion panel does not poll inside this window, so refresh faster while a prompt waits for the player.
  const pending = companion.state
  const needsFastRefresh = Boolean(
    pending?.look_pending || pending?.look_status === "sent" || pending?.launch_invitation
    || pending?.match_needs_confirmation || pending?.waiting_for_board,
  )

  useEffect(() => client.subscribe(setSnapshot), [client])
  useEffect(() => {
    const refresh = () => {
      if (document.visibilityState === "visible") void client.refresh().catch(() => {})
    }
    const timer = setInterval(refresh, needsFastRefresh ? 2000 : 5000)
    document.addEventListener("visibilitychange", refresh)
    return () => {
      clearInterval(timer)
      document.removeEventListener("visibilitychange", refresh)
    }
  }, [client, needsFastRefresh])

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
    <div className="jcc-workspace">
      <aside className="jcc-sidebar">
        <div className="jcc-brand">
          <span className="jcc-brand-mark" aria-hidden="true">✦</span>
          <div>
            <strong>{t("desktop.title")}</strong>
            <span>{t("desktop.subtitle", { role })}</span>
          </div>
        </div>
        <nav className="jcc-navigation" aria-label={t("desktop.navigation")}>
          {sections.map(({ id, icon }) => (
            <button
              key={id}
              type="button"
              className={section === id ? "jcc-nav-button is-active" : "jcc-nav-button"}
              aria-current={section === id ? "page" : undefined}
              onClick={() => setSection(id)}
            >
              <span aria-hidden="true">{icon}</span>
              {label(id)}
            </button>
          ))}
        </nav>
        <div className="jcc-companion-status">
          <span className={connected ? "jcc-connection is-connected" : "jcc-connection"}>
            {t(connected ? "desktop.connected" : "desktop.disconnected")}
          </span>
          <strong>{role}</strong>
          <span>{t(`mode.${mode}.label`)}</span>
          <span>{t(gameStatus)}</span>
        </div>
      </aside>
      <main className="jcc-main" id="jcc-main">
        <header className="jcc-toolbar">
          <div>
            <span className="jcc-toolbar-eyebrow">{t("desktop.title")}</span>
            <h1>{label(section)}</h1>
          </div>
          <div className="jcc-toolbar-actions">
            {section !== "companion" && (
              <Button tone="default" onClick={() => { setSection("companion") }}>{t("desktop.companion")}</Button>
            )}
            <Button disabled={refreshing} tone="default" onClick={refresh}>
              {t(refreshing ? "desktop.refreshing" : "panel.refresh")}
            </Button>
          </div>
        </header>
        {error && (
          <div className="jcc-connection-error">
            <Alert tone="warning" message={error} />
          </div>
        )}
        <div className="jcc-content">
          {section === "companion"
            ? <Panel {...companion} desktop />
            : <Tactics {...tactics} workspace={{ section, onSectionChange: setSection }} />
          }
        </div>
      </main>
    </div>
  )
}

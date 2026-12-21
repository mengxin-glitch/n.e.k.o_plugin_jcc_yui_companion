import { ActionButton, Inline, useEffect, useState } from "@neko/plugin-ui"
import type { Section, Translate, ExplainProps, TacticsState } from "./tactics-types"

export function scanHint(state: TacticsState, t: Translate) {
  const info = state.scan
  if (!info?.reason) return ""
  const why = info.reason
  const message = why === "window" ? t("tactics.scanForeground")
    : why === "perspective" ? t("tactics.scanPerspective")
    : why === "request" ? t("panel.diagnostic.board.reading")
    : why === "unclear" ? t("tactics.localUnclear")
    : why === "unreadable_choices" ? t("tactics.hexMissing")
    : why === "ocr_error" ? t("tactics.localUnavailable")
    : t(`look.${why}`, { defaultValue: t("tactics.localWaiting") })
  return info.last_success == null ? message : message + " · " + t("tactics.scanLast", { age: info.last_success })
}

export function useReadingVisible(deadline: number) {
  const [expired, setExpired] = useState(0)
  useEffect(() => {
    if (deadline <= Date.now()) return
    const timer = setTimeout(() => setExpired(deadline), Math.max(0, deadline - Date.now()))
    return () => clearTimeout(timer)
  }, [deadline])
  return deadline > Date.now() && expired !== deadline
}

export function Explain({ details, topic }: { details: ExplainProps; topic: string }) {
  const { action, state, t, onResult, onError } = details
  const token = state?.explain_tokens?.[topic]
  if (!action || !token) return null
  const receipt = state?.explanation?.token === token ? state.explanation : null
  const role = state?.role ?? "Yui"
  return (
    <Inline gap={8} wrap align="center">
      <ActionButton action={action} values={{ key: topic, token }} onResult={onResult} onError={onError}>
        {t("tactics.explain", { role })}
      </ActionButton>
      {receipt && (
        <span role="status" className="jcc-explain-receipt">
          {t(receipt.status === "failed" ? "tactics.responseNotSubmitted"
            : receipt.status === "sending" ? "tactics.responsePending" : "tactics.responseSubmitted", { role })}
        </span>
      )}
    </Inline>
  )
}

export const fieldStyle = {
  display: "block", width: "100%", padding: "6px 8px", borderRadius: "6px",
  border: "1px solid currentColor", background: "transparent", color: "inherit",
}

export const theme = {
  accent: "#28746c",
  accentSoft: "rgba(54,165,145,0.14)",
  gold: "#ad741c",
  line: "rgba(127,127,127,0.22)",
  muted: "rgba(127,127,127,0.12)",
  good: "#22c55e",
  warn: "#f59e0b",
  bad: "#ef4444",
}
const sectionIcons: Record<Section, string> = {
  match: "🎯", lineup: "🧩", equipment: "🗡️", matchup: "⚔️", videos: "📺", library: "📚",
}
export const needIcons: Record<string, string> = { unit: "♟️", item: "🛡️", trait: "🔗", level: "⬆️", gold: "🪙" }

function scoreColor(value: number) {
  return value >= 75 ? theme.good : value >= 50 ? theme.warn : theme.bad
}

export function Pane({ icon, title, extra, children }: { icon: string; title: string; extra?: any; children?: any }) {
  return (
    <div className="jcc-pane" style={{
      border: `1px solid ${theme.line}`, borderRadius: "14px", padding: "14px",
      background: "rgba(127,127,127,0.04)", boxShadow: "0 1px 2px rgba(0,0,0,0.06)",
    }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", flexWrap: "wrap", marginBottom: "10px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "8px", fontWeight: 700, fontSize: "15px" }}>
          <span className="jcc-pane-symbol" aria-hidden="true" style={{
            width: "28px", height: "28px", borderRadius: "8px", display: "inline-flex", alignItems: "center", justifyContent: "center",
            background: theme.accentSoft, fontSize: "15px",
          }}>{icon}</span>
          {title}
        </div>
        {extra}
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>{children}</div>
    </div>
  )
}

export function TileGrid({ children }: { children?: any }) {
  return <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(230px, 1fr))", gap: "10px" }}>{children}</div>
}

export function Tile({ children, highlight }: { children?: any; highlight?: boolean; key?: any }) {
  return (
    <div style={{
      borderRadius: "12px", padding: "10px", display: "flex", flexDirection: "column", gap: "6px",
      border: highlight ? "1px solid rgba(236,72,153,0.55)" : `1px solid ${theme.line}`,
      background: highlight ? theme.accentSoft : "transparent",
    }}>{children}</div>
  )
}

export function Chip({ children, tone }: { children?: any; tone?: "accent" | "gold" | "good" | "bad" | "plain"; key?: any }) {
  const backgrounds = {
    accent: theme.accent, gold: theme.gold, good: theme.good, bad: theme.bad, plain: theme.muted,
  }
  const solid = tone && tone !== "plain"
  return (
    <span style={{
      display: "inline-flex", alignItems: "center", gap: "4px", padding: "2px 9px", borderRadius: "999px", fontSize: "12px",
      fontWeight: 600, background: backgrounds[tone ?? "plain"], color: solid ? "#fff" : "inherit", whiteSpace: "nowrap",
    }}>{children}</span>
  )
}

export function ScoreBar({ label, value }: { label: string; value?: number }) {
  if (value == null) return null
  return (
    <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
      <span style={{ minWidth: "56px", fontSize: "12px", opacity: 0.8 }}>{label}</span>
      <div style={{ flex: 1, height: "7px", borderRadius: "999px", background: theme.muted, overflow: "hidden" }}>
        <div style={{ width: `${value}%`, height: "100%", borderRadius: "999px", background: scoreColor(value), transition: "width .3s" }} />
      </div>
      <span style={{ minWidth: "26px", fontSize: "12px", fontWeight: 700, textAlign: "right", color: scoreColor(value) }}>{value}</span>
    </div>
  )
}

export function TabBar({ options, current, t, onSelect }: {
  options: readonly Section[]
  current: Section
  t: Translate
  onSelect: (section: Section) => void
}) {
  return (
    <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", padding: "4px", borderRadius: "14px", background: theme.muted }}>
      {options.map((option) => {
        const active = option === current
        return (
          <button
            key={option}
            type="button"
            onClick={() => onSelect(option)}
            style={{
              border: "none", cursor: "pointer", borderRadius: "10px", padding: "7px 13px", fontSize: "13px", fontWeight: 600,
              background: active ? theme.accent : "transparent", color: active ? "#fff" : "inherit",
              boxShadow: active ? "0 2px 8px rgba(236,72,153,0.35)" : "none",
            }}
          >
            {sectionIcons[option]} {t(`tactics.section.${option}`)}
          </button>
        )
      })}
    </div>
  )
}

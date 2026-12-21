import { ActionButton, useEffect, useState } from "@neko/plugin-ui"
import type { PluginSurfaceProps } from "@neko/plugin-ui"
import type { EquipmentAction, ExplainProps, TacticsState } from "./tactics-types"
import { useReadingVisible } from "./tactics-kit"

const chip = { padding: "6px 10px", borderRadius: "8px", fontSize: "13px", cursor: "pointer",
  background: "#192b42", color: "#e2ecfa", border: "1px solid #52617a" }
const field = { color: "#fff", background: "#192b42", border: "1px solid #7089a3",
  borderRadius: "7px", minWidth: 0, flex: "1 1 130px", padding: "8px", fontSize: "14px" }

export function FigureReading({ frame, action, api, explain }: {
  frame: NonNullable<TacticsState["figures"]>; action?: EquipmentAction; explain: ExplainProps
  api?: PluginSurfaceProps<TacticsState>["api"]
}) {
  const { t } = explain
  const [index, choose] = useState(frame.held ? Math.max(0, frame.positions?.findIndex(point => !point.confirmed) ?? 0) : -1)
  const [name, setName] = useState("")
  const [query, setQuery] = useState("")
  const [removing, setRemoving] = useState(false)
  const [busy, setBusy] = useState(false)
  const [now, setNow] = useState(Date.now())
  const visible = useReadingVisible(frame.until_ms ?? 0)
  const live = useReadingVisible(frame.live_until_ms ?? 0)
  useEffect(() => {
    if (!frame.held || !visible) return
    setNow(Date.now())
    const timer = setInterval(() => setNow(Date.now()), 500)
    return () => clearInterval(timer)
  }, [frame.held, visible])
  useEffect(() => {
    if (!frame.held && !busy) {
      choose(-1)
      setRemoving(false)
    }
  }, [frame.held, busy])
  if (frame.status === "unavailable") return <div role="status">{t("tactics.figureUnavailable")}</div>
  if (!visible) return null
  if (frame.status !== "ready") return <div role="status" style={{ marginTop: "10px", color: "#c7d6e7", fontSize: "13px" }}>
    {t("tactics.figureTitle")} · {frame.status === "catalogue" ? t("tactics.figureCatalogue")
      : frame.status === "bars" ? t("tactics.figureBars") : t("tactics.figureObscured")}
  </div>
  if (!frame.positions?.length) return null
  const points = frame.positions
  const current = points[index]
  const remaining = Math.max(0, Math.ceil(((frame.until_ms ?? 0) - now) / 1000))
  const names = frame.names ?? []
  const filtered = names.filter(item => item.toLowerCase().includes(query.trim().toLowerCase()))
  const roster = explain.state?.roster
  const goal = explain.state?.target_lineup?.lineup
  const quick = [...new Set([
    ...[roster?.board, roster?.bench].flatMap(group => group && group.until_ms > Date.now()
      ? group.members.map(unit => unit.name) : []),
    ...(goal?.carries.map(carry => carry.hero) ?? []),
    ...(frame.learned ?? []),
    ...(goal?.units.map(unit => names.includes(unit) ? unit : unit.split(" ").at(-1) ?? "") ?? []),
  ])].filter(item => names.includes(item)).slice(0, 12)

  async function edit(operation: "hold" | "release" | "forget") {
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
  function pick(value: string) {
    setRemoving(false)
    setName(value)
    setQuery("")
  }
  async function select(i: number) {
    if (!frame.held && !await edit("hold")) return
    choose(i)
    pick(points[i].confirmed ?? points[i].name ?? "")
  }
  function nextUnmarked() {
    const next = points.findIndex((p, i) => i > index && !p.confirmed && !p.name)
    const first = points.findIndex((p, i) => i !== index && !p.confirmed && !p.name)
    choose(next >= 0 ? next : first)
    pick("")
    explain.onResult()
  }
  return (
    <div className="jcc-figures" style={{ marginTop: "12px", padding: "12px", background: "#0b1728cc",
      border: "1px solid #91ded338", borderRadius: "12px", fontSize: "13px", color: "#e5edf8", minWidth: 0 }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px", flexWrap: "wrap" }}>
        <strong style={{ color: "#97eddd" }}>{t("tactics.figureTitle")} · {frame.round}</strong>
        <span style={{ color: "#9cdecf" }}>{t("tactics.figureCount", { count: frame.known ?? 0 })}</span>
        {frame.held && <button type="button" disabled={busy} style={{ ...chip, color: "#a1fadd" }}
          onClick={() => edit("release")}>{t("tactics.figureResume")}</button>}
      </div>
      <div style={{ margin: "6px 0 9px", lineHeight: 1.5, color: frame.held || !live ? "#ffda92" : "#c0cfe3" }}>
        {frame.held ? t("tactics.figureHeld", { seconds: remaining }) : live ? t("tactics.figureHint") : t("tactics.figureFrozen")}
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "6px" }}>
        {points.map((point, i) => (
          <button type="button" key={i} aria-pressed={index === i ? "true" : "false"} disabled={!action || !api || busy}
            title={t("tactics.figurePosition", { x: point.x, y: point.y })} onClick={() => select(i)}
            style={{ ...chip, background: index === i ? "#255564" : "#192b42",
              color: point.confirmed ? "#a1fadd" : point.name ? "#ffdc98" : "#d0daec",
              border: index === i ? "1px solid #70efcf" : "1px solid #52617a" }}>
            {i + 1} · {point.confirmed ? "✓ " + point.confirmed
              : point.name ? t("tactics.figureMaybe", { name: point.name }) : t("tactics.figureUnknown")}
          </button>
        ))}
      </div>
      {current && action && frame.held && <div style={{ marginTop: "12px", display: "flex", gap: "16px",
        flexWrap: "wrap", alignItems: "center" }}>
        <div role="group" aria-label={t("tactics.figureMap")} style={{ position: "relative", flex: "1 1 296px",
          minWidth: 0, maxWidth: "416px", aspectRatio: "16 / 9", overflow: "hidden", borderRadius: "9px",
          background: "repeating-linear-gradient(0deg,#a3dbff12 0 1px,transparent 1px 20%),repeating-linear-gradient(90deg,#a3dbff12 0 1px,transparent 1px 12.5%),radial-gradient(ellipse at 50% 50%,#214356,#112035)" }}>
          {points.map((p, i) => <button type="button" key={i} onClick={() => select(i)} disabled={busy}
            aria-pressed={index === i ? "true" : "false"} aria-label={`${i + 1} · ${t("tactics.figurePosition", { x: p.x, y: p.y })}`}
            style={{ position: "absolute", left: `${p.x}%`, top: `${p.y}%`, padding: 0, cursor: "pointer",
            transform: "translate(-50%, -50%)", background: index === i ? "#82f1ce" : p.confirmed ? "#20685f" : p.name ? "#805a27" : "#425670",
            color: index === i ? "#132b31" : "#edf4ff", zIndex: index === i ? 2 : 1, fontWeight: 700,
            width: "23px", lineHeight: "21px", border: "1px solid #98bfce99", borderRadius: "50%",
            fontSize: "13px", textAlign: "center" }}>{i + 1}</button>)}
        </div>
        <div style={{ flex: "2 1 280px", minWidth: 0, display: "grid", gap: "10px" }}>
          <strong style={{ color: "#c9e8f6" }}>{index + 1} · {t("tactics.figurePosition", { x: current.x, y: current.y })}</strong>
          {quick.length > 0 && <div style={{ display: "flex", alignItems: "center", flexWrap: "wrap", gap: "6px" }}>
            <span style={{ color: "#adc2d7" }}>{t("tactics.figureQuick")}</span>
            {quick.map(item => <button key={item} type="button" disabled={busy} onClick={() => pick(item)}
              style={{ ...chip, color: name === item ? "#9fffe3" : "#d4dff0" }}>{item}</button>)}
          </div>}
          <div style={{ display: "flex", flexWrap: "wrap", gap: "7px" }}>
            <input type="search" value={query} style={field} autoComplete="off" disabled={busy}
              aria-label={t("tactics.figureFind")} placeholder={t("tactics.figureFind")}
              onInput={event => {
                const text = event.currentTarget.value
                setQuery(text)
                setRemoving(false)
                const hits = names.filter(item => item.toLowerCase().includes(text.trim().toLowerCase()))
                setName(hits.length === 1 ? hits[0] : "")
              }} />
            <select aria-label={t("tactics.figurePick")} value={name || "__empty__"} disabled={busy || !filtered.length}
              onChange={event => pick(names.includes(event.currentTarget.value) ? event.currentTarget.value : "")} style={field}>
              <option value="__empty__" selected={!name}>{filtered.length ? t("tactics.figurePick") : t("tactics.figureNoResults")}</option>
              {filtered.map(item => <option key={item} value={item} selected={item === name}>{item}</option>)}
            </select>
          </div>
          {name && !removing && <div style={{ display: "flex", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
            {!busy && <ActionButton action={action} values={{ token: frame.token, index, name }}
              onResult={nextUnmarked} onError={explain.onError}>
              {t("tactics.figureConfirm")}
            </ActionButton>}
            {frame.learned?.includes(name) && <button type="button" style={{ ...chip, color: "#ffd2a4" }} disabled={busy}
              onClick={() => setRemoving(true)}>{t("tactics.figureForget", { name })}</button>}
          </div>}
          {removing && <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
            <span style={{ color: "#ffd2a4" }}>{t("tactics.figureForgetAsk", { name })}</span>
            <button type="button" style={chip} disabled={busy} onClick={() => setRemoving(false)}>{t("tactics.figureCancel")}</button>
            <button type="button" style={{ ...chip, color: "#ffc09e" }} disabled={busy} onClick={async () => {
              if (await edit("forget")) pick("")
            }}>{t("tactics.figureForgetYes")}</button>
          </div>}
        </div>
      </div>}
    </div>
  )
}

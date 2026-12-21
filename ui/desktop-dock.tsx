import { useEffect, useState } from "@neko/plugin-ui"
import { scanHint, useReadingVisible } from "./tactics-kit"
import { orderTitle } from "./tactics-shop"
import { metrics } from "./tactics-types"
import type { TacticsState, Translate } from "./tactics-types"
import type Tactics from "./tactics"

type Layout = "strip" | "compact" | "full"
type Operation = Layout | "attach" | "open" | "pin" | "unpin"
type WindowResult = { layout?: Layout; follow?: boolean; status?: string }

export function usePanelWindow(tactics: Parameters<typeof Tactics>[0], connected: boolean, overlay: boolean) {
  const [layout, setLayout] = useState<Layout>(overlay ? "compact" : "full")
  const [follow, setFollow] = useState<boolean | null>(null)
  const [busy, setBusy] = useState(false)
  const [notice, setNotice] = useState("")
  const { t, api, actions } = tactics
  const available = connected && actions.some(item => item.id === "tactics_window")
  async function change(action: Operation) {
    if (busy) return
    const size = action === "full" || action === "compact" || action === "strip"
    if (size) setLayout(action)
    if (!available || (!overlay && action !== "open")) return
    setBusy(true)
    setNotice("")
    try {
      const result = await api.call("tactics_window", { action }) as WindowResult
      if (result?.layout && typeof result.follow === "boolean") {
        setLayout(result.layout)
        setFollow(result.follow)
      } else if (result?.status !== "opened") {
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
  useEffect(() => {
    if (overlay && available) void change("attach")
  }, [overlay, available])
  useEffect(() => { window.scrollTo(0, 0) }, [layout])
  const controls = (
    <div className="jcc-window-actions">
      {available && (overlay ? (
        <button type="button" disabled={busy} aria-pressed={follow ? "true" : "false"} title={t("desktop.pinHint")}
          onClick={() => change(follow == null ? "attach" : follow ? "unpin" : "pin")}>
          {t("desktop.pin")}
        </button>
      ) : (
        <button type="button" disabled={busy} onClick={() => change("open")}>{t("desktop.overlay")}</button>
      ))}
      {layout !== "strip" && <button type="button" disabled={busy} onClick={() => change("strip")}>{t("desktop.strip")}</button>}
      {layout !== "compact" && <button type="button" disabled={busy} onClick={() => change("compact")}>{t("desktop.compact")}</button>}
      {layout !== "full" && <button type="button" disabled={busy} onClick={() => change("full")}>{t("desktop.full")}</button>}
    </div>
  )
  return { layout, change, controls, notice, busy }
}

type DockProps = { state: TacticsState; t: Translate }

export function DockMetrics({ state, t }: DockProps) {
  const reading = state.local_board
  const current = reading?.status === "read" && (!state.facts?.round || !reading.round || state.facts.round === reading.round)
  return (
    <dl className="jcc-dock-metrics">
      {metrics.map(key => {
        const local = current && key !== "level" ? reading[key] : undefined
        const candidate = state.facts?.[key] == null && local != null
        return <div key={key} data-metric={key} title={candidate ? t("tactics.localReading", { age: reading?.age ?? 0 }) : undefined}>
          <dt>{t(`tactics.metricLabel.${key}`)}</dt>
          <dd>{state.facts?.[key] ?? (candidate ? `~${local}` : "—")}</dd>
        </div>
      })}
    </dl>
  )
}

export function DockTips({ state, t, watching }: DockProps & { watching: boolean }) {
  const reading = state.local_board
  const plan = state.shop_plan
  const planLive = useReadingVisible(state.shop_input_until_ms ?? plan?.until_ms ?? 0)
  const shopLive = useReadingVisible(state.shop_until_ms ?? 0)
  const gearLive = useReadingVisible(state.equipment?.until_ms ?? 0)
  const recipeLive = useReadingVisible(state.recipes_until_ms ?? 0)
  const augmentLive = useReadingVisible(state.augment_panel?.until_ms ?? 0)
  const round = state.facts?.round ?? reading?.round
  const advice = state.advice_round === round && round ? state.advice?.at(-1)?.next : undefined
  const recipe = recipeLive && state.possible_recipes?.[0]
  const gear = gearLive && state.equipment?.advice
  const buy = planLive && plan && !state.shop_feedback
  const shop = shopLive && !plan && !state.shop_feedback && reading?.shop?.join(" · ")
  const special = reading?.status === "lobby" ? t("panel.lobby")
    : reading?.status === "reference" ? t("tactics.referencePage")
    : reading?.status === "augments" ? (augmentLive && state.augment_panel?.rules?.next) || t("panel.diagnostic.board.augments")
    : ""
  const fallback = !watching ? t("desktop.quietHint")
    : reading?.status === "unavailable" || reading?.status === "backend_missing" ? t("tactics.localUnavailable")
    : reading?.status === "reading" ? t("panel.diagnostic.board.reading")
    : scanHint(state, t) ? scanHint(state, t)
    : reading?.status === "read" ? t("tactics.localReading", { age: reading.age ?? 0 })
    : reading?.status === "unclear" ? t("tactics.localUnclear") : t("tactics.localWaiting")
  const panel = state.augment_panel
  if (!state.match_outcome && reading?.status === "augments" && augmentLive && panel) {
    const rules = panel.rules
    return <div className="jcc-dock-choices">
      {["tactics.hexLeft", "tactics.hexMiddle", "tactics.hexRight"].map((key, index) => {
        const card = panel.cards.find(c => c.slot === index + 1)
        const pick = !!card && rules.option === card.name
        return <details key={key} data-slot={index + 1} data-pick={pick ? "true" : "false"}>
          <summary>
            <span>{t(key)}</span>
            <strong>{card?.name ?? t("tactics.hexMissing")}</strong>
            <b>{pick ? t("tactics.hexPreferred") : card?.rarity}</b>
            {card && <small>{card.effect || t("tactics.hexUnknownEffect")}</small>}
          </summary>
          {card && <p>{card.effect || t("tactics.hexUnknownEffect")}</p>}
        </details>
      })}
      <div className="jcc-choice-reason">
        {panel.cards.length < 3 && <strong>{t("tactics.hexPartial")} · </strong>}
        {rules.reason || rules.next || rules.question}
      </div>
    </div>
  }
  if (special || state.match_outcome) return <p className="jcc-dock-note">{state.match_outcome ? t("tactics.matchEnded") : special}</p>
  const target = state.target_lineup
  return (
    <>
      {buy && <div className="jcc-dock-tip" data-kind="buy">
        <b>{t("desktop.shop")}</b>
        <div><strong>{orderTitle(plan, t)}</strong>
          {plan.check_slots > 0 && <small>{t("tactics.planSpace", { count: plan.check_slots })}</small>}
        </div>
      </div>}
      {shop && <div className="jcc-dock-tip" data-kind="shop"><b>{t("desktop.cards")}</b><div>{shop}</div></div>}
      {(gear || recipe) && <div className="jcc-dock-tip" data-kind="gear">
        <b>{t(gear ? "desktop.gear" : "desktop.recipe")}</b>
        <div>{gear || (recipe && <>{recipe.recipe.join(" + ")} → <strong>{recipe.item}</strong></>)}</div>
      </div>}
      {advice && <div className="jcc-dock-tip" data-kind="next"><b>{t("desktop.next")}</b><div>{advice}</div></div>}
      {target && <div className="jcc-dock-target">
        <strong>{target.lineup.name.split("】")[0].replace("【", "")}</strong>
        {!!target.progress?.missing.length && <span>{t("tactics.missingUnits", { units: target.progress.missing.slice(0, 4).join(" · ") })}</span>}
      </div>}
      {!buy && !shop && !gear && !recipe && !advice && <p className="jcc-dock-note">{fallback}</p>}
    </>
  )
}

export function QuickHex({ tactics }: { tactics: Parameters<typeof Tactics>[0] }) {
  const [text, setText] = useState("")
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  const [searched, setSearched] = useState("")
  const { t, api, state } = tactics
  const result = state?.search
  async function lookup() {
    const query = text.trim()
    if (!query || busy) return
    setBusy(true)
    setError(false)
    try {
      await api.call("tactics_search", { category: "augment", query })
      await api.refresh()
      setSearched(query)
    } catch {
      setError(true)
    } finally {
      setBusy(false)
    }
  }
  return <div className="jcc-hex-lookup">
    <div><input maxLength={60} placeholder={t("desktop.hexPlaceholder")} aria-label={t("desktop.hexPlaceholder")}
      value={text} onInput={e => setText(e.currentTarget.value)}
      onKeyDown={e => { if (e.key === "Enter" && !e.isComposing) void lookup() }} />
      <button type="button" onClick={lookup} disabled={busy || !text.trim()}>{t("tactics.searchRun")}</button>
    </div>
    {error && <p>{t("panel.actionFailed")}</p>}
    {searched && result?.category === "augment" && result.query === searched && <>
      {result.stale && <small>{t(result.bundled ? "tactics.bundledLookup" : "tactics.searchCache")}</small>}
      {result.entries.map((entry, i) => <article key={`${entry.name}-${i}`}>
        <strong>{entry.name} · {entry.rarity}</strong>
        <div>{entry.effect}</div>
      </article>)}
      {!result.entries.length && <p>{t("desktop.hexTryAgain")}</p>}
    </>}
  </div>
}

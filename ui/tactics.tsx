import { ActionButton, Alert, Button, Inline, Page, RefreshButton, Stack, StatusBadge, Switch, Text, useEffect, useState } from "@neko/plugin-ui"
import type { HostedAction, PluginSurfaceProps } from "@neko/plugin-ui"
import { metrics, outcomes, sectionAction, sections } from "./tactics-types"
import type { DisplayMode, Section, TacticsState, AdvisorResult, Translate, EquipmentAction, LineupActions, ExplainProps } from "./tactics-types"
import { needIcons, Pane, Tile, Chip, ScoreBar, TabBar, useReadingVisible, scanHint } from "./tactics-kit"
import { EquipmentCard, SearchCard, CatalogueCard, VideoSection } from "./tactics-library"
import { SeasonPicks, TargetLineupCard, LineupSection } from "./tactics-lineups"
import { MatchupSection, AdvisorSection } from "./tactics-advisor"
import { PurchasePlan, TargetMembers } from "./tactics-shop"
import { shopReportText } from "./tactics-shop-feedback"
import { NextMove } from "./tactics-next"
import { AugmentReading } from "./tactics-augments"
import { ArenaRow, GuideReading, MatchRoster } from "./tactics-roster"
import { FigureReading } from "./tactics-figures"

function ShopReading({ state, t }: { state: TacticsState; t: Translate }) {
  const fresh = useReadingVisible(state.shop_until_ms ?? 0)
  const names = state.local_board?.shop
  const prices = state.local_board?.shop_prices
  if (!fresh || !names?.length || state.shop_feedback || state.shop_plan) return null
  return (
    <div className="jcc-shop-reading" style={{ margin: "8px 0" }}>
      <strong style={{ color: "#88dfcd" }}>{t("tactics.shopCandidates")}</strong>
      <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", marginTop: "4px" }}>
        {names.map((name, index) => {
          const price = prices?.[index]
          return (
            <span key={index} style={{ background: "#16232b", padding: "3px 8px", borderRadius: "5px" }}>
              {name}<strong style={{ color: "#ffdb91", marginLeft: "6px" }}>{price == null
                ? t("tactics.planSkip.price") : t("tactics.shopPrice", { price })}</strong>
            </span>
          )
        })}
      </div>
      {state.shop_upgrades?.map((offer, index) => {
        const label = [offer.form, offer.name].filter(Boolean).join(" ")
        const balance = offer.remaining < 0
          ? t("tactics.shopShort", { gold: -offer.remaining })
          : t("tactics.shopLeft", { gold: offer.remaining })
        return (
          <div className="jcc-shop-upgrade" key={index} style={{ marginTop: "6px" }}>
            {t("tactics.shopUpgrade", { name: label, count: offer.count, stars: offer.stars, cost: offer.cost })}
            <strong style={{ color: offer.remaining >= offer.floor ? "#88dfcd" : "#ffdb91" }}> · {balance}</strong>
            {offer.remaining >= 0 && offer.remaining < offer.floor && <span> · {t("tactics.shopFloor", { gold: offer.floor })}</span>}
          </div>
        )
      })}
    </div>
  )
}

function RecipeOptions({ state, t }: { state: TacticsState; t: Translate }) {
  const fresh = useReadingVisible(state.recipes_until_ms ?? 0)
  const recipes = state.possible_recipes
  if (!recipes?.length || !fresh) return null
  return (
    <div className="jcc-recipe-options" style={{ marginTop: "8px", padding: "8px 10px", borderRadius: "6px", background: "#14262e" }}>
      <strong style={{ color: "#88dfcd" }}>{t("tactics.recipeOptions")}</strong>
      {recipes.map(({ item, recipe }) => (
        <div key={item}>{recipe.join(" + ")} → <strong style={{ color: "#ffdb91" }}>{item}</strong></div>
      ))}
      {recipes.length > 1 && <small>{t("tactics.sharedParts")}</small>}
    </div>
  )
}

function LocalReading({ reading, state, t, origin }: {
  reading: NonNullable<TacticsState["local_board"]>; state: TacticsState; t: Translate; origin?: string
}) {
  const visible = useReadingVisible(state.worn_until_ms ?? state.recipes_until_ms ?? 0)
  const numbers = (["round", "gold", "health"] as const)
    .filter(key => reading[key] != null)
    .map(key => `${t(`tactics.metricLabel.${key}`)} ${reading[key]}`)
  const hasPlan = state.shop_plan || state.shop_feedback
  if (reading.status === "unclear" && state.shop_source === "player") return null
  if (hasPlan && reading.status === "read" && !reading.item_bar?.length && !reading.equipment?.length
    && !reading.worn_groups?.length && !state.possible_recipes?.length) return null
  return (
    <div className="jcc-local-reading" style={{ marginTop: "12px", borderTop: "1px solid #ffffff30", paddingTop: "10px", fontSize: "13px", lineHeight: 1.65, overflowWrap: "anywhere" }}>
      {reading.status === "read" ? (
        <>
          <span style={{ color: "#88dfcd" }}>{t("tactics.localReading", { age: reading.age ?? 0 })}</span>
          {!hasPlan && <>
            {!!numbers.length && <div>{numbers.join(" · ")}</div>}
            <ShopReading state={state} t={t} />
          </>}
          {visible && !!reading.item_bar?.length && <div>{t("tactics.itemBar", { names: reading.item_bar.join(" · ") })}</div>}
          {visible && !!reading.equipment?.length && <div>{t("tactics.localEquipment", { names: reading.equipment.join(" · ") })}</div>}
          {visible && !!reading.worn_groups?.length && (
            <div className="jcc-gear-groups" style={{ marginTop: "6px" }}>
              <strong style={{ color: "#ffdb91" }}>{t("tactics.gearGroups")}</strong>
              <div style={{ display: "flex", flexWrap: "wrap", gap: "5px" }}>
                {reading.worn_groups.map((group, index) => (
                  <span key={index} style={{ background: "#13232b", padding: "3px 8px", borderRadius: "5px" }}>
                    {group.equipment.join(" · ")}
                    {group.crowded && <span style={{ color: "#ffdb91" }}> · {t("tactics.crowded")}</span>}
                  </span>
                ))}
              </div>
            </div>
          )}
          <RecipeOptions state={state} t={t} />
        </>
      ) : reading.status === "augments" ? (
        state.augment_panel && <AugmentReading panel={state.augment_panel} t={t} origin={origin} />
      ) : reading.status === "reference" ? (
        state.guide ? <GuideReading guide={state.guide} t={t} origin={origin} />
          : <span>{t("tactics.referencePage")}</span>
      ) : reading.status === "lobby" ? (
        <span>{t("panel.lobby")}</span>
      ) : reading.status === "backend_missing" ? (
        <span>{t("panel.diagnostic.board.backendMissing")} · {t("panel.diagnostic.board.backendMissingHint")}</span>
      ) : reading.status === "reading" ? (
        <span>{t("panel.diagnostic.board.reading")}</span>
      ) : scanHint(state, t) ? (
        <span>{scanHint(state, t)}</span>
      ) : reading.status === "unclear" ? (
        <span>{t("tactics.localUnclear")}</span>
      ) : (
        <span>{t(reading.status === "unavailable" ? "tactics.localUnavailable" : "tactics.localWaiting")}</span>
      )}
    </div>
  )
}

function HeroHeader({ state, role, t, extra, origin, explain, shopFeedbackAction, identify, figureApi, equipment, onEquipment, onLineup, inPlay }: {
  inPlay: boolean
  explain: ExplainProps
  shopFeedbackAction?: EquipmentAction
  identify?: EquipmentAction
  figureApi?: PluginSurfaceProps<TacticsState>["api"]
  equipment?: EquipmentAction
  onEquipment: () => void
  onLineup: () => void
  state?: TacticsState | null; role: string; t: Translate; extra?: any; origin?: string
}) {
  const facts = state?.facts ?? {}
  const winStreak = Number(facts.win_streak ?? 0)
  const lossStreak = Number(facts.loss_streak ?? 0)
  const streak = winStreak > 0
    ? { kind: "win", count: winStreak }
    : lossStreak > 0 ? { kind: "loss", count: lossStreak } : null
  const target = state?.target_lineup
  const checking = state?.match_needs_confirmation === true
  const ended = !checking && state?.match_outcome
  const showMetrics = !checking && metrics.some(key => facts[key] != null)
  const readings = metrics.filter(key => facts[key] != null).map(key => state?.match_fact_provenance?.[key])
  const common = readings[0] && readings.every(reading => reading?.source === readings[0]?.source
    && reading?.age_seconds === readings[0]?.age_seconds) ? readings[0] : null
  const hasRoster = !!(state?.roster?.board || state?.roster?.bench)
  let heading = target ? t("tactics.heroTarget", { name: target.lineup.name }) : t("tactics.heroNoTarget")
  if (ended) heading = t(ended === "match_win" ? "tactics.outcome.match_win" : "tactics.matchEnded")
  else if (checking) heading = t("tactics.confirmMatch")
  else if (!showMetrics && !target && !state?.local_board && !hasRoster) heading = t("tactics.preMatch")
  return (
    <div className="jcc-match-hero" data-stage={ended ? "ended" : showMetrics ? "live" : "ready"} style={{ borderRadius: "8px", padding: "16px", background: "#253039", color: "#fff" }}>
      <div className="jcc-match-heading" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
        <div>
          {!state?.shop_plan && !state?.shop_feedback && <div style={{ fontSize: "12px", opacity: 0.85 }}>{t("tactics.heroCompanion", { role })}</div>}
          <div className="jcc-match-title" style={{ fontSize: "18px", fontWeight: 700 }}>{heading}</div>
          {!checking && !ended && !showMetrics && !target && !state?.local_board && !hasRoster && <p className="jcc-opening-line">{t("tactics.noFacts")}</p>}
        </div>
        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", alignItems: "center" }}>
          {streak && !checking && !ended && (
            <span style={{ padding: "3px 10px", borderRadius: "999px", fontSize: "12px", fontWeight: 700, background: "rgba(255,255,255,0.22)" }}>
              {t(`tactics.streak.${streak.kind}`, { count: streak.count })}
            </span>
          )}
          {extra}
        </div>
      </div>
      {!checking && !ended && state && (
        <>
          <PurchasePlan state={state} action={shopFeedbackAction} explain={explain} origin={origin} />
          <NextMove state={state} explain={explain} origin={origin} equipment={equipment}
            onEquipment={onEquipment} onLineup={onLineup} />
        </>
      )}
      {!checking && !ended && state?.local_board && (
        <LocalReading reading={state.local_board} state={state} t={t} origin={origin} />
      )}
      {!checking && !ended && state?.figures && (
        <FigureReading key={state.figures.token} frame={state.figures} action={identify} api={figureApi} explain={explain} />
      )}
      {!checking && !ended && !state?.roster && !!state?.worn_equipment?.length && (
        <div className="jcc-worn-items" style={{ marginTop: "10px", fontSize: "13px", lineHeight: 1.65, overflowWrap: "anywhere" }}>
          <strong style={{ color: "#88dfcd" }}>{t("tactics.wornItems")}</strong>
          {state.worn_equipment.map((unit, index) => (
            <div key={`${unit.name}-${index}`}>
              <strong>{[unit.form, unit.name].filter(Boolean).join(" ")}</strong>　{unit.equipment.join(" · ")}
            </div>
          ))}
        </div>
      )}
      {showMetrics && (
        <div className="jcc-metrics" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(112px, 100%), 1fr))", gap: "8px", marginTop: "12px" }}>
          {metrics.map(key => {
            const origin = state?.match_fact_provenance?.[key]
            return (
              <div key={key} className="jcc-metric" data-metric={key} style={{ padding: "8px 10px" }}>
                <div style={{ fontSize: "12px", opacity: 0.85 }}>{t(`tactics.metricLabel.${key}`)}</div>
                <strong style={{ fontSize: "23px" }}>{facts[key] == null ? "—" : String(facts[key])}</strong>
                {origin && !common && facts[key] != null && (
                  <small style={{ display: "block" }}>{t("tactics.metricAge", {
                    source: t(`panel.source.${origin.source}`, { defaultValue: origin.source }), age: origin.age_seconds,
                  })}</small>
                )}
              </div>
            )
          })}
          {common && <small className="jcc-metric-source">{t("tactics.metricAge", {
            source: t(`panel.source.${common.source}`, { defaultValue: common.source }), age: common.age_seconds,
          })}</small>}
        </div>
      )}
      {!checking && !ended && state && (hasRoster || state.target_progress?.has_records) && (
        <details className="jcc-roster-detail" open={!state.shop_plan && !state.shop_feedback}>
          <summary>
            {inPlay && state.roster?.board && <ArenaRow group={state.roster.board} location="board" origin={origin} t={t} />}
            {inPlay && state.roster?.bench && <ArenaRow group={state.roster.bench} location="bench" origin={origin} t={t} />}
            <span className="jcc-roster-link">{t("tactics.rosterDetail")}</span>
          </summary>
          {state.target_progress && <TargetMembers progress={state.target_progress} t={t} />}
          {state.roster && hasRoster && <MatchRoster roster={state.roster} t={t} origin={origin} />}
        </details>
      )}
    </div>
  )
}

function NeedsPane({ result, action, checkingMatch, t, onResult, onError }: {
  result?: AdvisorResult
  action?: EquipmentAction
  checkingMatch: boolean
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}) {
  return (
    <Pane
      icon="📋"
      title={t("tactics.needs")}
      extra={action && !checkingMatch && (
        <ActionButton action={action} values={{ topic: "needs" }} tone="primary" onResult={onResult} onError={onError}>
          {t("tactics.analyzeNeeds")}
        </ActionButton>
      )}
    >
      {!result && !checkingMatch && <Text>{t("tactics.analysisNotRun")}</Text>}
      {!result && checkingMatch && <Alert tone="info" message={t("tactics.confirmMatch")} />}
      {result?.message && <Text>{result.message}</Text>}
      {result?.question && <Text>{result.question}</Text>}
      {result?.next && <div style={{ borderLeft: "3px solid #7252d8", padding: "8px 10px", background: "rgba(114,82,216,0.06)" }}>{result.next}</div>}
      {result?.needs?.map((need, index) => (
        <div key={`${need.need}-${index}`} style={{ display: "flex", gap: "7px", alignItems: "flex-start" }}>
          <span>{needIcons[need.need] ?? "•"}</span>
          <div style={{ display: "flex", flexDirection: "column", gap: "3px" }}>
            <span style={{ fontWeight: 600 }}>{need.need}</span>
            <span style={{ fontSize: "12px", opacity: 0.8 }}>{need.detail}</span>
            {!!need.candidates?.length && (
              <Inline gap={5} wrap>
                <Text>{t("tactics.traitCandidates")}</Text>
                {need.candidates.map((candidate) => <Chip key={candidate}>{candidate}</Chip>)}
              </Inline>
            )}
          </div>
        </div>
      ))}
      {!!result?.wanted_components?.length && (
        <Inline gap={6} wrap>
          <Text>{t("tactics.wantedComponents")}</Text>
          {result.wanted_components.map((item) => <Chip key={item}>{item}</Chip>)}
        </Inline>
      )}
      {result?.stale && <Alert tone="warning" message={t("tactics.searchCache")} />}
    </Pane>
  )
}

function CarouselPane({ result, action, checkingMatch, t, onResult, onError }: {
  result?: AdvisorResult
  action?: EquipmentAction
  checkingMatch: boolean
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}) {
  return (
    <Pane
      icon="🎠"
      title={t("tactics.carousel")}
      extra={action && !checkingMatch && (
        <ActionButton action={action} values={{ topic: "carousel" }} tone="primary" onResult={onResult} onError={onError}>
          {t("tactics.analyzeCarousel")}
        </ActionButton>
      )}
    >
      {!result && !checkingMatch && <Text>{t("tactics.analysisNotRun")}</Text>}
      {!result && checkingMatch && <Alert tone="info" message={t("tactics.confirmMatch")} />}
      {result?.message && <Text>{result.message}</Text>}
      {result?.question && <Text>{result.question}</Text>}
      {result?.next && <div style={{ borderLeft: "3px solid #7252d8", padding: "8px 10px", background: "rgba(114,82,216,0.06)" }}>{result.next}</div>}
      {result?.slots?.map((pick, index) => (
        <Tile key={`${pick.champion}-${pick.item}-${index}`} highlight={index === 0}>
          <div style={{ display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" }}>
            {index === 0 && <Chip tone="accent">{t("tactics.carouselBest")}</Chip>}
            <span style={{ fontWeight: 700 }}>{pick.champion}</span>
            {pick.item && <Chip>{pick.item}</Chip>}
          </div>
          <ScoreBar label={t("tactics.scoreValue")} value={pick.score} />
          {!!pick.reasons?.length && <span style={{ fontSize: "12px", opacity: 0.8 }}>{pick.reasons.join(" · ")}</span>}
        </Tile>
      ))}
      {!!result?.wanted_components?.length && (
        <Inline gap={6} wrap>
          <Text>{t("tactics.wantedComponents")}</Text>
          {result.wanted_components.map((item) => <Chip key={item}>{item}</Chip>)}
        </Inline>
      )}
      {result?.stale && <Alert tone="warning" message={t("tactics.searchCache")} />}
    </Pane>
  )
}

function MatchRecap({ rows, t, role }: { rows: NonNullable<TacticsState["recap"]>; t: Translate; role: string }) {
  return (
    <section className="jcc-recap">
      <h2 style={{ fontSize: "16px", margin: "0 0 12px" }}>{t("tactics.recapTitle")}</h2>
      {rows.map(row => (
        <details key={row.round} className="jcc-recap-row">
          <summary>
            <strong>{row.round}</strong>
            {row.action || (row.shop_feedback && shopReportText(row.shop_feedback, t)) || row.picked.join(" · ")
              || row.outcome || row.advice[row.advice.length - 1] || t("tactics.recapTitle")}
          </summary>
          {row.action && <p>{t("tactics.recapAction", { action: row.action })}</p>}
          {row.shop_feedback && <p>{shopReportText(row.shop_feedback, t)}</p>}
          {row.spent != null && <p>{t("tactics.recapSpent", { gold: row.spent })}</p>}
          {!!row.picked.length && <p>{t("tactics.recapAugments", { names: row.picked.join(" · ") })}</p>}
          {row.advice.map((text, index) => <p key={index}>{t("tactics.recapAdvice", { role, text })}</p>)}
          {row.outcome && <p>{t("tactics.recapResult", { result: row.outcome })}</p>}
        </details>
      ))}
    </section>
  )
}

export default function Tactics(props: PluginSurfaceProps<TacticsState> & {
  workspace?: { section: Section; onSectionChange: (section: Section) => void }
}) {
  const { actions, state, t } = props
  const [error, setError] = useState("")
  const [displayMode, setDisplayMode] = useState<DisplayMode>("normal")
  const [reactionActionId, setReactionActionId] = useState<string | null>(null)
  const [reactionFeedback, setReactionFeedback] = useState<{
    action: "outcome" | "ask"
    outcome?: string
    phase: "pending" | "success"
    message: string
  } | null>(null)
  const [localSection, setLocalSection] = useState<Section>("match")
  const section = props.workspace?.section ?? localSection
  const setSection = props.workspace?.onSectionChange ?? setLocalSection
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
  const [savingExplain, setSavingExplain] = useState(false)
  const enabled = Boolean(findLineups)
  const role = state?.role ?? "YUI"
  const showError = (problem: Error) => setError(problem.message || t("panel.actionFailed"))
  const clearError = () => setError("")
  const explain = { action: explainAction, state: state ?? undefined, t, onResult: clearError, onError: showError }
  const lineupActions: LineupActions = { pick: pickLineup, ask: askLineup, videos: findVideos, explain }
  const visibleMetrics = metrics.filter((key) => state?.facts?.[key] != null)
  const reaction = state?.reaction
  const reactionDelivery = state?.reaction_delivery
  const reactionFeedbackSynced = Boolean(reactionFeedback && reactionFeedback.phase === "success" && (
    reactionFeedback.action === "outcome"
      ? reaction?.outcome === reactionFeedback.outcome
      : reactionDelivery
  ))
  const showReactionFeedback = Boolean(reactionFeedback && (
    reactionFeedback.phase === "pending" || !reactionFeedbackSynced
  ))
  const checkingMatch = state?.match_needs_confirmation === true
  const target = state?.target_lineup
  const ended = Boolean(state?.match_outcome) && !checkingMatch
  const delivery = reactionDelivery?.status ?? (reactionDelivery ? reactionDelivery.submitted ? "submitted" : "failed" : "recorded")
  const deliveryLabels = {
    submitted: "tactics.responseSubmitted", failed: "tactics.responseNotSubmitted",
    pending: "tactics.responsePending", recorded: "tactics.responseRecorded", muted: "tactics.responseMuted",
    previewed: "panel.narrationOutcome.previewed", retry_wait: "panel.narrationOutcome.retry_wait",
  }
  const hasBoard = Boolean(visibleMetrics.length || state?.has_lineup_facts || target)
  const inPlay = Boolean(props.workspace && section === "match" && !ended && !checkingMatch && hasBoard)
  const visibleSections = sections.filter(option => actions.some(action => action.id === sectionAction[option]))
  const current = visibleSections.includes(section) ? section : visibleSections[0]

  async function runReactionAction(
    action: HostedAction | undefined,
    kind: "outcome" | "ask",
    values: Record<string, string>,
    outcome?: string,
  ) {
    if (!action || reactionActionId) return
    setReactionActionId(action.id)
    setReactionFeedback({ action: kind, outcome, phase: "pending", message: t("tactics.actionSubmitting") })
    clearError()
    try {
      const result = await props.api.call(action.entry_id || action.id, values, { userInitiated: true })
      try {
        await props.api.refresh()
      } catch {
        // The action already completed. A transient context refresh failure
        // should not turn a recorded result into a visible action error.
      }
      const submitted = kind === "ask" || result?.response_submitted === true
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

  async function toggleExplain(enabled: boolean) {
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
    if (!enabled || props.workspace) return
    let refreshing = false
    const timer = setInterval(async () => {
      if (refreshing) return
      refreshing = true
      try {
        await props.api.refresh()
      } catch {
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
    <Page title={props.workspace ? undefined : t("tactics.title")} subtitle={props.workspace ? undefined : t("tactics.subtitle")}>
      <Stack gap={14}>
        {!enabled && <Alert tone="warning" message={t("panel.startPlugin")} />}
        {enabled && (!props.workspace || (current === "match" && !checkingMatch)) && (
          <HeroHeader
            inPlay={inPlay}
            explain={explain}
            shopFeedbackAction={shopFeedbackAction}
            identify={actions.find(({ id }) => id === "tactics_identify")}
            figureApi={actions.some(({ id }) => id === "tactics_figure_edit") ? props.api : undefined}
            equipment={loadEquipment}
            onEquipment={() => setSection("equipment")}
            onLineup={() => setSection("lineup")}
            origin={props.host?.origin}
            state={state}
            role={role}
            t={t}
            extra={!props.workspace && (
              <>
                <Button tone={displayMode !== "normal" ? "success" : "default"} onClick={toggleFocusMode}>
                  {t(displayMode === "normal" ? "panel.openFocus" : "panel.exitFocus")}
                </Button>
                <RefreshButton label={t("panel.refresh")} onRefresh={clearError} onError={showError} />
              </>
            )}
          />
        )}
        {enabled && !props.workspace && <TabBar options={visibleSections} current={current} t={t} onSelect={setSection} />}
        {error && <Alert tone="danger" message={error} />}
        {autoExplain && current !== "library" && current !== "videos" && (
          <div className="jcc-explain-controls" style={{ display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap" }}>
            <Switch checked={state?.auto_explain === true} disabled={savingExplain}
              label={t("tactics.autoExplain")} onChange={toggleExplain} />
            {current === "match" && state?.analysis?.scout && (
              <Button tone="primary" onClick={() => setSection("matchup")}>{t("tactics.scouted")}</Button>
            )}
          </div>
        )}
        {current === "match" && (
          <details className="jcc-match-extra" open={!inPlay}>
            <summary hidden={!inPlay}>{t("tactics.matchExtra")}</summary>
            <Stack gap={14}>
            {!checkingMatch && !ended && (
              <div className="jcc-shortcuts" style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
                {findLineups && (
                  <ActionButton action={findLineups} values={{ mode: state?.has_lineup_facts ? "fit" : "browse" }}
                    tone="primary" onResult={() => { clearError(); setSection("lineup") }} onError={showError}>
                    {t(state?.has_lineup_facts ? "tactics.fit" : "tactics.browse")}
                  </ActionButton>
                )}
                {loadEquipment && <Button tone="default" onClick={() => setSection("equipment")}>{t("tactics.quickGear")}</Button>}
                {searchCatalogue && <Button tone="default" onClick={() => setSection("library")}>{t("tactics.quickSearch")}</Button>}
              </div>
            )}
            {!hasBoard && !checkingMatch && !ended && pickLineup && state?.preview_lineups?.length ? (
              <SeasonPicks entries={state.preview_lineups} pick={pickLineup} t={t} onResult={clearError} onError={showError} explain={explain} />
            ) : null}
            {ended && state?.recap?.length ? <MatchRecap rows={state.recap} role={role} t={t} /> : null}
            {!ended && state?.recent_events?.length ? (
              <Pane icon="⚡" title={t("panel.recentEvents")}>
                {state.recent_events.map((event, index) => (
                  <Inline key={`${event.type}-${index}`} gap={8} align="center" wrap>
                    <StatusBadge tone={event.priority === "critical" ? "warning" : "info"}>
                      {t(`panel.eventPriority.${event.priority}`)}
                    </StatusBadge>
                    <Text>{event.summary}</Text>
                  </Inline>
                ))}
              </Pane>
            ) : null}
            {state?.event_narration && (state.event_narration.pending_count > 0 || Boolean(state.event_narration.last_outcome)) && !ended && (
              <Pane icon="🔊" title={t("panel.eventNarration")}>
                <Text>
                  {t("panel.eventNarrationSummary", {
                    pending: state.event_narration.pending_count,
                    deferred: state.event_narration.deferred_count,
                    duplicates: state.event_narration.dropped_duplicates,
                  })}
                </Text>
                {state.event_narration.last_outcome && (
                  <Stack gap={4}>
                    <Text>{t(`panel.narrationOutcome.${state.event_narration.last_outcome.status}`)}</Text>
                    <Text>{state.event_narration.last_outcome.summaries.join(" · ")}</Text>
                  </Stack>
                )}
              </Pane>
            )}
            {!ended && state?.advice?.length ? (
              <Pane icon="💡" title={t("tactics.advice", { round: state.advice_round })}>
                {state.advice.map((advice, index) => (
                  <div key={index} style={{ borderLeft: "3px solid #55b6a4", paddingLeft: "10px", display: "flex", flexDirection: "column", gap: "2px" }}>
                    <span style={{ fontWeight: 600 }}>{advice.next}</span>
                    {advice.reason && <span style={{ fontSize: "12px", opacity: 0.8 }}>{advice.reason}</span>}
                    {advice.recheck && <span style={{ fontSize: "12px", opacity: 0.8 }}>{advice.recheck}</span>}
                  </div>
                ))}
              </Pane>
            ) : null}
            {!checkingMatch && !ended && hasBoard && (
              <div className="jcc-analysis-pair" style={{ display: "grid", gap: "14px" }}>
                <NeedsPane
                  result={state?.analysis?.needs}
                  action={analyze}
                  checkingMatch={checkingMatch}
                  t={t}
                  onResult={clearError}
                  onError={showError}
                />
                <CarouselPane
                  result={state?.analysis?.carousel}
                  action={analyze}
                  checkingMatch={checkingMatch}
                  t={t}
                  onResult={clearError}
                  onError={showError}
                />
              </div>
            )}
            {target && !ended ? (
              <TargetLineupCard target={target} question={state?.lineup_question} actions={lineupActions} role={role} t={t} onResult={clearError} onError={showError} />
            ) : findLineups && !ended && !checkingMatch && hasBoard && (
              <Pane icon="🧩" title={t("tactics.noTarget")} extra={<Button tone="success" onClick={() => { setSection("lineup") }}>{t("tactics.goConsult")}</Button>} />
            )}
            {reportOutcome && !checkingMatch && (
              <Pane icon="🎉" title={t("tactics.cheers")}>
                <Stack gap={10}>
                  <div className="jcc-result-actions" style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                    {outcomes.filter(outcome => !ended || outcome.startsWith("match_")).map((outcome) => (
                      <Button
                        key={outcome}
                        disabled={reactionActionId !== null}
                        tone={reaction?.outcome === outcome ? "primary" : "default"}
                        onClick={() => runReactionAction(reportOutcome, "outcome", { outcome }, outcome)}
                      >
                        {reactionActionId === reportOutcome.id
                          ? t("tactics.actionSubmitting")
                          : t(`tactics.outcome.${outcome}`)}
                      </Button>
                    ))}
                  </div>
                  {showReactionFeedback && reactionFeedback && (
                    <div role="status" className="jcc-delivery" data-status={reactionFeedback.phase}>
                      {reactionFeedback.message}
                    </div>
                  )}
                  {reaction && (
                    <>
                      {reaction.round && <Text>{t("tactics.reactionRound", { round: reaction.round })}</Text>}
                      <div role="status" className="jcc-delivery" data-status={delivery}>
                        {t(deliveryLabels[delivery], { role })}
                      </div>
                      {askReaction && delivery !== "pending" && delivery !== "retry_wait" && (
                        <Inline gap={8} align="center" wrap>
                          <Button
                            disabled={reactionActionId !== null}
                            onClick={() => runReactionAction(askReaction, "ask", {})}
                          >
                            {reactionActionId === askReaction.id
                              ? t("tactics.actionSubmitting")
                              : t("tactics.askAgain", { role })}
                          </Button>
                        </Inline>
                      )}
                    </>
                  )}
                </Stack>
              </Pane>
            )}
            </Stack>
          </details>
        )}
        {current === "lineup" && findLineups && (
          <LineupSection
            state={state}
            api={props.api}
            find={findLineups}
            actions={lineupActions}
            role={role}
            t={t}
            onResult={clearError}
            onError={showError}
            onVideos={() => setSection("videos")}
          />
        )}
        {current === "equipment" && loadEquipment && (
          <Stack gap={12}>
            {checkingMatch
              ? <Text>{t("tactics.confirmMatch")}</Text>
              : <EquipmentCard action={loadEquipment} result={state?.equipment} origin={props.host?.origin}
                  t={t} onResult={clearError} onError={showError} explain={explain} />
            }
            <AdvisorSection
              explain={explain}
              action={analyze}
              results={state?.analysis}
              checkingMatch={checkingMatch}
              t={t}
              onResult={clearError}
              onError={showError}
            />
          </Stack>
        )}
        {current === "matchup" && (
          <MatchupSection result={state?.analysis?.matchup} scout={state?.analysis?.scout} explain={explain}
            action={analyze} checkingMatch={checkingMatch} t={t} onResult={clearError} onError={showError} />
        )}
        {current === "videos" && findVideos && (
          <VideoSection
            result={state?.videos}
            action={findVideos}
            suggestion={target?.lineup.name ?? t("tactics.videosDefault")}
            t={t}
            onResult={clearError}
            onError={showError}
          />
        )}
        {current === "library" && (
          <>
            {searchCatalogue && (
              <SearchCard action={searchCatalogue} result={state?.search} origin={props.host?.origin} role={role} t={t} onResult={clearError} onError={showError} />
            )}
            <CatalogueCard
              action={refreshCatalogue}
              status={state?.catalogue}
              icons={state?.item_icons}
              refresh={state?.catalogue_refresh}
              t={t}
              onResult={clearError}
              onError={showError}
            />
          </>
        )}
      </Stack>
    </Page>
  )
}

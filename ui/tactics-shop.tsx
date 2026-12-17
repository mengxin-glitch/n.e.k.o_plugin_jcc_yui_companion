import { ActionButton, Button, Inline, useEffect, useState } from "@neko/plugin-ui"
import { Explain } from "./tactics-kit"
import type { EquipmentAction, ExplainProps, TacticsState, Translate } from "./tactics-types"

type Plan = NonNullable<TacticsState["shop_plan"]>
type Feedback = NonNullable<TacticsState["shop_feedback"]>

export function shopReportText(report: Pick<Feedback, "picks" | "status" | "outcome">, t: Translate) {
  const action = t(report.status === "bought" ? "tactics.shopBought" : "tactics.shopSkipped", {
    names: report.picks.map(pick => `${[pick.form, pick.name].filter(Boolean).join(" ")} ×${pick.count}`).join(" · "),
  })
  if (!report.outcome) return action
  return action + "  ·  " + t(report.outcome === "still_losing" ? "tactics.shopLosing" : "tactics.shopStable")
}

function Report({ feedback, action, explain, hasPlan }: {
  feedback: Feedback; action?: EquipmentAction; explain: ExplainProps; hasPlan: boolean
}) {
  const { t, onError, onResult, state } = explain
  const [editing, setEditing] = useState(false)
  const [amount, setAmount] = useState("")
  const { token, outcome, status } = feedback
  const bought = status === "bought"
  const askGold = bought && state?.facts?.gold == null && feedback.round === state?.facts?.round
  const submit = (status: string, label: string, gold?: number) => action && (
    <ActionButton action={action} values={gold == null ? { token, status } : { token, status, gold }}
      tone="default" onResult={onResult} onError={onError}>{t(label)}</ActionButton>
  )
  return (
    <div className="jcc-shop-report">
      <Inline wrap gap={10} align="center">
        <strong role="status">{feedback.round}　{shopReportText(feedback, t)}</strong>
        {action && <Button tone="default" onClick={() => setEditing(!editing)}>
          {t(editing ? "tactics.shopClose" : "tactics.shopEdit")}
        </Button>}
      </Inline>
      {action && (editing || askGold) && (
        <div className="jcc-shop-edit">
          {editing && submit(bought ? "skipped" : "bought", bought ? "tactics.shopUndoBuy" : "tactics.shopUndoSkip")}
          <label>{t("tactics.shopGoldNow")}
            <input type="text" inputMode="numeric" maxLength={3} value={amount} placeholder="—"
              onInput={event => setAmount(event.currentTarget.value.replace(/\D/g, ""))} />
          </label>
          {amount && submit("balance", "tactics.shopSaveGold", Number(amount))}
        </div>
      )}
      {action && (!outcome || editing) && (
        <Inline wrap gap={8} align="center">
          <span>{t("tactics.shopBattle", { round: feedback.round })}</span>
          {outcome !== "stabilized" && submit("stabilized", "tactics.shopStable")}
          {outcome !== "still_losing" && submit("still_losing", "tactics.shopLosing")}
          {outcome && submit("pending", "tactics.shopUnknown")}
        </Inline>
      )}
      {!hasPlan && <span className="jcc-shop-hint">{t(outcome === "still_losing" ? "tactics.shopPrioritize"
        : outcome === "stabilized" ? "tactics.shopResume" : bought ? "tactics.shopRecheck" : "tactics.shopWait")}</span>}
    </div>
  )
}

function orderTitle(plan: Plan, t: Translate) {
  if (plan.gold == null) return t("tactics.planGold")
  const first = plan.buys[0]
  if (!first) return t("tactics.shopHold")
  const name = [first.form, first.name].filter(Boolean).join(" ")
  if (first.stars === 1) return t("tactics.shopFill", { name })
  return t(first.available > first.count && first.count === 1 ? "tactics.shopCheaper" : "tactics.shopFirst",
    { name, count: first.count, price: first.cost, stars: first.stars })
}

function ShopRow({ plan, t, origin }: { plan: Plan; t: Translate; origin?: string }) {
  // Expand only observed cards. Match each quoted price once, including duplicate copies.
  const offers = [...plan.buys, ...plan.deferred].flatMap((row, index) => {
    const pick = "reason" in row ? null : row
    const prices = pick?.prices.slice() ?? []
    const slots = row.slots ?? [[index, pick?.cost ?? null] as [number, number | null]]
    return slots.map(([position, price]) => {
      const at = price == null ? -1 : prices.indexOf(price)
      if (at >= 0) prices.splice(at, 1)
      return { position, price, row, pick: at < 0 ? null : pick, order: index }
    })
  }).sort((left, right) => left.position - right.position)
  return (
    <div className="jcc-shop-order" aria-label={t("tactics.shopCandidates")} style={{ display: "flex", flexWrap: "wrap", gap: "10px" }}>
      {offers.map(({ position, row, price, pick, order }) => {
        const name = [row.form, row.name].filter(Boolean).join(" ")
        let note = ""
        if (pick) note = pick.stars > 1 ? t("tactics.planStar", { stars: pick.stars }) : t("tactics.planMissing")
        else if (price == null) note = t("tactics.planSkip.price")
        else if ("reason" in row && row.reason !== "other" && row.reason !== "gold") {
          note = t(`tactics.planSkip.${row.reason}`, { short: row.short ?? 0 })
        } else if (!("reason" in row)) note = t("tactics.shopExtra")
        return (
          <div className={pick ? "jcc-offer jcc-shop-pick" : "jcc-offer"} key={position}
            data-priority={pick ? order === 0 ? "first" : "next" : "hold"}>
            <div className="jcc-offer-art">
              {row.portrait_url && <img key={row.portrait_url} alt="" width={88} height={88}
                src={origin ? new URL(row.portrait_url, origin).href : row.portrait_url}
                onError={event => { event.currentTarget.style.display = "none" }} />}
              {pick && <small>{t(order === 0 ? "tactics.shopPriority" : "tactics.shopThen")}</small>}
            </div>
            <div className="jcc-offer-label"><strong>{name}</strong>
              <b>{price == null ? "—" : t("tactics.shopPrice", { price })}</b>
            </div>
            <span>{note}</span>
            {pick && <span>{t("tactics.planStep", { prices: pick.prices.join(" + "), left: pick.remaining })}</span>}
          </div>
        )
      })}
    </div>
  )
}

export function PurchasePlan({ state, action, explain, origin }: {
  state: TacticsState; action?: EquipmentAction; explain: ExplainProps; origin?: string
}) {
  const { t, onResult, onError } = explain
  const { shop_plan: plan, shop_token: token, shop_feedback: feedback } = state
  const until = plan?.until_ms ?? 0
  const [expired, setExpired] = useState(0)
  useEffect(() => {
    if (!until) return
    const timer = setTimeout(() => setExpired(until), Math.max(0, until - Date.now()))
    return () => clearTimeout(timer)
  }, [until])
  const active = plan && until > Date.now() && expired !== until
  if (!active && !feedback) return null
  const first = plan?.buys[0]
  const role = state.role ?? "Yui"
  const changingPace = feedback?.outcome === "still_losing" && plan?.deferred.some(row => row.reason === "pressure")
  const known = plan && [...plan.buys, ...plan.deferred].reduce((sum, row) => sum + (row.slots?.length ?? 1), 0)
  return (
    <section className="jcc-shop-plan" aria-label={t("tactics.planTitle")}
      style={{ marginTop: "14px", color: "#eef3fc",
        fontSize: "14px", lineHeight: 1.55, overflowWrap: "anywhere" }}>
      <header className="jcc-shop-head">
        <div className="jcc-shop-byline">
          <i aria-hidden="true" />
          <strong>{role}</strong>
          <span>{t(active ? "tactics.planTitle" : "tactics.shopFeedback")}</span>
        </div>
        {active && state.shop_source && <span className="jcc-shop-source">
          {t(state.shop_source === "screen" ? "tactics.shopScreen" : "tactics.shopSpoken")}
          {known && known < 5 ? ` · ${t("tactics.shopPartial", { count: known })}` : ""}
        </span>}
      </header>
      {active && (
        <>
          <div className="jcc-shop-call">
            <h2>{orderTitle(plan, t)}</h2>
            {plan.gold != null && <strong>{t("tactics.planBalance", {
              gold: plan.gold, cost: plan.spend, left: plan.remaining, floor: plan.floor,
            })}</strong>}
          </div>
          <div className="jcc-shop-why">
            {changingPace ? t("tactics.shopPressure", { round: feedback?.round }) : first && t(first.stars > 1
              ? first.on_board ? "tactics.shopField" : "tactics.shopMerge"
              : first.carry ? "tactics.shopCarry" : "tactics.shopTarget", { count: first.count })}
            {plan.check_slots > 0 && <strong>{t("tactics.planSpace", { count: plan.check_slots })}</strong>}
          </div>
          <ShopRow plan={plan} t={t} origin={origin} />
          <div className="jcc-shop-actions">
            {action && token && first && <>
              <ActionButton action={action} values={{ token, status: "bought" }} tone="primary" onResult={onResult} onError={onError}>
                {t("tactics.shopFeedback.bought")}
              </ActionButton>
              <ActionButton action={action} values={{ token, status: "skipped" }} tone="default" onResult={onResult} onError={onError}>
                {t("tactics.shopFeedback.skipped")}
              </ActionButton>
            </>}
            <Explain details={explain} topic="shop" />
          </div>
        </>
      )}
      {feedback && <Report key={feedback.token} feedback={feedback} action={action} explain={explain} hasPlan={!!active} />}
    </section>
  )
}

export function TargetMembers({ progress, t }: { progress: NonNullable<TacticsState["target_progress"]>; t: Translate }) {
  if (!progress.has_records) return null
  return (
    <div className="jcc-target-members" style={{ display: "flex", flexWrap: "wrap", gap: "5px 18px", marginTop: "11px",
      fontSize: "13px", lineHeight: 1.6, overflowWrap: "anywhere" }}>
      {(["board", "bench", "reported", "pending"] as const).map(area => progress[area].length > 0 && (
        <div key={area}><strong style={{ color: area === "pending" ? "#ffdb92" : "#8ee3cf" }}>{t(`tactics.planArea.${area}`)}</strong>
          {"　"}{progress[area].join(" · ")}
        </div>
      ))}
      {!!progress.gaps?.length && <div style={{ flexBasis: "100%" }}>
        <strong style={{ color: "#8ee3cf" }}>{t("tactics.planGaps")}</strong>{"　"}
        {progress.gaps.map(gap => t("tactics.planGap", { name: gap.name, count: gap.count, stars: gap.stars })).join(" · ")}
      </div>}
    </div>
  )
}

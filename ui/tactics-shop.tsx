import { ActionButton, useState } from "@neko/plugin-ui"
import { Explain, useReadingVisible } from "./tactics-kit"
import { ShopFacts, ShopReport, toggleShopSlot } from "./tactics-shop-feedback"
import type { EquipmentAction, ExplainProps, TacticsState, Translate } from "./tactics-types"

type Plan = NonNullable<TacticsState["shop_plan"]>
type ShopProps = { state: TacticsState; action?: EquipmentAction; explain: ExplainProps; origin?: string }

export function orderTitle(plan: Plan, t: Translate) {
  if (plan.gold == null) return t("tactics.planGold")
  const first = plan.buys[0]
  if (!first) return t("tactics.shopHold")
  const name = [first.form, first.name].filter(Boolean).join(" ")
  if (first.stars === 1) return t("tactics.shopFill", { name })
  return t(first.available > first.count && first.count === 1 ? "tactics.shopCheaper" : "tactics.shopFirst",
    { name, count: first.count, price: first.cost, stars: first.stars })
}

function shopOffers(plan: Plan) {
  return [...plan.buys, ...plan.deferred].flatMap((row, order) => {
    const pick = "reason" in row ? null : row
    const slots = row.slots ?? []
    const selected = pick?.buy_slots ?? (pick ? slots.filter(([, price]) => price != null)
      .sort(([a, left], [b, right]) => (left ?? Infinity) - (right ?? Infinity) || a - b)
      .slice(0, pick.count).map(([position]) => position) : [])
    return slots.map(([position, price]) => ({
      position, price, row, pick: selected.includes(position) ? pick : null, order,
    }))
  }).sort((left, right) => left.position - right.position)
}

function ShopRow({ offers, t, origin, selected, onPick }: {
  offers: ReturnType<typeof shopOffers>; t: Translate; origin?: string; selected: number[];
  onPick?: (position: number) => void
}) {
  const CardElement = onPick ? "button" : "div"
  const reporting = selected.length > 0
  return (
    <div className="jcc-shop-order" role="group" aria-label={t("tactics.shopCandidates")}>
      {offers.map(({ position, row, price, pick: recommended, order }) => {
        const pick = reporting ? null : recommended
        const name = [row.form, row.name].filter(Boolean).join(" ")
        let note = ""
        if (price == null) note = t("tactics.planSkip.price")
        else if (pick) note = pick.stars > 1 ? t("tactics.planStar", { stars: pick.stars }) : t("tactics.planMissing")
        else if (!reporting && "reason" in row && row.reason !== "other" && row.reason !== "gold") {
          note = t(`tactics.planSkip.${row.reason}`, { short: row.short ?? 0 })
        } else if (!reporting && !("reason" in row)) note = t("tactics.shopExtra")
        return (
          <CardElement className={pick ? "jcc-offer jcc-shop-pick" : "jcc-offer"} key={position}
            data-priority={pick ? order === 0 ? "first" : "next" : "hold"}
            {...(onPick ? { type: "button", "aria-pressed": String(selected.includes(position)), onClick: () => onPick(position) } : {})}>
            <span className="jcc-offer-art">
              {row.portrait_url && <img key={row.portrait_url} alt="" width={88} height={88}
                src={origin ? new URL(row.portrait_url, origin).href : row.portrait_url}
                onError={event => { event.currentTarget.style.display = "none" }} />}
              {pick && <small>{t(order === 0 ? "tactics.shopPriority" : "tactics.shopThen")}</small>}
              {selected.includes(position) && <small className="jcc-offer-mark">{t("tactics.shopSelected")}</small>}
            </span>
            <span className="jcc-offer-label"><strong>{name}</strong>
              <b>{price == null ? "—" : t("tactics.shopPrice", { price })}</b>
            </span>
            {note && <span className="jcc-offer-note">{note}</span>}
            {pick && <span className="jcc-offer-step">{t("tactics.planStep", { prices: pick.prices.join(" + "), left: pick.remaining })}</span>}
          </CardElement>
        )
      })}
    </div>
  )
}

function SelectedPurchase({ cards, plan, t }: { cards: ReturnType<typeof shopOffers>; plan: Plan; t: Translate }) {
  const counts = new Map<string, number>()
  let cost: number | null = 0
  for (const { row, price } of cards) {
    const name = [row.form, row.name].filter(Boolean).join(" ")
    counts.set(name, (counts.get(name) ?? 0) + 1)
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
    <div className="jcc-shop-selected-call" aria-live="polite">
      <h2>{t("tactics.shopSelectedTitle", { names })}</h2>
      <strong>{balance}</strong>
      {left != null && left >= 0 && left < plan.floor && <span>{t("tactics.shopFloor", { gold: plan.floor })}</span>}
      <span>{t("tactics.shopTellYui")}</span>
    </div>
  )
}

function BuyOrder({ state, action, explain, origin, plan }: ShopProps & { plan: Plan }) {
  const { t, onResult, onError } = explain
  const { shop_token: token, shop_feedback: feedback } = state
  const [selected, setSelected] = useState<number[]>([])
  const first = plan.buys[0]
  const changingPace = feedback?.outcome === "still_losing" && plan.deferred.some(row => row.reason === "pressure")
  const offers = shopOffers(plan)
  const canReport = Boolean(action && token)
  return (
    <>
      {selected.length > 0 && <SelectedPurchase cards={offers.filter(offer => selected.includes(offer.position))}
        plan={plan} t={t} />}
      <ShopRow offers={offers} t={t} origin={origin} selected={selected}
        onPick={canReport ? slot => setSelected(toggleShopSlot(selected, slot)) : undefined} />
      {canReport && <div className="jcc-shop-prompt" aria-live="polite">
        {selected.length ? t("tactics.shopSelectedCount", { count: selected.length }) : t("tactics.shopTapCards")}
      </div>}
      <div className="jcc-shop-actions">
        {action && token && <>
          {(first || selected.length > 0) && <ActionButton action={action}
            values={{ token, status: "bought", ...(selected.length ? { slots: selected } : {}) }}
            tone="primary" onResult={onResult} onError={onError}>
            {t(selected.length ? "tactics.shopRecordSelection" : "tactics.shopFeedback.bought")}
          </ActionButton>}
          <ActionButton action={action} values={{ token, status: "skipped" }} tone="default" onResult={onResult} onError={onError}>
            {t("tactics.shopTellYuiSkip")}
          </ActionButton>
        </>}
        <Explain details={explain} topic="shop" />
      </div>
      <details className="jcc-shop-plan-details" open={selected.length === 0}>
        <summary>{t("tactics.shopFullPlan")}</summary>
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
      </details>
    </>
  )
}

export function PurchasePlan({ state, action, explain, origin }: ShopProps) {
  const { t } = explain
  const { shop_plan: plan, shop_token: token, shop_feedback: feedback, shop_inputs: inputs } = state
  const fresh = useReadingVisible(state.shop_input_until_ms ?? plan?.until_ms ?? 0)
  const active = fresh && plan
  const edit = fresh && action && token && inputs
  if (!active && !feedback && !edit) return null
  const known = active && [...plan.buys, ...plan.deferred].reduce((sum, row) => sum + (row.slots?.length ?? 0), 0)
  return (
    <section className="jcc-shop-plan" aria-label={t("tactics.planTitle")}
      style={{ marginTop: "14px", color: "#eef3fc", fontSize: "14px", lineHeight: 1.55, overflowWrap: "anywhere" }}>
      <header className="jcc-shop-head">
        <div className="jcc-shop-byline">
          <i aria-hidden="true" />
          <strong>{state.role ?? "Yui"}</strong>
          <span>{t(active || edit ? "tactics.planTitle" : "tactics.shopFeedback")}</span>
        </div>
        {(active || edit) && state.shop_source && <span className="jcc-shop-source">
          {t(state.shop_source === "screen" ? "tactics.shopScreen" : "tactics.shopSpoken")}
          {known && known < 5 ? ` · ${t("tactics.shopPartial", { count: known })}` : ""}
        </span>}
      </header>
      {active && <BuyOrder key={state.shop_row_key ?? "read"} state={state} plan={active} action={action} explain={explain} origin={origin} />}
      {edit && <details className="jcc-shop-facts" open={inputs.gold == null || undefined}>
        <summary>{t(inputs.gold == null ? "tactics.planGold" : "tactics.shopEditInputs")}</summary>
        <ShopFacts key={state.shop_row_key} action={action} token={token} explain={explain} inputs={inputs} />
      </details>}
      {feedback && <ShopReport key={feedback.token} feedback={feedback} action={action} explain={explain} hasPlan={!!active} />}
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

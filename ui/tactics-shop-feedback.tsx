import { ActionButton, Button, Inline, useState } from "@neko/plugin-ui"
import type { EquipmentAction, ExplainProps, ShopInputs, TacticsState, Translate } from "./tactics-types"

type Feedback = NonNullable<TacticsState["shop_feedback"]>
type ShopAction = { action: EquipmentAction; token: string; explain: ExplainProps }

export function shopReportText(report: Pick<Feedback, "picks" | "status" | "outcome">, t: Translate) {
  const names = report.picks.map(pick => {
    const name = [pick.form, pick.name].filter(Boolean).join(" ")
    const count = pick.count > 1 ? ` ×${pick.count}` : ""
    const prices = pick.prices
    const cost = prices?.length === pick.count && prices.every(price => price != null)
      ? t("tactics.shopPrice", { price: prices.reduce((sum, price) => sum + (price ?? 0), 0) })
      : t("tactics.planSkip.price")
    return `${name}${count} (${cost})`
  }).join(" · ")
  const action = report.status === "bought" ? t("tactics.shopBought", { names }) : t("tactics.shopSkipped")
  if (!report.outcome) return action
  return action + "  ·  " + t(report.outcome === "still_losing" ? "tactics.shopLosing" : "tactics.shopStable")
}

export function toggleShopSlot(selected: number[], slot: number) {
  return selected.includes(slot) ? selected.filter(index => index !== slot) : [...selected, slot].sort((a, b) => a - b)
}

const shopInputFields = [
  { key: "gold", label: "tactics.shopGoldNow", limit: 999 },
  { key: "reserve_gold", label: "tactics.shopReserve", limit: 999 },
  { key: "bench_slots", label: "tactics.shopBenchSlots", limit: 12 },
] as const

export function ShopFacts({ action, token, explain, inputs, balanceOnly = false }: ShopAction & {
  inputs: ShopInputs; balanceOnly?: boolean
}) {
  const { t, onResult, onError } = explain
  const [draft, setDraft] = useState<Partial<Record<keyof ShopInputs, string>>>({})
  const fields = balanceOnly ? shopInputFields.slice(0, 1) : shopInputFields
  const values: ShopInputs = {}
  let valid = true
  for (const { key, limit } of fields) {
    const text = draft[key]
    if (!text) continue
    const number = Number(text)
    if (number > limit) valid = false
    else if (number !== inputs[key]) values[key] = number
  }
  return (
    <div className="jcc-shop-edit jcc-shop-inputs">
      {fields.map(({ key, label, limit }) => (
        <label key={key}>{t(label)}
          <input type="text" inputMode="numeric" maxLength={String(limit).length}
            value={draft[key] ?? (inputs[key] == null ? "" : String(inputs[key]))}
            aria-invalid={draft[key] != null && Number(draft[key]) > limit ? "true" : undefined}
            placeholder="—" onInput={event => setDraft({
              ...draft, [key]: event.currentTarget.value.replace(/\D/g, ""),
            })} />
        </label>
      ))}
      {valid && Object.keys(values).length > 0
        ? <ActionButton action={action} values={{ token, status: balanceOnly ? "balance" : "inputs", ...values }}
          onResult={() => { setDraft({}); onResult() }}
          onError={onError}>{t(balanceOnly ? "tactics.shopSaveGold" : "tactics.shopRecalculate")}</ActionButton>
        : <Button disabled>{t(balanceOnly ? "tactics.shopSaveGold" : "tactics.shopRecalculate")}</Button>}
    </div>
  )
}

export function ShopReport({ feedback, action, explain, hasPlan }: {
  feedback: Feedback; action?: EquipmentAction; explain: ExplainProps; hasPlan: boolean
}) {
  const { t, onError, onResult, state } = explain
  const [editing, setEditing] = useState(false)
  const initial = feedback.selected ?? []
  const [selected, setSelected] = useState(initial)
  const { token, outcome, status } = feedback
  const bought = status === "bought"
  const currentGold = state?.facts?.gold
  const canBalance = feedback.can_balance && (editing || currentGold == null)
  const submit = (status: string, label: string) => action && (
    <ActionButton action={action} values={{ token, status }} tone="default" onResult={onResult} onError={onError}>{t(label)}</ActionButton>
  )
  return (
    <div className="jcc-shop-report">
      <Inline wrap gap={10} align="center">
        <strong role="status">{feedback.round}　{shopReportText(feedback, t)}</strong>
        {action && <button type="button" className="neko-button" data-tone="default"
          onClick={() => { setSelected(initial); setEditing(!editing) }} aria-expanded={editing ? "true" : "false"}>
          {t(editing ? "tactics.shopClose" : "tactics.shopEdit")}
        </button>}
      </Inline>
      {action && editing && feedback.offers?.length > 0 && (
        <div className="jcc-shop-corrections" role="group" aria-label={t("tactics.shopCorrectCards")}>
          <span>{t("tactics.shopCorrectCards")}</span>
          <div className="jcc-shop-correction-cards">
            {feedback.offers.map((card, index) => (
              <button key={index} type="button" className="jcc-shop-chip"
                aria-pressed={selected.includes(index) ? "true" : "false"}
                onClick={() => setSelected(toggleShopSlot(selected, index))}>
                {[card.form, card.name].filter(Boolean).join(" ")}
                <span>{card.cost == null ? "—" : t("tactics.shopPrice", { price: card.cost })}</span>
              </button>
            ))}
          </div>
          {selected.join() === initial.join()
            ? <Button disabled>{t("tactics.shopSaveCorrection")}</Button>
            : <ActionButton action={action} values={{ token, status: selected.length ? "bought" : "skipped", slots: selected }}
              onResult={onResult} onError={onError}>{t("tactics.shopSaveCorrection")}</ActionButton>}
        </div>
      )}
      {action && canBalance && (
        <ShopFacts action={action} token={token} explain={explain} balanceOnly
          inputs={{ gold: typeof currentGold === "number" ? currentGold : undefined }} />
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
        : outcome === "stabilized" ? "tactics.shopResume" : bought
          ? currentGold == null ? "tactics.shopRecheck" : "tactics.shopRecheckStars"
          : "tactics.shopWait")}</span>}
    </div>
  )
}

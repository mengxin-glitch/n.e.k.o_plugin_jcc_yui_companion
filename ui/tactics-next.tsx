import { ActionButton, Button } from "@neko/plugin-ui"
import { useReadingVisible } from "./tactics-kit"
import type { EquipmentAction, ExplainProps, TacticsState } from "./tactics-types"

export function NextMove({ state, explain, equipment, onEquipment, onLineup, origin }: {
  state: TacticsState; explain: ExplainProps; equipment?: EquipmentAction;
  onEquipment: () => void; onLineup: () => void; origin?: string
}) {
  const { t, onResult, onError } = explain
  const lineup = state.target_lineup?.lineup
  const progress = state.target_progress
  const carry = lineup?.carries[0]
  const carryName = carry && [carry.form, carry.hero].filter(Boolean).join(" ")
  const artwork = lineup?.board?.find(unit => unit.carry && unit.hero === carryName)
  const board = state.roster?.board
  const boardVisible = useReadingVisible(board?.until_ms ?? 0)
  const gearVisible = useReadingVisible(board?.gear_until_ms ?? board?.until_ms ?? 0)
  if (!lineup || !progress || !carry || !state.shop_feedback || state.shop_feedback.round !== state.facts?.round) return null

  const matches = boardVisible ? board?.members.filter(unit =>
    unit.name === carry.hero && (!carry.form || !unit.form || unit.form === carry.form)) ?? [] : []
  const actual = matches.length === 1 && (!carry.form || matches[0].form === carry.form) ? matches[0] : undefined
  const worn = actual && (gearVisible || actual.confirmed_fields?.includes("equipment")) ? actual.items : []
  const checked = new Set(state.shop_feedback.picks.map(pick => [pick.form, pick.name].filter(Boolean).join(" ")))
  const pending = progress.pending.filter(name => !checked.has(name))
  const source = (url: string) => origin ? new URL(url, origin).href : url
  return (
    <section className="jcc-next-move" aria-label={t("tactics.nextMove")}>
      {artwork?.portrait_url && <img className="jcc-next-portrait" src={source(artwork.portrait_url)} width={54} height={54} alt=""
        onError={event => { event.currentTarget.hidden = true }} />}
      <div className="jcc-next-carry">
        <strong>{t("tactics.nextCarry", { name: carryName })}</strong>
        <div className="jcc-next-items">
          <span>{t("tactics.nextGuideItems")}</span>
          {carry.items.slice(0, 3).map(item => {
            const icon = artwork?.item_icons?.find(icon => icon.name === item)
            return <span className="jcc-next-item" key={item}>
              {icon && <img src={source(icon.url)} width={22} height={22} alt=""
                onError={event => { event.currentTarget.hidden = true }} />}{item}
            </span>
          })}
        </div>
        <div className="jcc-next-worn">
          {worn.length ? t("tactics.nextWorn", { names: worn.map(item => item.name).join(" · ") })
            : t(matches.length > 1 ? "tactics.gearMultiple"
              : actual?.equipment_complete && gearVisible ? "tactics.gearEmpty" : "tactics.gearUnknown")}
          {!!worn.length && !actual?.equipment_complete && <span> · {t("tactics.gearPartial")}</span>}
        </div>
      </div>
      <div className="jcc-next-actions">
        {equipment && <ActionButton action={equipment} tone="default"
          values={{ champion: carry.hero, form: carry.form ?? "", options: carry.items.slice(0, 3) }}
          onResult={() => { onResult(); onEquipment() }} onError={onError}>{t("tactics.nextCompare")}</ActionButton>}
        <Button tone="default" onClick={onLineup}>{t("tactics.nextLineup")}</Button>
        {pending.length > 0 && <small>{t("tactics.nextPending", { names: pending.slice(0, 2).join(" · ") })}</small>}
      </div>
    </section>
  )
}

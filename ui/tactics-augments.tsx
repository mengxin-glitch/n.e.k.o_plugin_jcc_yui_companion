import { useEffect, useState } from "@neko/plugin-ui"
import type { TacticsState, Translate } from "./tactics-types"

export function AugmentReading({ panel, t, origin }: {
  panel: NonNullable<TacticsState["augment_panel"]>; t: Translate; origin?: string
}) {
  const [expired, setExpired] = useState(0)
  const until = panel.until_ms
  useEffect(() => {
    const timer = setTimeout(() => setExpired(until), Math.max(0, until - Date.now()))
    return () => clearTimeout(timer)
  }, [until])
  if (until <= Date.now() || expired === until) return null
  const rules = panel.rules
  const labels = ["tactics.hexLeft", "tactics.hexMiddle", "tactics.hexRight"]
  return (
    <section className="jcc-live-augments" aria-label={t("tactics.hexHeading")}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "baseline", gap: "6px 14px", marginBottom: "10px" }}>
        <strong style={{ color: "#ffda88", fontSize: "15px" }}>{t("tactics.hexHeading")}</strong>
        <span style={{ color: "#cbdae1" }}>{t(panel.cards.length === 3 ? "tactics.hexVerified" : "tactics.hexPartial")}</span>
      </div>
      <div style={{ display: "grid", gap: "9px", gridTemplateColumns: "repeat(auto-fit, minmax(min(240px, 100%), 1fr))" }}>
        {labels.map((label, index) => {
          const card = panel.cards.find(item => item.slot === index + 1)
          const picked = card && card.name === rules.option
          const detail = rules.comparison?.find(item => item.name === card?.name)
          return (
            <div key={label} data-slot={index + 1} style={{ borderRadius: "9px", padding: "11px 13px", minWidth: 0,
              border: picked ? "1px solid #70d9c1" : "1px solid #455461", background: picked ? "#183c3f" : "#14242e" }}>
              <div style={{ display: "flex", justifyContent: "space-between", gap: "8px", color: "#b7cbd5", fontSize: "12px" }}>
                <span>{t(label)}{card && " · " + card.rarity}</span>
                {picked && <strong style={{ color: "#8befd5" }}>{t("tactics.hexPreferred")}</strong>}
              </div>
              {card ? <>
                <div style={{ display: "flex", alignItems: "center", gap: "10px", margin: "8px 0" }}>
                  {card.image_url && <img width={42} height={42} alt="" key={card.image_url}
                    src={origin ? new URL(card.image_url, origin).href : card.image_url}
                    onError={event => { event.currentTarget.style.display = "none" }} />}
                  <strong style={{ fontSize: "16px", lineHeight: 1.35 }}>{card.name}</strong>
                </div>
                <div style={{ color: "#dae6ec" }}>{card.effect ?? t("tactics.hexUnknownEffect")}</div>
                {!!detail?.notes.length && <div style={{ marginTop: "8px", color: "#93dacd" }}>{detail.notes[0]}</div>}
              </> : <div style={{ color: "#bdcbd4", marginTop: "9px" }}>{t("tactics.hexMissing")}</div>}
            </div>
          )
        })}
      </div>
      {!rules.option && <div style={{ marginTop: "9px" }}>{rules.question ?? rules.next}</div>}
    </section>
  )
}

import { useEffect, useState } from "@neko/plugin-ui"
import { Explain } from "./tactics-kit"
import type { ExplainProps, TacticsState, Translate } from "./tactics-types"

export function PurchasePlan({ plan, explain, t, origin }: {
  plan: NonNullable<TacticsState["shop_plan"]>; explain: ExplainProps; t: Translate; origin?: string
}) {
  const [expired, setExpired] = useState(0)
  const until = plan.until_ms
  useEffect(() => {
    const timer = setTimeout(() => setExpired(until), Math.max(0, until - Date.now()))
    return () => clearTimeout(timer)
  }, [until])
  if (until <= Date.now() || expired === until) return null
  const skipped = plan.deferred.filter(row => row.reason !== "other" && row.reason !== "gold")
  if (!plan.buys.length && !skipped.length && plan.gold != null) return null
  return (
    <section className="jcc-shop-plan" aria-label={t("tactics.planTitle")}
      style={{ marginTop: "12px", padding: "12px 14px", border: "1px solid #43636b", borderRadius: "9px",
        background: "#132630", color: "#e7f2f6", fontSize: "13px", lineHeight: 1.55, overflowWrap: "anywhere" }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: "6px 14px" }}>
        <strong style={{ color: "#91e3cf", fontSize: "15px" }}>{t("tactics.planTitle")}</strong>
        <strong style={{ color: "#ffdb92", fontVariantNumeric: "tabular-nums" }}>
          {plan.gold == null ? t("tactics.planGold") : t("tactics.planBalance", {
            gold: plan.gold, cost: plan.spend, left: plan.remaining ?? 0, floor: plan.floor,
          })}
        </strong>
      </div>
      {!!plan.buys.length && (
        <div style={{ display: "grid", gap: "8px", gridTemplateColumns: "repeat(auto-fit, minmax(min(220px, 100%), 1fr))", marginTop: "9px" }}>
          {plan.buys.map((row, index) => (
            <div key={index} className="jcc-shop-pick" style={{ display: "flex", alignItems: "center", minWidth: 0,
              background: "#1c3b42", borderRadius: "7px", padding: "9px", gap: "10px" }}>
              {row.portrait_url && <img width={44} height={44} alt="" key={row.portrait_url}
                style={{ borderRadius: "6px", objectFit: "cover" }}
                src={origin ? new URL(row.portrait_url, origin).href : row.portrait_url}
                onError={event => { event.currentTarget.style.display = "none" }} />}
              <div style={{ minWidth: 0 }}>
                <div><strong style={{ fontSize: "14px" }}>{index + 1}. {[row.form, row.name].filter(Boolean).join(" ")} ×{row.count}</strong>
                  <span style={{ color: "#ffdb92" }}> · {row.stars > 1 ? t("tactics.planStar", { stars: row.stars }) : t("tactics.planMissing")}</span>
                </div>
                <span style={{ color: "#c7dfe0" }}>{t("tactics.planStep", { prices: row.prices.join(" + "), left: row.remaining })}</span>
              </div>
            </div>
          ))}
        </div>
      )}
      {plan.check_slots > 0 && <div style={{ color: "#ffdb92", marginTop: "7px" }}>{t("tactics.planSpace", { count: plan.check_slots })}</div>}
      <div style={{ display: "flex", flexWrap: "wrap", gap: "5px 16px", marginTop: "8px", color: "#becfda" }}>
        {skipped.map((row, index) => (
          <span key={index}><strong>{[row.form, row.name].filter(Boolean).join(" ")}</strong> · {t(`tactics.planSkip.${row.reason}`, { short: row.short ?? 0 })}</span>
        ))}
      </div>
      <Explain details={explain} topic="shop" />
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

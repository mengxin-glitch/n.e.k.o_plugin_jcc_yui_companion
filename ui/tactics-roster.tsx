import { useEffect, useState } from "@neko/plugin-ui"
import type { RosterGroup, TacticsState, Translate } from "./tactics-types"

function UnitGroup({ group, location, t, origin }: {
  group: RosterGroup; location: "board" | "bench"; t: Translate; origin?: string
}) {
  const deadline = group.until_ms
  const [expired, setExpired] = useState(0)
  useEffect(() => {
    const timer = setTimeout(() => setExpired(deadline), Math.max(0, deadline - Date.now()))
    return () => clearTimeout(timer)
  }, [deadline])
  if (!group.members.length || deadline <= Date.now() || expired === deadline) return null
  const source = (url: string) => origin ? new URL(url, origin).href : url
  return (
    <div className="jcc-unit-group" data-location={location} style={{ marginTop: "12px" }}>
      <div style={{ display: "flex", flexWrap: "wrap", gap: "6px", alignItems: "baseline", marginBottom: "7px" }}>
        <strong style={{ fontSize: "13px", color: "#8ee3cf" }}>
          {t(`tactics.roster.${location}`, { count: group.members.length })}
        </strong>
        <span style={{ fontSize: "12px", color: "#bcc9d2" }}>
          {t("tactics.roster.age", { age: group.age_seconds })}
          {location === "board" && !group.complete && ` · ${t("tactics.roster.partial")}`}
        </span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(172px, 100%), 1fr))", gap: "6px" }}>
        {group.members.map((unit, index) => (
          <div key={`${index}-${unit.name}-${unit.form ?? ""}`} className="jcc-unit-card"
            style={{ display: "flex", gap: "9px", minWidth: 0, alignItems: "center", padding: "8px", background: "#18262e",
              border: "1px solid #3a4b54", borderRadius: "7px", overflowWrap: "anywhere" }}>
            {unit.portrait_url && (
              <img src={source(unit.portrait_url)} width={46} height={46} alt="" key={unit.portrait_url}
                onError={event => { event.currentTarget.style.display = "none" }}
                style={{ objectFit: "cover", flexShrink: 0, borderRadius: "6px", border: "1px solid #61737b" }} />
            )}
            <div style={{ minWidth: 0 }}>
              <div style={{ display: "flex", alignItems: "baseline", gap: "5px", flexWrap: "wrap", fontSize: "14px" }}>
                <strong>{[unit.form, unit.name].filter(Boolean).join(" ")}</strong>
                {unit.stars && <span style={{ color: "#ffcf73", letterSpacing: "1px", fontSize: "12px" }}>{"★".repeat(unit.stars)}</span>}
              </div>
              <div style={{ display: "flex", gap: "4px 7px", marginTop: "4px", flexWrap: "wrap", fontSize: "12px", color: "#c8d6dc" }}>
                {unit.items.map((item, slot) => (
                  <span key={`${slot}-${item.name}`} style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}>
                    {item.url && <img src={source(item.url)} alt="" width={20} height={20} key={item.url}
                      onError={event => { event.currentTarget.style.display = "none" }} style={{ borderRadius: "4px" }} />}
                    {item.name}
                  </span>
                ))}
                {!unit.items.length && t(unit.equipment_complete ? "tactics.roster.empty" : "tactics.roster.unknown")}
              </div>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}

export function MatchRoster({ roster, t, origin }: { roster: NonNullable<TacticsState["roster"]>; t: Translate; origin?: string }) {
  return (
    <div className="jcc-match-roster">
      {roster.board && <UnitGroup group={roster.board} location="board" origin={origin} t={t} />}
      {roster.bench && <UnitGroup group={roster.bench} location="bench" origin={origin} t={t} />}
    </div>
  )
}

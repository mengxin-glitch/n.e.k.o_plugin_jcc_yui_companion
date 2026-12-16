import { useEffect, useState } from "@neko/plugin-ui"
import { BoardGrid } from "./tactics-lineups"
import type { BoardUnit, RosterGroup, TacticsState, Translate } from "./tactics-types"

export function UnitGroup({ group, location, t, origin }: {
  group: RosterGroup; location: "board" | "bench" | "guide"; t: Translate; origin?: string
}) {
  const deadline = group.until_ms
  const [expired, setExpired] = useState(0)
  const gearDeadline = group.gear_until_ms ?? deadline
  const [gearExpired, setGearExpired] = useState(0)
  useEffect(() => {
    if (gearDeadline >= deadline || gearDeadline <= Date.now()) return
    const timer = setTimeout(() => setGearExpired(gearDeadline), gearDeadline - Date.now())
    return () => clearTimeout(timer)
  }, [gearDeadline, deadline])
  const showGear = gearDeadline > Date.now() && gearExpired !== gearDeadline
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
          {t(location === "guide" ? "tactics.guideAge" : "tactics.roster.age", { age: group.age_seconds })}
          {location === "board" && !group.complete && ` · ${t("tactics.roster.partial")}`}
        </span>
      </div>
      <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(172px, 100%), 1fr))", gap: "6px" }}>
        {group.members.map((unit, index) => {
          const keepItems = showGear || unit.confirmed_fields?.includes("equipment")
          const items = keepItems ? unit.items : []
          return (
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
                  {unit.carry && <span style={{ color: "#ffcf73", fontSize: "12px" }}>{t("tactics.boardCarryUnit")}</span>}
                  {unit.stars && <span style={{ color: "#ffcf73", letterSpacing: "1px", fontSize: "12px" }}>{"★".repeat(unit.stars)}</span>}
                </div>
                <div style={{ display: "flex", gap: "4px 7px", marginTop: "4px", flexWrap: "wrap", fontSize: "12px", color: "#c8d6dc" }}>
                  {items.map((item, slot) => (
                    <span key={`${slot}-${item.name}`} style={{ display: "inline-flex", alignItems: "center", gap: "4px" }}>
                      {item.url && <img src={source(item.url)} alt="" width={20} height={20} key={item.url}
                        onError={event => { event.currentTarget.style.display = "none" }} style={{ borderRadius: "4px" }} />}
                      {item.name}
                    </span>
                  ))}
                  {!items.length && t(keepItems && unit.equipment_complete ? "tactics.roster.empty" : "tactics.roster.unknown")}
                  {unit.confirmed_fields?.length && (
                    <span style={{ color: "#8ee3cf" }}>{t("tactics.playerConfirmed", {
                      fields: unit.confirmed_fields.map(field => t(`tactics.confirmed.${field}`)).join(" · "),
                    })}</span>
                  )}
                </div>
              </div>
            </div>
          )
        })}
      </div>
    </div>
  )
}

export function GuideReading({ guide, t, origin }: {
  guide: NonNullable<TacticsState["guide"]>; t: Translate; origin?: string
}) {
  const [row, setRow] = useState(0)
  const [expired, setExpired] = useState(0)
  const deadline = guide.until_ms
  useEffect(() => {
    const timer = setTimeout(() => setExpired(deadline), Math.max(0, deadline - Date.now()))
    return () => clearTimeout(timer)
  }, [deadline])
  if (deadline <= Date.now() || expired === deadline) return null
  const options = guide.options ?? []
  const current = options.find(option => option.row === row) ?? options[0] ?? guide
  const source = (url: string) => origin ? new URL(url, origin).href : url
  const board: BoardUnit[] = []
  for (const unit of current.members) {
    if (!unit.row || !unit.col) continue
    board.push({
      hero: [unit.form, unit.name].filter(Boolean).join(" "), carry: Boolean(unit.carry),
      row: unit.row - 1, col: unit.col - 1,
      portrait_url: unit.portrait_url ? source(unit.portrait_url) : undefined,
      items: unit.items.map(item => item.name),
      item_icons: unit.items.flatMap(item => item.url ? [{ name: item.name, url: source(item.url) }] : []),
    })
  }
  return (
    <div className="jcc-guide-reading">
      {options.length > 0 && <div style={{ display: "grid", gap: "6px" }}>
        <strong style={{ color: "#ffda88" }}>{t("tactics.guideOptions")}</strong>
        {options.map(option => {
          const carry = option.members.find(member => member.carry)
          const selected = current === option
          return (
            <button key={option.row} type="button" aria-pressed={selected} onClick={() => setRow(option.row)}
              style={{ display: "flex", gap: "6px 10px", flexWrap: "wrap", alignItems: "center", cursor: "pointer",
                padding: "8px 10px", borderRadius: "8px", textAlign: "left", color: "#ecf4f6", font: "inherit",
                border: selected ? "1px solid #70dbc1" : "1px solid #405461", background: selected ? "#1e4244" : "#14242e" }}>
              <strong>{t("tactics.guideRow", { row: option.row })}</strong>
              {carry && <span style={{ color: "#ffda88" }}>{t("tactics.boardCarryUnit")} · {carry.name}</span>}
              <span style={{ display: "flex", flexWrap: "wrap", gap: "3px" }}>
                {option.members.map((member, index) => member.portrait_url ? (
                  <img key={index} src={source(member.portrait_url)} alt={member.name} title={member.name} width={27} height={27}
                    style={{ borderRadius: "4px", border: member.carry ? "1px solid #ffda88" : "1px solid transparent" }} />
                ) : <span key={index}>{member.name}</span>)}
              </span>
              {!!option.matching_units?.length && <span style={{ color: "#8ee3cf" }}>
                {t("tactics.guideMatches", { names: option.matching_units.join(" · ") })}
              </span>}
            </button>
          )
        })}
      </div>}
      {board.length > 0 && <BoardGrid units={board} t={t} observed />}
      {!!guide.steps?.length && <div className="jcc-guide-steps" style={{ display: "grid", gap: "5px", marginTop: "10px" }}>
        <strong style={{ color: "#ffda88" }}>{t("tactics.guideSteps")}</strong>
        {guide.steps.map(step => (
          <div key={step.step} style={{ display: "flex", alignItems: "baseline", gap: "9px", background: "#14252f", padding: "6px 9px", borderRadius: "6px" }}>
            <strong style={{ whiteSpace: "nowrap", color: "#90e2d0" }}>{step.level
              ? t("tactics.guideLevel", { level: step.level }) : t("tactics.guideStep", { step: step.step })}</strong>
            <span>{step.units.join(" · ")}</span>
          </div>
        ))}
      </div>}
      <UnitGroup group={current} location="guide" origin={origin} t={t} />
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

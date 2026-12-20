import { useState } from "@neko/plugin-ui"
import { BoardGrid } from "./tactics-lineups"
import { useReadingVisible } from "./tactics-kit"
import type { BoardUnit, RosterGroup, TacticsState, Translate } from "./tactics-types"

function useRosterVisibility(group: RosterGroup) {
  const deadline = group.until_ms
  const gearDeadline = group.gear_until_ms ?? deadline
  const showGroup = useReadingVisible(deadline)
  const separateGear = useReadingVisible(gearDeadline < deadline ? gearDeadline : 0)
  return { showGroup, showGear: gearDeadline >= deadline ? showGroup : separateGear }
}

function visibleGear(unit: RosterGroup["members"][number], showGear: boolean, t: Translate) {
  const current = showGear || unit.confirmed_fields?.includes("equipment")
  const items = current ? unit.items ?? [] : []
  const label = items.length ? items.map(item => item.name).join(" · ")
    : t(current && unit.equipment_complete ? "tactics.roster.empty" : "tactics.roster.unknown")
  return { items, label }
}

export function ArenaRow({ group, location, t, origin }: {
  group: RosterGroup; location: "board" | "bench"; t: Translate; origin?: string
}) {
  const { showGroup, showGear } = useRosterVisibility(group)
  if (!showGroup || !group.members.length) return null
  const source = (url: string) => origin ? new URL(url, origin).href : url
  return (
    <span className="jcc-arena-row" data-location={location}>
      <span className="jcc-arena-label">
        {t(`tactics.roster.${location}`, { count: group.members.length })}
        {location === "board" && !group.complete && <small>{t("tactics.roster.partial")}</small>}
      </span>
      <span className="jcc-arena-pieces">
        {group.members.map((unit, index) => {
          const name = [unit.form, unit.name].filter(Boolean).join(" ")
          const { items, label } = visibleGear(unit, showGear, t)
          return (
            <span className="jcc-piece" key={`${index}-${name}`} title={`${name} · ${label}`}>
              {unit.stars && <b>{"★".repeat(unit.stars)}</b>}
              {unit.portrait_url && <img alt="" key={unit.portrait_url}
                src={source(unit.portrait_url)}
                onError={event => { event.currentTarget.style.display = "none" }} />}
              <span>{name}</span>
              {!!items.length && <span className="jcc-piece-gear">
                {items.map((item, slot) => item.url && (
                  <img key={`${slot}-${item.url}`} src={source(item.url)} alt={item.name}
                    onError={event => { event.currentTarget.style.display = "none" }} />
                ))}
              </span>}
            </span>
          )
        })}
      </span>
    </span>
  )
}

export function UnitGroup({ group, location, t, origin }: {
  group: RosterGroup; location: "board" | "bench" | "guide"; t: Translate; origin?: string
}) {
  const { showGroup, showGear } = useRosterVisibility(group)
  if (!group.members.length || !showGroup) return null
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
          const { items, label } = visibleGear(unit, showGear, t)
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
                  {!items.length && label}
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
  const fresh = useReadingVisible(guide.until_ms)
  if (!fresh) return null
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

import { ActionButton, Alert, Button, Inline, Stack, Text, useState } from "@neko/plugin-ui"
import type { LineupPath, BoardUnit, Lineup, TacticsState, Translate, EquipmentAction, ExplainProps, LineupActions } from "./tactics-types"
import { Explain, fieldStyle, theme, Pane, Chip, ScoreBar } from "./tactics-kit"

const boardRows = [0, 1, 2, 3]
const boardColumns = [0, 1, 2, 3, 4, 5, 6]

export function BoardGrid({ units, t, observed = false }: { units: BoardUnit[]; t: Translate; observed?: boolean }) {
  const [flipped, setFlipped] = useState(false)
  const rows = flipped ? [...boardRows].reverse() : boardRows
  const cell = (row: number, col: number) => units.find((unit) => unit.row === row && unit.col === col)
  const hex = "polygon(50% 0%, 100% 25%, 100% 75%, 50% 100%, 0% 75%, 0% 25%)"
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
        <span style={{ fontSize: "12px", opacity: 0.75 }}>{t(observed ? "tactics.guideBoard" : "tactics.boardHint")}</span>
        <Button onClick={() => { setFlipped(!flipped) }}>{t("tactics.boardFlip")}</Button>
      </div>
      <div className="jcc-board" style={{
        display: "flex", flexDirection: "column", alignItems: "center", padding: "12px 4px", borderRadius: "8px",
        background: "rgba(80,155,147,0.08)", width: "100%", minWidth: 0, boxSizing: "border-box",
      }}>
        {rows.map((row, index) => (
          <div key={row} className="jcc-board-row" style={{
            display: "grid", gridTemplateColumns: "repeat(7, minmax(0, 1fr))", width: "92%", maxWidth: "504px",
            gap: "0.7%", marginTop: index ? "max(-10px, -1.3%)" : 0, transform: `translateX(${row % 2 ? 3.6 : -3.6}%)`,
          }}>
            {boardColumns.map((col) => {
              const unit = cell(row, col)
              return (
                <div
                  key={col}
                  title={unit ? [unit.hero, ...unit.items].join(" · ") : ""}
                  style={{
                    minWidth: 0, width: "100%", aspectRatio: "10 / 11", position: "relative", overflow: "hidden", clipPath: hex,
                    display: "flex", alignItems: "center", justifyContent: "center",
                    background: unit?.carry ? theme.gold : unit ? theme.accent : "rgba(127,127,127,0.18)",
                    color: unit ? "#fff" : "inherit",
                  }}
                >
                  {unit?.portrait_url
                    ? <img
                        src={unit.portrait_url}
                        alt={unit.hero}
                        title={unit.hero}
                        onError={(event) => { event.currentTarget.style.display = "none" }}
                        style={{ width: "84%", height: "84%", objectFit: "cover", borderRadius: "50%", border: "1px solid rgba(255,255,255,0.75)" }}
                      />
                    : <span style={{
                        fontSize: "10px", lineHeight: "12px", fontWeight: 700, textAlign: "center", padding: "0 4px",
                        overflow: "hidden", maxHeight: "36px", textShadow: unit ? "0 1px 2px rgba(0,0,0,0.35)" : "none",
                      }}>
                        {unit?.hero ?? ""}
                      </span>}
                  {unit?.portrait_url && (
                    <span style={{
                      position: "absolute", left: "2px", right: "2px", bottom: unit.item_icons?.length ? "33%" : "20%", overflow: "hidden",
                      borderRadius: "4px", padding: "1px 2px", background: "rgba(0,0,0,0.76)",
                      color: "#fff", fontSize: "10px", lineHeight: "12px", textAlign: "center", whiteSpace: "nowrap", textOverflow: "ellipsis",
                    }}>
                      {unit.hero}
                    </span>
                  )}
                  {!!unit?.item_icons?.length && (
                    <span style={{ position: "absolute", bottom: "14%", left: 0, right: 0, display: "flex", justifyContent: "center", gap: "1px" }}>
                      {unit.item_icons.slice(0, 3).map((item, itemIndex) => (
                        <img
                          key={`${unit.hero}-${item.name}-${itemIndex}`}
                          src={item.url}
                          alt={item.name}
                          title={item.name}
                          onError={(event) => { event.currentTarget.style.display = "none" }}
                          style={{ width: "19%", aspectRatio: "1", objectFit: "cover", borderRadius: "2px", border: "1px solid rgba(255,255,255,0.8)" }}
                        />
                      ))}
                    </span>
                  )}
                </div>
              )
            })}
          </div>
        ))}
      </div>
      {!observed && <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: "7px" }}>
        <Chip tone="gold">{t("tactics.boardCarry")}</Chip>
        {units.filter((unit) => unit.items.length).map((unit, index) => (
          <div key={`${unit.hero}-${index}`} style={{ display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" }}>
            {unit.portrait_url && (
              <img
                src={unit.portrait_url}
                alt={unit.hero}
                title={unit.hero}
                onError={(event) => { event.currentTarget.style.display = "none" }}
                style={{ width: "26px", height: "26px", objectFit: "cover", borderRadius: "50%" }}
              />
            )}
            <strong>{unit.hero}</strong>
            {unit.carry && <Chip tone="gold">{t("tactics.boardCarryUnit")}</Chip>}
            {unit.items.map((name, itemIndex) => {
              const icon = unit.item_icons?.find((item) => item.name === name)
              return (
                <span key={`${unit.hero}-${name}-${itemIndex}`} style={{ display: "inline-flex", gap: "4px", alignItems: "center", fontSize: "12px" }}>
                  {icon && (
                    <img
                      src={icon.url}
                      alt={name}
                      title={name}
                      onError={(event) => { event.currentTarget.style.display = "none" }}
                      style={{ width: "22px", height: "22px", objectFit: "cover", borderRadius: "4px" }}
                    />
                  )}
                  {name}
                </span>
              )
            })}
          </div>
        ))}
      </div>}
    </div>
  )
}

export function SeasonPicks({ entries, pick, t, onResult, onError, explain }: {
  explain: ExplainProps
  entries: Lineup[]
  pick: EquipmentAction
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}) {
  return (
    <section className="jcc-season-picks">
      <h2 style={{ fontSize: "16px", margin: "0 0 12px" }}>{t("tactics.seasonPicks")}</h2>
      <div className="jcc-guide-grid" style={{ display: "grid", gap: "12px", gridTemplateColumns: "repeat(auto-fit, minmax(min(245px, 100%), 1fr))" }}>
        {entries.map(lineup => {
          const carry = lineup.carries[0]
          const units = lineup.board ?? []
          const main = units.find(unit => unit.carry)
          const name = main?.hero ?? [carry?.form, carry?.hero].filter(Boolean).join(" ")
          const items = main?.items?.length ? main.items : carry?.items ?? []
          return (
            <article key={lineup.lineup_id} className="jcc-guide" style={{ minWidth: 0, display: "grid", gap: "10px", padding: "14px", border: `1px solid ${theme.line}`, borderRadius: "8px" }}>
              <div className="jcc-guide-head" style={{ display: "flex", alignItems: "center", gap: "12px" }}>
                {main?.portrait_url && <img src={main.portrait_url} alt={name} width={54} height={54}
                  onError={event => { event.currentTarget.style.display = "none" }} />}
                <div>
                  <strong>{lineup.name}</strong>
                  {name && <small style={{ display: "block", marginTop: "4px" }}>{t("tactics.carry", { hero: name })}</small>}
                </div>
              </div>
              <div className="jcc-roster" style={{ display: "flex", gap: "4px", flexWrap: "wrap" }}>
                {lineup.units.map(hero => {
                  const portrait = units.find(unit => unit.hero === hero)?.portrait_url
                  return (
                    <span className="jcc-roster-unit" key={hero} title={hero}>
                      {portrait && <img src={portrait} alt={hero} width={30} height={30}
                        onError={event => { event.currentTarget.style.display = "none" }} />}
                      <span>{hero}</span>
                    </span>
                  )
                })}
              </div>
              {items.length > 0 && (
                <div className="jcc-guide-items">
                  {items.map((item, index) => {
                    const icon = main?.item_icons?.find(entry => entry.name === item)?.url
                    return (
                      <span key={`${index}-${item}`} title={item}>
                        {icon && <img src={icon} width={22} height={22} alt="" onError={event => { event.currentTarget.style.display = "none" }} />}
                        {item}
                      </span>
                    )
                  })}
                </div>
              )}
              <ActionButton action={pick} values={{ lineup_id: lineup.lineup_id }} tone="default" onResult={onResult} onError={onError}>
                {t("tactics.pickLineup")}
              </ActionButton>
              <Explain details={explain} topic={`preview.${lineup.lineup_id}`} />
            </article>
          )
        })}
      </div>
    </section>
  )
}

function LineupCard({ lineup, t, actions, targeted, onResult, onError, onVideos }: {
  lineup: Lineup
  t: Translate
  actions: LineupActions
  targeted: boolean
  onResult: () => void
  onError: (problem: Error) => void
  onVideos: () => void
  key?: string
}) {
  const fit = lineup.fit
  const matchedCarry = [fit?.carry_form, fit?.carry].filter(Boolean).join(" ")
  return (
    <Pane icon={targeted ? "⭐" : "🧩"} title={lineup.name} extra={targeted ? <Chip tone="accent">{t("tactics.targeted")}</Chip> : undefined}>
      <Stack gap={8}>
        {lineup.board?.length ? <BoardGrid units={lineup.board} t={t} /> : null}
        {lineup.units.length > 0 && <Text>{t("tactics.roster", { units: lineup.units.join(" · ") })}</Text>}
        {fit && fit.matching_units.length > 0 && (
          <Text>{t("tactics.inHand", { units: fit.matching_units.join(" · ") })}</Text>
        )}
        {fit?.missing_units && fit.missing_units.length > 0 && (
          <Text>{t("tactics.missingUnits", { units: fit.missing_units.join(" · ") })}</Text>
        )}
        {fit?.equipped_items && fit.equipped_items.length > 0 && (
          <Text>{t("tactics.lineupEquipped", { hero: matchedCarry, items: fit.equipped_items.join(" · ") })}</Text>
        )}
        {fit?.ready_items && fit.ready_items.length > 0 && (
          <Text>{t("tactics.haveItems", { items: fit.ready_items.join(" · ") })}</Text>
        )}
        {fit?.craftable_items && fit.craftable_items.length > 0 && (
          <Text>{t("tactics.craftItems", { items: fit.craftable_items.map(({ item }) => item).join(" · ") })}</Text>
        )}
        {lineup.carries.map((carry) => {
          const hero = [carry.form, carry.hero].filter(Boolean).join(" ")
          return (
            <Text key={hero}>
              {carry.items.length
                ? t("tactics.carryItems", { hero, items: carry.items.join(" · ") })
                : t("tactics.carry", { hero })}
            </Text>
          )
        })}
        {(["early_game", "leveling", "positioning", "augments"] as const).map((part) => (
          lineup[part] && <Text key={part}>{t(`tactics.${part}`, { detail: lineup[part] })}</Text>
        ))}
        {lineup.author && <Text>{t("tactics.author", { name: lineup.author })}</Text>}
        <Inline gap={8} wrap>
          {actions.pick && !targeted && (
            <ActionButton action={actions.pick} values={{ lineup_id: lineup.lineup_id }} tone="primary" onResult={onResult} onError={onError}>
              {t("tactics.pickLineup")}
            </ActionButton>
          )}
          <Explain details={actions.explain} topic={`lineup.${lineup.lineup_id}`} />
          {actions.ask && !actions.explain.action && (
            <ActionButton action={actions.ask} values={{ lineup_id: lineup.lineup_id }} onResult={onResult} onError={onError}>
              {t("tactics.askLineupDefault")}
            </ActionButton>
          )}
          {actions.videos && (
            <ActionButton
              action={actions.videos}
              values={{ query: lineup.name.slice(0, 30) }}
              onResult={() => { onResult(); onVideos() }}
              onError={onError}
            >
              {t("tactics.findVideos")}
            </ActionButton>
          )}
        </Inline>
      </Stack>
    </Pane>
  )
}

export function TargetLineupCard({ target, question, actions, role, t, onResult, onError }: {
  target: NonNullable<TacticsState["target_lineup"]>
  question?: TacticsState["lineup_question"]
  actions: LineupActions
  role: string
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}) {
  const [text, setText] = useState("")
  const { lineup, progress } = target
  const total = lineup.units.length
  return (
    <Pane
      icon="⭐"
      title={t("tactics.targetTitle", { name: lineup.name })}
      extra={actions.pick && (
        <ActionButton action={actions.pick} values={{ lineup_id: "" }} onResult={onResult} onError={onError}>
          {t("tactics.clearTarget")}
        </ActionButton>
      )}
    >
      <Stack gap={8}>
        {lineup.board?.length ? <BoardGrid units={lineup.board} t={t} /> : null}
        {progress ? (
          <>
            <ScoreBar label={t("tactics.targetProgress", { have: progress.have.length, total })} value={total ? Math.round(100 * progress.have.length / total) : 0} />
            {progress.missing.length > 0 && <Text>{t("tactics.missingUnits", { units: progress.missing.join(" · ") })}</Text>}
          </>
        ) : <Text>{t("tactics.targetNoBoard")}</Text>}
        <Explain details={actions.explain} topic={`lineup.${lineup.lineup_id}`} />
        {actions.ask && (
          <Inline gap={8} wrap align="end">
            <label style={{ flex: 1, minWidth: "180px" }}>
              {t("tactics.askLineupLabel", { role })}
              <input
                value={text}
                onChange={(event) => setText(event.currentTarget.value)}
                maxLength={80}
                placeholder={t("tactics.askLineupPlaceholder")}
                style={fieldStyle}
              />
            </label>
            <ActionButton
              action={actions.ask}
              values={{ lineup_id: lineup.lineup_id, question: text.trim() }}
              tone="primary"
              onResult={() => { setText(""); onResult() }}
              onError={onError}
            >
              {t("tactics.askLineupSend", { role })}
            </ActionButton>
          </Inline>
        )}
        {question && question.lineup_id === lineup.lineup_id && (
          <Text>{t(question.submitted ? "tactics.askLineupSubmitted" : "tactics.askLineupNotSubmitted", { role })}</Text>
        )}
      </Stack>
    </Pane>
  )
}

export function LineupSection({ state, find, actions, role, t, onResult, onError, onVideos }: {
  state?: TacticsState | null
  find: EquipmentAction
  actions: LineupActions
  role: string
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
  onVideos: () => void
}) {
  const lineups = state?.lineups
  const checkingMatch = state?.match_needs_confirmation === true
  const [path, setPath] = useState<LineupPath>(lineups?.mode ?? (state?.has_lineup_facts && !checkingMatch ? "fit" : "browse"))
  const visiblePath = checkingMatch && path === "fit" ? "browse" : path
  const [query, setQuery] = useState(lineups?.query ?? "")
  const target = state?.target_lineup
  const paths: LineupPath[] = checkingMatch ? ["search", "browse"] : ["fit", "search", "browse"]
  return (
    <Stack gap={12}>
      {target && (
        <TargetLineupCard target={target} question={state?.lineup_question} actions={actions} role={role} t={t} onResult={onResult} onError={onError} />
      )}
      <Pane icon="💬" title={t("tactics.consultTitle")}>
        <Stack gap={10}>
          <Inline gap={8} wrap>
            {paths.map((option) => (
              <Button key={option} tone={visiblePath === option ? "success" : "default"} onClick={() => { setPath(option) }}>
                {t(`tactics.consultPath.${option}`)}
              </Button>
            ))}
          </Inline>
          {visiblePath === "fit" && (
            <Stack gap={6}>
              <Text>{state?.has_lineup_facts ? t("tactics.fitBasis") : t("tactics.lineupStatus.needs_board")}</Text>
              <Inline gap={8}>
                <ActionButton action={find} values={{ mode: "fit" }} tone="primary" onResult={onResult} onError={onError}>
                  {t("tactics.fit")}
                </ActionButton>
              </Inline>
            </Stack>
          )}
          {visiblePath === "search" && (
            <Inline gap={8} wrap align="end">
              <label style={{ flex: 1, minWidth: "180px" }}>
                {t("tactics.consultQuery")}
                <input value={query} onChange={(event) => setQuery(event.currentTarget.value)} maxLength={30} style={fieldStyle} />
              </label>
              <ActionButton action={find} values={{ mode: "search", query: query.trim() }} tone="primary" onResult={onResult} onError={onError}>
                {t("tactics.consultSearch")}
              </ActionButton>
            </Inline>
          )}
          {visiblePath === "browse" && (
            <Inline gap={8}>
              <ActionButton action={find} values={{ mode: "browse" }} tone="primary" onResult={onResult} onError={onError}>
                {t("tactics.browse")}
              </ActionButton>
            </Inline>
          )}
        </Stack>
      </Pane>
      {lineups?.status === "ok" ? (
        <>
          {lineups.season && <Text>{t("tactics.guideVersion", { season: lineups.season, version: lineups.version })}</Text>}
          {lineups.stale && <Alert tone="warning" message={t(lineups.bundled ? "tactics.bundledLookup" : "tactics.cache")} />}
          {lineups.entries.map((lineup) => (
            <LineupCard
              key={lineup.lineup_id}
              lineup={lineup}
              t={t}
              actions={actions}
              targeted={target?.lineup.lineup_id === lineup.lineup_id}
              onResult={onResult}
              onError={onError}
              onVideos={onVideos}
            />
          ))}
        </>
      ) : lineups ? (
        <Text>{t(`tactics.lineupStatus.${lineups.status}`)}</Text>
      ) : null}
    </Stack>
  )
}

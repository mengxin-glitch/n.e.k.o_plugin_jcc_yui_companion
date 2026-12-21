import { ActionButton, Alert, Button, Card, Inline, Stack, Text, useState } from "@neko/plugin-ui"
import { advisorTopics } from "./tactics-types"
import type { AdvisorResult, Translate, EquipmentAction, ExplainProps, AdvisorTopic, AdvisorRow } from "./tactics-types"
import { Explain, fieldStyle, theme, Pane, TileGrid, Tile, Chip, ScoreBar } from "./tactics-kit"

export function MatchupSection({ result, scout, action, checkingMatch, t, onResult, onError, explain }: {
  scout?: AdvisorResult
  explain: ExplainProps
  result?: AdvisorResult
  action?: EquipmentAction
  checkingMatch: boolean
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}) {
  const [opponentText, setOpponentText] = useState("")
  const [preferScout, setPreferScout] = useState(true)
  const manual = result
  const usingScout = Boolean(scout && (preferScout || !manual))
  result = usingScout ? scout : manual
  const opponent = opponentText
    .split(/[、,，\n]+/)
    .map((name) => name.trim())
    .filter(Boolean)
    .slice(0, 12)
    .map((name) => ({ name }))
  return (
    <Stack gap={12}>
      <Pane icon="⚔️" title={t("tactics.matchup")}>
        <Text>{t("tactics.matchupHint")}</Text>
        {scout && (
          <Inline gap={8} wrap>
            <Button tone={usingScout ? "success" : "default"} onClick={() => { setPreferScout(true) }}>
              {t("tactics.scouted")}
            </Button>
            {manual && (
              <Button tone={!usingScout ? "success" : "default"} onClick={() => { setPreferScout(false) }}>
                {t("tactics.manualOpponent")}
              </Button>
            )}
          </Inline>
        )}
        <label style={{ display: "flex", flexDirection: "column", gap: "5px" }}>
          {t("tactics.matchupInput")}
          <textarea
            value={opponentText}
            onChange={(event) => setOpponentText(event.currentTarget.value)}
            maxLength={420}
            placeholder={t("tactics.matchupInputHint")}
            style={fieldStyle}
          />
        </label>
        {!checkingMatch && action && (
          <Inline gap={8}>
            <ActionButton
              action={action}
              values={{ topic: "matchup", opponent }}
              tone="primary"
              onResult={() => { setPreferScout(false); onResult() }}
              onError={onError}
            >
              {t("tactics.matchupRun")}
            </ActionButton>
          </Inline>
        )}
        {checkingMatch && <Alert tone="info" message={t("tactics.confirmMatch")} />}
        {result?.message && <Text>{result.message}</Text>}
        {result?.question && <Text>{result.question}</Text>}
        {result?.threat_summary && <Text>{result.threat_summary}</Text>}
        <Explain details={explain} topic={usingScout ? "scout" : "matchup"} />
        {result?.next && <div style={{ borderLeft: "3px solid #7252d8", padding: "8px 10px", background: "rgba(114,82,216,0.06)" }}>{result.next}</div>}
        {result?.version && (
          <Text>{t("tactics.analysisSource", {
            season: result.season ?? "",
            version: result.version,
            checked: result.version_checked_at ?? "",
          })}</Text>
        )}
        {result?.stale && <Alert tone="warning" message={t("tactics.searchCache")} />}
        {result?.basis && <Text>{result.basis}</Text>}
      </Pane>
      {!!result?.opponent_units?.length && (
        <Pane icon="👁️" title={t("tactics.matchupOpponents")}>
          <Inline gap={6} wrap>{result.opponent_units.map((name) => <Chip key={name}>{name}</Chip>)}</Inline>
          {!!result.threats?.length && (
            <TileGrid>
              {result.threats.map((threat) => (
                <Tile key={`${threat.champion}-${threat.stars ?? 0}`}>
                  <div style={{ display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" }}>
                    <strong>{threat.champion}</strong>
                    {threat.stars != null && threat.stars > 0 && <Chip>{t("tactics.stars", { count: threat.stars })}</Chip>}
                    {threat.role && <Chip>{threat.role}</Chip>}
                    {threat.damage && <Chip>{threat.damage}</Chip>}
                  </div>
                  {!!threat.equipment?.length && (
                    <Inline gap={5} wrap>{threat.equipment.map((item) => <Chip key={item}>{item}</Chip>)}</Inline>
                  )}
                </Tile>
              ))}
            </TileGrid>
          )}
          {!!result.active_traits?.length && (
            <Inline gap={6} wrap>
              {result.active_traits.map((trait) => (
                <Chip key={trait.name}>
                  {trait.name} {trait.count}{trait.active_tier != null ? ` · ${t("tactics.activeTraitTier", { tier: trait.active_tier })}` : ""}
                </Chip>
              ))}
            </Inline>
          )}
        </Pane>
      )}
      {!!result?.counter_items?.length && (
        <Pane icon="🛡️" title={t("tactics.matchupItems")}>
          {result.counter_items.map((need) => (
            <div key={need.need} style={{ display: "flex", flexDirection: "column", gap: "7px" }}>
              <strong>{need.need}</strong>
              <Text>{need.reason}</Text>
              {!!need.items.length && (
                <TileGrid>
                  {need.items.map((item) => (
                    <Tile key={item.item}>
                      <div style={{ display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" }}>
                        <strong>{item.item}</strong>
                        {item.ready && <Chip tone="good">{t("tactics.itemReady")}</Chip>}
                        {!item.ready && item.craftable_now && <Chip tone="accent">{t("tactics.itemCraftable")}</Chip>}
                      </div>
                      {item.champion && <Text>{t("tactics.itemTarget", { hero: item.champion })}</Text>}
                      {!!item.recipe.length && (
                        <Inline gap={5} wrap>{item.recipe.map((part, index) => <Chip key={`${part}-${index}`}>{part}</Chip>)}</Inline>
                      )}
                      {item.fit != null && <ScoreBar label={t("tactics.scoreFit")} value={item.fit} />}
                    </Tile>
                  ))}
                </TileGrid>
              )}
            </div>
          ))}
        </Pane>
      )}
      {!!result?.contested?.length && (
        <Alert tone="warning" message={t("tactics.contestedUnits", { units: result.contested.join(" · ") })} />
      )}
      {result?.contested_note && <Text>{result.contested_note}</Text>}
      {!!result?.unmatched_opponents?.length && (
        <Alert tone="warning" message={t("tactics.unmatchedOpponents", { units: result.unmatched_opponents.join(" · ") })} />
      )}
    </Stack>
  )
}

function advisorRows(topic: AdvisorTopic, result: AdvisorResult): AdvisorRow[] {
  switch (topic) {
    case "craft": return result.plan?.length ? result.plan : result.craftable ?? []
    case "loadout": return result.champions ?? []
    case "strength": return result.entries ?? []
    case "augments": return result.candidates ?? []
    case "emblems": return result.options ?? []
    case "stars": return result.levels ?? []
  }
}

function AdvisorTile({ row, index, topic, t }: {
  key?: string; row: AdvisorRow; index: number; topic: AdvisorTopic; t: Translate
}) {
  const title = row.item ?? row.champion ?? row.name ?? row.emblem ?? row.trait ?? (
    row.stars != null ? t("tactics.stars", { count: row.stars }) : t("tactics.analysisEntry", { index: index + 1 })
  )
  const score = row.score ?? row.fit ?? row.popularity
  const pairing = topic === "augments" ? row.pairing : undefined
  const detail = row.timing ?? row.detail ?? row.effect ?? row.ability_effect ?? row.note
  const tags = [
    row.fit_grade,
    row.role,
    row.to_tier != null ? t("tactics.emblemTier", { tier: row.to_tier }) : "",
    ...(Array.isArray(row.tags) ? row.tags : []),
  ].filter((tag): tag is string => Boolean(tag))
  const statFields = [
    "health", "starting_mana", "max_mana", "attack_damage", "attack_speed",
    "armor", "magic_resist", "attack_range", "crit_chance",
  ] as const
  const stats = statFields
    .filter((key) => row[key] != null)
    .map((key) => t(`tactics.starStat.${key}`, { value: row[key] }))
  const secondary = row.reasons ?? row.notes ?? []
  const items = Array.isArray(row.items)
    ? row.items.map((item) => typeof item === "string" ? item : `${item.item ?? ""}${item.fit != null ? ` ${item.fit}` : ""}`).filter(Boolean)
    : []
  const recipe = Array.isArray(row.recipe) ? row.recipe : Array.isArray(row.components_used) ? row.components_used : []
  const holders = Array.isArray(row.holders) ? row.holders.filter((holder) => holder.champion) : []
  return (
    <Tile key={`${String(title)}-${index}`}>
      <div style={{ display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" }}>
        <strong>{String(title)}</strong>
        {tags.map((tag: string) => <Chip key={tag}>{tag}</Chip>)}
        {score != null || pairing != null ? (
          <Chip tone="accent">
            {t(pairing != null ? "tactics.scoreSynergy" : "tactics.scoreValue")}{" "}
            {pairing != null ? `${pairing > 0 ? "+" : ""}${pairing}` : score}
          </Chip>
        ) : null}
      </div>
      {detail && <Text>{String(detail)}</Text>}
      {topic === "strength" && row.guide_uses != null && (
        <Text>{t("tactics.guideItemEvidence", {
          count: row.guide_uses,
          carries: row.carry_uses ?? 0,
        })}</Text>
      )}
      {topic === "strength" && row.guide_mentions != null && (
        <Text>{t("tactics.guideAugmentEvidence", { count: row.guide_mentions })}</Text>
      )}
      {topic === "loadout" && row.location && (
        <Chip>{t(`tactics.location.${row.location}`, { defaultValue: row.location })}</Chip>
      )}
      {topic === "loadout" && row.free_slots != null && (
        <Text>{t("tactics.freeSlots", { count: row.free_slots })}</Text>
      )}
      {topic === "loadout" && !!row.guide_items_missing?.length && (
        <Text>{t("tactics.guideItemsMissing", { items: row.guide_items_missing.join(" · ") })}</Text>
      )}
      {topic === "emblems" && row.emblems_needed != null && (
        <Text>{t("tactics.emblemsNeeded", {
          count: row.emblems_needed,
          from: row.from_tier ?? "—",
          to: row.to_tier ?? "—",
        })}</Text>
      )}
      {topic === "emblems" && row.next_effect && <Text>{row.next_effect}</Text>}
      {topic === "emblems" && row.trait && <Text>{t("tactics.emblemTrait", { trait: row.trait })}</Text>}
      {topic === "emblems" && row.is_target && <Chip tone="accent">{t("tactics.targetTrait")}</Chip>}
      {topic === "emblems" && row.ready && <Chip tone="good">{t("tactics.itemReady")}</Chip>}
      {topic === "emblems" && !row.ready && row.craftable_now && <Chip tone="accent">{t("tactics.itemCraftable")}</Chip>}
      {topic === "augments" && row.status === "unresolved" && (
        <Text>{t("tactics.unresolvedAugment", { variants: row.variants?.join(" · ") ?? "" })}</Text>
      )}
      {topic === "augments" && !!row.pairs_well?.length && (
        <Text>{t("tactics.augmentPairsWell", { reasons: row.pairs_well.join(" · ") })}</Text>
      )}
      {topic === "augments" && !!row.conflicts?.length && (
        <Text>{t("tactics.augmentConflicts", { reasons: row.conflicts.join(" · ") })}</Text>
      )}
      {topic === "craft" && row.stats && <Text>{row.stats}</Text>}
      {topic === "loadout" && !!row.items?.length && (
        <Stack gap={5}>
          {row.items.map((item, itemIndex) => (
            <div key={`${item.item}-${itemIndex}`} style={{ paddingLeft: "8px", borderLeft: `2px solid ${theme.line}` }}>
              <Inline gap={6} wrap align="center">
                <strong>{item.item}</strong>
                <Chip tone="accent">{t("tactics.scoreFit")} {item.fit}</Chip>
                {item.fit_grade && <Chip>{item.fit_grade}</Chip>}
              </Inline>
              {!!item.reasons?.length && <Text>{item.reasons.join(" · ")}</Text>}
            </div>
          ))}
        </Stack>
      )}
      {!!stats.length && <Text>{stats.join(" · ")}</Text>}
      {!!recipe.length && <Inline gap={5} wrap>{recipe.map((item: string, itemIndex: number) => <Chip key={`${item}-${itemIndex}`}>{item}</Chip>)}</Inline>}
      {topic !== "loadout" && !!items.length && <Text>{items.join(" · ")}</Text>}
      {!!holders.length && (
        <Inline gap={5} wrap>
          <Text>{t("tactics.possibleHolders")}</Text>
          {holders.map((holder) => (
            <Chip key={holder.champion}>
              {holder.champion}
              {holder.free_slots != null ? ` · ${t("tactics.freeSlots", { count: holder.free_slots })}` : ""}
            </Chip>
          ))}
        </Inline>
      )}
      {!!secondary.length && <Text>{secondary.join(" · ")}</Text>}
    </Tile>
  )
}

function AdvisorResultCard({ topic, result, t }: { topic: AdvisorTopic; result?: AdvisorResult; t: Translate }) {
  if (!result) return null
  const rows = advisorRows(topic, result)
  const craftAlternatives = topic === "craft"
    ? (result.craftable ?? []).filter((entry) => !result.plan?.some((planned) => planned.item === entry.item)).slice(0, 6)
    : []
  return (
    <Card>
      <Stack gap={9}>
        {result.version && (
          <Text>{t("tactics.analysisSource", {
            season: result.season ?? "",
            version: result.version,
            checked: result.version_checked_at ?? "",
          })}</Text>
        )}
        {result.stale && <Alert tone="warning" message={t("tactics.searchCache")} />}
        {result.message && <Text>{result.message}</Text>}
        {result.question && <Text>{result.question}</Text>}
        {result.next && <div style={{ borderLeft: "3px solid #7252d8", padding: "8px 10px", background: "rgba(114,82,216,0.06)" }}>{result.next}</div>}
        {result.basis && <Text>{result.basis}</Text>}
        {result.note && <Text>{result.note}</Text>}
        {topic === "stars" && result.champion && (
          <Text>{result.ability ? `${result.champion} · ${result.ability}` : result.champion}</Text>
        )}
        {topic === "augments" && !!result.picked?.length && (
          <Inline gap={6} wrap>
            <Text>{t("tactics.pickedAugments")}</Text>
            {result.picked.map((pick) => <Chip key={pick.name}>{pick.name}</Chip>)}
          </Inline>
        )}
        {topic === "augments" && !!result.notes?.length && (
          <Stack gap={4}>{result.notes.map((note, index) => <Text key={index}>{note}</Text>)}</Stack>
        )}
        {topic === "augments" && !!result.lineup_augments?.length && (
          <Stack gap={4}>
            <Text>{t("tactics.guideAugments")}</Text>
            {result.lineup_augments.map((guide) => (
              <Text key={`${guide.lineup}-${guide.augments.join("-")}`}>
                {guide.lineup} · {guide.augments.join(" · ")}
              </Text>
            ))}
          </Stack>
        )}
        {topic === "craft" && !!result.leftover_components?.length && (
          <Text>{t("tactics.remainingComponents", { items: result.leftover_components.join(" · ") })}</Text>
        )}
        {topic === "craft" && !!result.components?.length && (
          <Inline gap={6} wrap>
            <Text>{t("tactics.componentsAvailable")}</Text>
            {result.components.map((item, index) => <Chip key={`${item}-${index}`}>{item}</Chip>)}
          </Inline>
        )}
        {topic === "craft" && !!result.ready_items?.length && (
          <Inline gap={6} wrap>
            <Text>{t("tactics.readyItems")}</Text>
            {result.ready_items.map((item, index) => <Chip key={`${item}-${index}`}>{item}</Chip>)}
          </Inline>
        )}
        {topic === "craft" && !!result.one_away?.length && (
          <Text>{t("tactics.oneAway", { items: result.one_away.map((entry) => t("tactics.oneAwayItem", {
            item: entry.item, missing: entry.missing,
          })).join(" · ") })}</Text>
        )}
        {topic === "loadout" && !!result.swaps?.length && (
          <Stack gap={4}>
            <Text>{t("tactics.loadoutSwapHint")}</Text>
            {result.swaps.map((swap) => (
              <Text key={`${swap.item}-${swap.from}-${swap.to}`}>
                {swap.item}：{swap.from} → {swap.to}
                {swap.fit_now != null && swap.fit_after != null ? ` · ${t("tactics.swapFit", { before: swap.fit_now, after: swap.fit_after })}` : ""}
                {swap.note ? ` · ${swap.note}` : ""}
              </Text>
            ))}
          </Stack>
        )}
        {topic === "craft" && !!Object.keys(result.contested_components ?? {}).length && (
          <Text>{t("tactics.contestedComponents", {
            items: Object.entries(result.contested_components ?? {})
              .map(([item, names]) => `${item}（${names.join("、")}）`)
              .join(" · "),
          })}</Text>
        )}
        {!!(result.unmatched ?? result.unmatched_champions)?.length && (
          <Alert tone="warning" message={t("tactics.unmatchedChampions", {
            units: (result.unmatched ?? result.unmatched_champions ?? []).join(" · "),
          })} />
        )}
        {!!result.unresolved?.length && (
          <Alert tone="info" message={t("tactics.unresolvedAugments", {
            names: result.unresolved.map((entry) => entry.name).join(" · "),
          })} />
        )}
        {rows.map((row, index) => (
          <AdvisorTile key={`${topic}-${index}`} row={row} index={index} topic={topic} t={t} />
        ))}
        {craftAlternatives.length > 0 && (
          <Stack gap={5}>
            <Text>{t("tactics.craftableAlternatives")}</Text>
            {craftAlternatives.map((entry) => (
              <Inline key={entry.item} gap={6} wrap align="center">
                <strong>{entry.item}</strong>
                {entry.champion && <Text>{t("tactics.itemTarget", { hero: entry.champion })}</Text>}
                {entry.fit != null && <Chip tone="accent">{t("tactics.scoreFit")} {entry.fit}</Chip>}
                {entry.timing && <Text>{entry.timing}</Text>}
                {!!entry.recipe?.length && entry.recipe.map((item, index) => (
                  <Chip key={`${item}-${index}`}>{item}</Chip>
                ))}
                {!!entry.reasons?.length && <Text>{entry.reasons.join(" · ")}</Text>}
              </Inline>
            ))}
          </Stack>
        )}
        {!rows.length && !result.message && !result.question && !result.next && (
          <Text>{t(result.status === "not_found" ? "tactics.emptyResult.not_found" : "tactics.emptyResult.unknown")}</Text>
        )}
      </Stack>
    </Card>
  )
}

export function AdvisorSection({ action, results, checkingMatch, t, onResult, onError, explain }: {
  explain: ExplainProps
  action?: EquipmentAction
  results?: Record<string, AdvisorResult>
  checkingMatch: boolean
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}) {
  const [topic, setTopic] = useState<AdvisorTopic>("craft")
  const [champion, setChampion] = useState("")
  const [namesText, setNamesText] = useState("")
  const [kind, setKind] = useState<"equipment" | "augment">("equipment")
  const names = namesText.split(/[、,，\n]+/).map((name) => name.trim()).filter(Boolean).slice(0, 6)
  const result = results?.[topic]
  const values = {
    topic,
    ...(topic === "strength" ? { kind, champion: champion.trim() || undefined, names } : {}),
    ...(topic === "augments" ? { names } : {}),
    ...(topic === "stars" ? { champion: champion.trim() } : {}),
  }
  return (
    <Stack gap={10}>
      <Pane icon="🧠" title={t("tactics.analyze")}>
        <Inline gap={8} wrap align="end">
          <label>
            {t("tactics.analysisTopic")}
            <select value={topic} onChange={(event) => setTopic(event.currentTarget.value as AdvisorTopic)} style={fieldStyle}>
              {advisorTopics.map((option) => (
                <option key={option} value={option}>{t(`tactics.analysis.${option}`)}</option>
              ))}
            </select>
          </label>
          {topic === "strength" && (
            <>
              <label>
                {t("tactics.strengthKind")}
                <select value={kind} onChange={(event) => setKind(event.currentTarget.value as "equipment" | "augment")} style={fieldStyle}>
                  <option value="equipment">{t("tactics.searchCategoryOption.equipment")}</option>
                  <option value="augment">{t("tactics.searchCategoryOption.augment")}</option>
                </select>
              </label>
              <label>
                {t("tactics.equipmentChampion")}
                <input value={champion} onChange={(event) => setChampion(event.currentTarget.value)} maxLength={36} style={fieldStyle} />
              </label>
            </>
          )}
          {topic === "stars" && (
            <label>
              {t("tactics.starChampion")}
              <input value={champion} onChange={(event) => setChampion(event.currentTarget.value)} maxLength={36} style={fieldStyle} />
            </label>
          )}
          {(topic === "strength" || topic === "augments") && (
            <label>
              {t("tactics.analysisNames")}
              <input value={namesText} onChange={(event) => setNamesText(event.currentTarget.value)} maxLength={180} style={fieldStyle} />
            </label>
          )}
          {!checkingMatch && action && (
            <ActionButton action={action} values={values} tone="primary" onResult={onResult} onError={onError}>
              {t("tactics.analysisRun")}
            </ActionButton>
          )}
        </Inline>
        {checkingMatch && <Alert tone="info" message={t("tactics.confirmMatch")} />}
      </Pane>
      <AdvisorResultCard topic={topic} result={result} t={t} />
      <Explain details={explain} topic={topic} />
    </Stack>
  )
}

import { ActionButton, Alert, Button, Card, FileDownload, Heading, Inline, Page, RefreshButton, Stack, StatusBadge, Switch, Text, useEffect, useState } from "@neko/plugin-ui"
import type { PluginSurfaceProps } from "@neko/plugin-ui"

const metrics = ["round", "health", "gold", "level"] as const
const outcomes = ["battle_win", "battle_loss", "match_win", "match_loss"] as const
const searchCategories = ["auto", "hero", "trait", "equipment", "augment"] as const

type Metric = typeof metrics[number]
type Outcome = typeof outcomes[number]
type DisplayMode = "normal" | "focus" | "fullscreen"
const sections = ["match", "lineup", "equipment", "matchup", "videos", "library"] as const
type Section = typeof sections[number]
type LineupPath = "fit" | "search" | "browse"
type BoardItemIcon = { name: string; url: string }
type BoardUnit = {
  hero: string
  carry: boolean
  items: string[]
  portrait_url?: string
  item_icons?: BoardItemIcon[]
  row: number
  col: number
}
type Lineup = {
  name: string
  lineup_id: string
  units: string[]
  carries: { hero: string; form?: string; items: string[] }[]
  board?: BoardUnit[]
  fit?: {
    matching_units: string[]
    missing_units?: string[]
    carry?: string
    carry_form?: string
    equipped_items?: string[]
    ready_items?: string[]
    craftable_items?: { item: string }[]
  }
  early_game?: string
  leveling?: string
  positioning?: string
  augments?: string
  author?: string
}
type LineupResult = {
  mode: "fit" | "browse" | "search"
  query?: string
  status: "ok" | "not_found" | "needs_board" | "unavailable" | "updated"
  entries: Lineup[]
  season?: string
  version?: string
  stale: boolean
}
type TacticsState = {
  local_board?: {
    status: "waiting" | "reading" | "unavailable" | "read" | "lobby"
    age?: number
    gold?: number
    health?: number
    round?: string
    shop?: string[]
    item_bar?: string[]
    equipment?: string[]
  } | null
  role?: string
  auto_explain?: boolean
  explain_tokens?: Record<string, string>
  explanation?: { token: string; status: "sending" | "submitted" | "failed" } | null
  facts?: Partial<Record<Metric | "win_streak" | "loss_streak", string | number>>
  match_needs_confirmation?: boolean
  has_lineup_facts?: boolean
  advice_round?: string
  advice?: { next: string; reason?: string; recheck?: string }[]
  lineups?: LineupResult
  equipment?: EquipmentResult
  reaction?: { outcome: Outcome; persona: string; round?: string }
  reaction_delivery?: {
    outcome: Outcome
    persona: string
    round?: string
    submitted: boolean
    status?: "recorded" | "muted" | "pending" | "previewed" | "retry_wait" | "submitted" | "failed"
  } | null
  match_outcome?: "match_win" | "match_loss" | "zero_health" | null
  preview_lineups?: Lineup[]
  recap?: {
    round: string
    picked: string[]
    advice: string[]
    action?: string
    spent?: number
    outcome?: string
  }[]
  search?: SearchResult | null
  catalogue?: CatalogueStatus
  catalogue_refresh?: { status: "refreshing" | "current" | "stale" | "unavailable"; version?: string } | null
  target_lineup?: { lineup: Lineup; progress: { have: string[]; missing: string[] } | null } | null
  lineup_question?: { lineup_id: string; name: string; question: string; submitted: boolean } | null
  videos?: VideoResult | null
  analysis?: Record<string, AdvisorResult>
  match_revision?: number
  recent_events?: {
    type: string
    priority: "critical" | "normal"
    summary: string
    source: string
  }[]
  event_narration?: {
    pending_count: number
    deferred_count: number
    dropped_duplicates: number
    last_outcome?: { status: "previewed" | "submitted" | "retry_wait" | "failed"; summaries: string[] } | null
  }
  match_fact_provenance?: Partial<Record<Metric, { source: string; age_seconds: number }>>
}
type Video = {
  title: string
  author: string
  url: string
  duration: string
  plays: number | null
  published: string
  description: string
}
type VideoResult = {
  status: "ok" | "not_found" | "unavailable" | "query_required"
  keyword?: string
  search_url?: string
  videos?: Video[]
}
type AdvisorResult = {
  threat_summary?: string
  opponent_source?: string
  status?: string
  message?: string
  question?: string
  next?: string
  ability?: string
  champion?: string
  basis?: string
  note?: string
  season?: string
  version?: string
  version_checked_at?: string
  stale?: boolean
  opponent_units?: string[]
  threats?: { champion: string; stars?: number; role?: string; equipment?: string[]; damage?: string }[]
  active_traits?: { name: string; count: number; active_tier?: number }[]
  counter_items?: {
    need: string
    reason: string
    items: { item: string; ready: boolean; craftable_now: boolean; recipe: string[]; champion?: string; fit?: number }[]
  }[]
  contested?: string[]
  contested_note?: string
  unmatched?: string[]
  unmatched_champions?: string[]
  unmatched_opponents?: string[]
  unresolved?: { name: string; variants?: string[] }[]
  notes?: string[]
  lineup_augments?: { lineup: string; augments: string[] }[]
  needs?: { need: string; detail: string; champion?: string; items?: string[]; candidates?: string[] }[]
  wanted_components?: string[]
  contested_components?: Record<string, string[]>
  components?: string[]
  ready_items?: string[]
  slots?: { champion?: string; item?: string; score?: number; reasons?: string[] }[]
  plan?: { item: string; champion: string; components_used?: string[]; timing?: string; fit?: number }[]
  craftable?: { item: string; champion?: string; recipe?: string[]; timing?: string; fit?: number; reasons?: string[] }[]
  one_away?: { item: string; have: string[]; missing: string }[]
  leftover_components?: string[]
  champions?: {
    champion: string
    fit: number
    fit_grade?: string
    form?: string
    role?: string
    location?: string
    free_slots?: number | null
    items: { item: string; fit: number; fit_grade?: string; reasons?: string[] }[]
    guide_items_missing?: string[]
  }[]
  swaps?: { item: string; from: string; to: string; note?: string; fit_now?: number; fit_after?: number }[]
  entries?: {
    name?: string
    item?: string
    score?: number
    fit?: number
    fit_grade?: string
    popularity?: number
    guide_uses?: number
    carry_uses?: number
    guide_mentions?: number
    rarity?: string
    effect?: string
    note?: string
    champion?: string
    stars?: number
    health?: number | string
    starting_mana?: number | string
    max_mana?: number | string
    attack_damage?: number | string
    attack_speed?: number | string
    armor?: number | string
    magic_resist?: number | string
    attack_range?: number | string
    crit_chance?: number | string
    ability_effect?: string
  }[]
  candidates?: { name: string; pairs_well?: string[]; conflicts?: string[]; tags?: string[]; pairing?: number; status?: string; variants?: string[] }[]
  picked?: { name: string; tags?: string[] }[]
  options?: {
    emblem: string
    trait: string
    from_tier?: number
    to_tier?: number
    emblems_needed?: number
    ready?: boolean
    craftable_now?: boolean
    next_effect?: string
    is_target?: boolean
    holders?: { champion: string; role?: string; free_slots?: number | null }[]
    recipe?: string[]
  }[]
  levels?: {
    stars: number
    health?: number | string
    starting_mana?: number | string
    max_mana?: number | string
    attack_damage?: number | string
    attack_speed?: number | string
    armor?: number | string
    magic_resist?: number | string
    attack_range?: number | string
    crit_chance?: number | string
    ability_effect?: string
  }[]
}
type Translate = PluginSurfaceProps<TacticsState>["t"]
type SearchCategory = typeof searchCategories[number]
type SearchEntry = {
  type: string
  name: string
  cost?: number | string
  traits?: string[]
  ability?: string
  effect?: string
  stats?: string
  equipment_type?: string
  recipe?: string[]
  rarity?: string
  thresholds?: string
  tier_effects?: { tier: number; effect: string }[]
  reference_url?: string
}
type SearchResult = {
  query: string
  category: SearchCategory
  status?: string
  message?: string
  season?: string
  version?: string
  version_checked_at?: string
  stale?: boolean
  entries: SearchEntry[]
  unavailable_categories?: string[]
}
type CatalogueStatus = {
  season: string
  version: string
  checked_at: string
  stale: boolean
  issues: { resource: string; status: string }[]
} | null
type EquipmentChoice = {
  item: string
  champion: string
  form: string
  availability: "ready" | "craft" | "reference"
  location: string
  wearable: boolean
  free_slots: number | null
  additional_slots: number
  components_used?: string[]
  equipped_component?: string
  preview_required?: boolean
  reasons: string[]
  stats: string
  effect: string
}
type EquipmentResult = {
  status?: string
  advice?: string
  reason?: string
  question?: string
  version?: string
  stale?: boolean
  actions?: EquipmentChoice[]
  comparisons?: EquipmentChoice[]
  builds?: { champion: string; form: string; builds: { items: string[] }[] }[]
  unmatched_items?: string[]
}
type EquipmentAction = PluginSurfaceProps<TacticsState>["actions"][number]

type ExplainProps = {
  action?: EquipmentAction
  state?: TacticsState
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}

function Explain({ details, topic }: { details: ExplainProps; topic: string }) {
  const { action, state, t, onResult, onError } = details
  const token = state?.explain_tokens?.[topic]
  if (!action || !token) return null
  const receipt = state?.explanation?.token === token ? state.explanation : null
  const role = state?.role ?? "Yui"
  return (
    <Inline gap={8} wrap align="center">
      <ActionButton action={action} values={{ key: topic, token }} onResult={onResult} onError={onError}>
        {t("tactics.explain", { role })}
      </ActionButton>
      {receipt && (
        <span role="status" className="jcc-explain-receipt">
          {t(receipt.status === "failed" ? "tactics.responseNotSubmitted"
            : receipt.status === "sending" ? "tactics.responsePending" : "tactics.responseSubmitted", { role })}
        </span>
      )}
    </Inline>
  )
}

function assignmentLabel(choice: EquipmentChoice, t: Translate) {
  return t("tactics.equipmentAssignment", {
    item: choice.item,
    champion: [choice.champion, choice.form].filter(Boolean).join(" · "),
  })
}

function EquipmentCard({ action, result, t, onResult, onError, explain }: {
  explain: ExplainProps
  action: EquipmentAction
  result?: EquipmentResult
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}) {
  const [champion, setChampion] = useState("")
  const [form, setForm] = useState("")
  const [items, setItems] = useState("")
  const options = items.split(/[、,，]/).map((name) => name.trim()).filter(Boolean).slice(0, 3)
  const plan = result?.actions ?? []
  const comparisons = result?.comparisons ?? []
  const choices = comparisons.length ? comparisons : plan
  return (
    <Card>
      <Stack gap={10}>
        <Heading>{t("tactics.equipment")}</Heading>
        <Inline gap={12} wrap>
          <label>
            {t("tactics.equipmentChampion")}
            <input value={champion} onChange={(event) => setChampion(event.currentTarget.value)} maxLength={36} style={fieldStyle} />
          </label>
          <label>
            {t("tactics.equipmentForm")}
            <input value={form} onChange={(event) => setForm(event.currentTarget.value)} maxLength={36} style={fieldStyle} />
          </label>
          <label>
            {t("tactics.equipmentCompare")}
            <input value={items} onChange={(event) => setItems(event.currentTarget.value)} maxLength={110} style={fieldStyle} />
          </label>
        </Inline>
        <Inline gap={8} wrap>
          <ActionButton action={action} values={{ champion: champion.trim(), form: form.trim(), options }} tone="primary" onResult={onResult} onError={onError}>
            {t("tactics.equipmentAnalyze")}
          </ActionButton>
        </Inline>
        {result?.status === "updated" && <Text>{t("tactics.equipmentUpdated")}</Text>}
        {result?.status === "catalogue_refreshing" && <Text>{t("tactics.equipmentRefreshing")}</Text>}
        {result?.status === "catalogue_unavailable" && <Text>{t("tactics.equipmentUnavailable")}</Text>}
        {result?.stale && <Alert tone="warning" message={t("tactics.equipmentCache")} />}
        {result?.version && <Text>{t("tactics.equipmentVersion", { version: result.version })}</Text>}
        {result?.advice && <Text>{result.advice}</Text>}
        <Explain details={explain} topic="equipment" />
        {result?.reason && !choices.length && <Text>{result.reason}</Text>}
        {result?.question && <Text>{result.question}</Text>}
        {!!result?.unmatched_items?.length && (
          <Text>{t("tactics.equipmentUnmatched", { items: result.unmatched_items.join(" · ") })}</Text>
        )}
        {comparisons.length > 0 && plan.length > 0 && (
          <Stack gap={4}>
            <Text>{t("tactics.equipmentPlan")}</Text>
            <ol>
              {plan.map((choice, index) => (
                <li key={index}>
                  <Text>{assignmentLabel(choice, t)} · {t(`tactics.equipmentAvailability.${choice.availability}`, {
                    parts: choice.components_used?.join(" · ") ?? "",
                  })}</Text>
                </li>
              ))}
            </ol>
          </Stack>
        )}
        {comparisons.length > 0 && <Text>{t("tactics.equipmentIndependent")}</Text>}
        {choices.map((choice, index) => (
          <Card key={`${choice.item}-${choice.champion}-${choice.form}-${index}`}>
            <Stack gap={6}>
              <Heading>{assignmentLabel(choice, t)}</Heading>
              <Text>{t(`tactics.equipmentAvailability.${choice.availability}`, {
                parts: choice.components_used?.join(" · ") ?? "",
              })}</Text>
              {choice.equipped_component && <Text>{t("tactics.equipmentWornPart", { part: choice.equipped_component })}</Text>}
              {!choice.wearable && <Text>{t("tactics.equipmentBlocked")}</Text>}
              {choice.wearable && choice.free_slots == null && choice.additional_slots > 0 && (
                <Text>{t("tactics.equipmentSlots", { count: choice.additional_slots })}</Text>
              )}
              {choice.location === "bench" && <Text>{t("tactics.equipmentBench")}</Text>}
              {choice.preview_required && <Text>{t("tactics.equipmentPreview")}</Text>}
              {choice.reasons.length > 0 && <Text>{choice.reasons.join(" · ")}</Text>}
              {!!choice.stats && <Text>{choice.stats}</Text>}
              {!!choice.effect && <Text>{choice.effect}</Text>}
            </Stack>
          </Card>
        ))}
        {!choices.length && result?.builds?.map((build) => (
          <Stack key={`${build.champion}-${build.form}`} gap={4}>
            {build.builds.map((option, index) => option.items.length > 0 && (
              <Text key={index}>{t("tactics.carryItems", {
                hero: [build.champion, build.form].filter(Boolean).join(" · "),
                items: option.items.join(" · "),
              })}</Text>
            ))}
          </Stack>
        ))}
      </Stack>
    </Card>
  )
}

const fieldStyle = {
  display: "block", width: "100%", padding: "6px 8px", borderRadius: "6px",
  border: "1px solid currentColor", background: "transparent", color: "inherit",
}

function SearchEntryCard({ entry, t }: { entry: SearchEntry; t: Translate; key?: string }) {
  return (
    <Card>
      <Stack gap={6}>
        <Inline gap={8} wrap align="center">
          <Heading>{entry.name}</Heading>
          <StatusBadge tone="default">{entry.type}</StatusBadge>
          {entry.cost != null && <StatusBadge tone="default">{t("tactics.entryCost", { value: entry.cost })}</StatusBadge>}
          {entry.rarity && <StatusBadge tone="default">{t("tactics.entryRarity", { value: entry.rarity })}</StatusBadge>}
        </Inline>
        {!!entry.traits?.length && <Text>{t("tactics.entryTraits", { value: entry.traits.join(" · ") })}</Text>}
        {entry.ability && <Text>{t("tactics.entryAbility", { value: entry.ability })}</Text>}
        {!!entry.recipe?.length && <Text>{t("tactics.entryRecipe", { value: entry.recipe.join(" + ") })}</Text>}
        {entry.stats && <Text>{entry.stats}</Text>}
        {entry.thresholds && <Text>{t("tactics.entryThresholds", { value: entry.thresholds })}</Text>}
        {entry.tier_effects?.length
          ? entry.tier_effects.map(({ tier, effect }) => (
            <Text key={tier}>{t("tactics.entryTier", { tier, effect })}</Text>
          ))
          : entry.effect && <Text>{entry.effect}</Text>}
        {entry.reference_url && <Text>{entry.reference_url}</Text>}
      </Stack>
    </Card>
  )
}

function SearchCard({ action, result, role, t, onResult, onError }: {
  action: EquipmentAction
  result?: SearchResult | null
  role: string
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}) {
  const [query, setQuery] = useState("")
  const [category, setCategory] = useState<SearchCategory>("auto")
  const trimmed = query.trim()
  return (
    <Card>
      <Stack gap={10}>
        <Heading>{t("tactics.search")}</Heading>
        <Text>{t("tactics.searchHint", { role })}</Text>
        <Inline gap={12} wrap align="end">
          <label>
            {t("tactics.searchQuery")}
            <input value={query} onChange={(event) => setQuery(event.currentTarget.value)} maxLength={60} style={fieldStyle} />
          </label>
          <label>
            {t("tactics.searchCategory")}
            <select value={category} onChange={(event) => setCategory(event.currentTarget.value as SearchCategory)} style={fieldStyle}>
              {searchCategories.map((option) => (
                <option key={option} value={option}>{t(`tactics.searchCategoryOption.${option}`)}</option>
              ))}
            </select>
          </label>
          <ActionButton action={action} values={{ query: trimmed, category }} tone="primary" onResult={onResult} onError={onError}>
            {t("tactics.searchRun")}
          </ActionButton>
        </Inline>
        {result && (
          <>
            {result.season && (
              <Text>{t("tactics.searchSource", {
                season: result.season, version: result.version ?? "", checked: result.version_checked_at ?? "",
              })}</Text>
            )}
            {result.stale && <Alert tone="warning" message={t("tactics.searchCache")} />}
            {!!result.unavailable_categories?.length && (
              <Text>{t("tactics.searchMissing", { categories: result.unavailable_categories.join(" · ") })}</Text>
            )}
            {result.entries.length
              ? result.entries.map((entry, index) => <SearchEntryCard key={`${entry.type}-${entry.name}-${index}`} entry={entry} t={t} />)
              : result.status && result.status !== "ok" && (
                <Text>{t(`tactics.searchStatus.${result.status}`, { query: result.query, defaultValue: result.message ?? "" })}</Text>
              )}
          </>
        )}
      </Stack>
    </Card>
  )
}

function CatalogueCard({ action, status, refresh, t, onResult, onError }: {
  action?: EquipmentAction
  status?: CatalogueStatus
  refresh?: TacticsState["catalogue_refresh"]
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}) {
  return (
    <Card>
      <Stack gap={8}>
        <Inline gap={10} wrap align="center" justify="space-between">
          <Heading>{t("tactics.catalogue")}</Heading>
          {action && (
            <ActionButton action={action} values={{}} onResult={onResult} onError={onError}>
              {t("tactics.refreshCatalogue")}
            </ActionButton>
          )}
        </Inline>
        {status
          ? <Text>{t("tactics.catalogueStatus", { season: status.season, version: status.version, checked: status.checked_at })}</Text>
          : <Text>{t("tactics.catalogueChecking")}</Text>}
        {status?.stale && <Alert tone="warning" message={t("tactics.catalogueStale")} />}
        {!!status?.issues?.length && (
          <Text>{t("tactics.catalogueIssues", { resources: status.issues.map(({ resource }) => t(`catalogue.${resource}`, { defaultValue: resource })).join(" · ") })}</Text>
        )}
        {refresh && <Text>{t(`tactics.catalogueRefresh.${refresh.status}`)}</Text>}
      </Stack>
    </Card>
  )
}

const theme = {
  accent: "#28746c",
  accentSoft: "rgba(54,165,145,0.14)",
  gold: "#ad741c",
  line: "rgba(127,127,127,0.22)",
  muted: "rgba(127,127,127,0.12)",
  good: "#22c55e",
  warn: "#f59e0b",
  bad: "#ef4444",
}
const sectionIcons: Record<Section, string> = {
  match: "🎯", lineup: "🧩", equipment: "🗡️", matchup: "⚔️", videos: "📺", library: "📚",
}
const needIcons: Record<string, string> = { unit: "♟️", item: "🛡️", trait: "🔗", level: "⬆️", gold: "🪙" }

function scoreColor(value: number) {
  return value >= 75 ? theme.good : value >= 50 ? theme.warn : theme.bad
}

function Pane({ icon, title, extra, children }: { icon: string; title: string; extra?: any; children?: any }) {
  return (
    <div className="jcc-pane" style={{
      border: `1px solid ${theme.line}`, borderRadius: "14px", padding: "14px",
      background: "rgba(127,127,127,0.04)", boxShadow: "0 1px 2px rgba(0,0,0,0.06)",
    }}>
      <div style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", flexWrap: "wrap", marginBottom: "10px" }}>
        <div style={{ display: "flex", alignItems: "center", gap: "8px", fontWeight: 700, fontSize: "15px" }}>
          <span className="jcc-pane-symbol" aria-hidden="true" style={{
            width: "28px", height: "28px", borderRadius: "8px", display: "inline-flex", alignItems: "center", justifyContent: "center",
            background: theme.accentSoft, fontSize: "15px",
          }}>{icon}</span>
          {title}
        </div>
        {extra}
      </div>
      <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>{children}</div>
    </div>
  )
}

function TileGrid({ children }: { children?: any }) {
  return <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fill, minmax(230px, 1fr))", gap: "10px" }}>{children}</div>
}

function Tile({ children, highlight }: { children?: any; highlight?: boolean; key?: any }) {
  return (
    <div style={{
      borderRadius: "12px", padding: "10px", display: "flex", flexDirection: "column", gap: "6px",
      border: highlight ? "1px solid rgba(236,72,153,0.55)" : `1px solid ${theme.line}`,
      background: highlight ? theme.accentSoft : "transparent",
    }}>{children}</div>
  )
}

function Chip({ children, tone }: { children?: any; tone?: "accent" | "gold" | "good" | "bad" | "plain"; key?: any }) {
  const backgrounds = {
    accent: theme.accent, gold: theme.gold, good: theme.good, bad: theme.bad, plain: theme.muted,
  }
  const solid = tone && tone !== "plain"
  return (
    <span style={{
      display: "inline-flex", alignItems: "center", gap: "4px", padding: "2px 9px", borderRadius: "999px", fontSize: "12px",
      fontWeight: 600, background: backgrounds[tone ?? "plain"], color: solid ? "#fff" : "inherit", whiteSpace: "nowrap",
    }}>{children}</span>
  )
}

function ScoreBar({ label, value }: { label: string; value?: number }) {
  if (value == null) return null
  return (
    <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
      <span style={{ minWidth: "56px", fontSize: "12px", opacity: 0.8 }}>{label}</span>
      <div style={{ flex: 1, height: "7px", borderRadius: "999px", background: theme.muted, overflow: "hidden" }}>
        <div style={{ width: `${value}%`, height: "100%", borderRadius: "999px", background: scoreColor(value), transition: "width .3s" }} />
      </div>
      <span style={{ minWidth: "26px", fontSize: "12px", fontWeight: 700, textAlign: "right", color: scoreColor(value) }}>{value}</span>
    </div>
  )
}

function TabBar({ options, current, t, onSelect }: {
  options: readonly Section[]
  current: Section
  t: Translate
  onSelect: (section: Section) => void
}) {
  return (
    <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", padding: "4px", borderRadius: "14px", background: theme.muted }}>
      {options.map((option) => {
        const active = option === current
        return (
          <button
            key={option}
            type="button"
            onClick={() => onSelect(option)}
            style={{
              border: "none", cursor: "pointer", borderRadius: "10px", padding: "7px 13px", fontSize: "13px", fontWeight: 600,
              background: active ? theme.accent : "transparent", color: active ? "#fff" : "inherit",
              boxShadow: active ? "0 2px 8px rgba(236,72,153,0.35)" : "none",
            }}
          >
            {sectionIcons[option]} {t(`tactics.section.${option}`)}
          </button>
        )
      })}
    </div>
  )
}

function LocalReading({ reading, t }: { reading: NonNullable<TacticsState["local_board"]>; t: Translate }) {
  const numbers = (["round", "gold", "health"] as const)
    .filter(key => reading[key] != null)
    .map(key => `${t(`tactics.metricLabel.${key}`)} ${reading[key]}`)
  return (
    <div className="jcc-local-reading" style={{ marginTop: "12px", borderTop: "1px solid #ffffff30", paddingTop: "10px", fontSize: "13px", lineHeight: 1.65, overflowWrap: "anywhere" }}>
      {reading.status === "read" ? (
        <>
          <span style={{ color: "#88dfcd" }}>{t("tactics.localReading", { age: reading.age ?? 0 })}</span>
          {numbers.length > 0 && <div>{numbers.join(" · ")}</div>}
          {reading.shop?.length && <div>{t("tactics.localShop", { names: reading.shop.join(" · ") })}</div>}
          {reading.item_bar?.length && <div>{t("tactics.itemBar", { names: reading.item_bar.join(" · ") })}</div>}
          {reading.equipment?.length && <div>{t("tactics.localEquipment", { names: reading.equipment.join(" · ") })}</div>}
        </>
      ) : reading.status === "lobby" ? (
        <span>{t("panel.lobby")}</span>
      ) : (
        <span>{t(reading.status === "unavailable" ? "tactics.localUnavailable" : "tactics.localWaiting")}</span>
      )}
    </div>
  )
}

function HeroHeader({ state, role, t, extra }: { state?: TacticsState | null; role: string; t: Translate; extra?: any }) {
  const facts = state?.facts ?? {}
  const winStreak = Number(facts.win_streak ?? 0)
  const lossStreak = Number(facts.loss_streak ?? 0)
  const streak = winStreak > 0
    ? { kind: "win", count: winStreak }
    : lossStreak > 0 ? { kind: "loss", count: lossStreak } : null
  const target = state?.target_lineup
  const checking = state?.match_needs_confirmation === true
  const ended = !checking && state?.match_outcome
  const showMetrics = !checking && metrics.some(key => facts[key] != null)
  let heading = target ? t("tactics.heroTarget", { name: target.lineup.name }) : t("tactics.heroNoTarget")
  if (ended) heading = t(ended === "match_win" ? "tactics.outcome.match_win" : "tactics.matchEnded")
  else if (checking) heading = t("tactics.confirmMatch")
  else if (!showMetrics && !target && !state?.local_board) heading = t("tactics.preMatch")
  return (
    <div className="jcc-match-hero" data-stage={ended ? "ended" : showMetrics ? "live" : "ready"} style={{ borderRadius: "8px", padding: "16px", background: "#253039", color: "#fff" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap" }}>
        <div>
          <div style={{ fontSize: "12px", opacity: 0.85 }}>{t("tactics.heroCompanion", { role })}</div>
          <div className="jcc-match-title" style={{ fontSize: "18px", fontWeight: 700 }}>{heading}</div>
          {!checking && !ended && !showMetrics && !target && !state?.local_board && <p className="jcc-opening-line">{t("tactics.noFacts")}</p>}
        </div>
        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", alignItems: "center" }}>
          {streak && !checking && !ended && (
            <span style={{ padding: "3px 10px", borderRadius: "999px", fontSize: "12px", fontWeight: 700, background: "rgba(255,255,255,0.22)" }}>
              {t(`tactics.streak.${streak.kind}`, { count: streak.count })}
            </span>
          )}
          {extra}
        </div>
      </div>
      {!checking && !ended && state?.local_board && <LocalReading reading={state.local_board} t={t} />}
      {showMetrics && (
        <div className="jcc-metrics" style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(112px, 100%), 1fr))", gap: "8px", marginTop: "12px" }}>
          {metrics.map(key => {
            const origin = state?.match_fact_provenance?.[key]
            return (
              <div key={key} className="jcc-metric" data-metric={key} style={{ padding: "8px 10px" }}>
                <div style={{ fontSize: "12px", opacity: 0.85 }}>{t(`tactics.metricLabel.${key}`)}</div>
                <strong style={{ fontSize: "23px" }}>{facts[key] == null ? "—" : String(facts[key])}</strong>
                {origin && facts[key] != null && (
                  <small style={{ display: "block" }}>{t("tactics.metricAge", {
                    source: t(`panel.source.${origin.source}`, { defaultValue: origin.source }), age: origin.age_seconds,
                  })}</small>
                )}
              </div>
            )
          })}
        </div>
      )}
    </div>
  )
}

function NeedsPane({ result, action, checkingMatch, t, onResult, onError }: {
  result?: AdvisorResult
  action?: EquipmentAction
  checkingMatch: boolean
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}) {
  return (
    <Pane
      icon="📋"
      title={t("tactics.needs")}
      extra={action && !checkingMatch && (
        <ActionButton action={action} values={{ topic: "needs" }} tone="primary" onResult={onResult} onError={onError}>
          {t("tactics.analyzeNeeds")}
        </ActionButton>
      )}
    >
      {!result && !checkingMatch && <Text>{t("tactics.analysisNotRun")}</Text>}
      {!result && checkingMatch && <Alert tone="info" message={t("tactics.confirmMatch")} />}
      {result?.message && <Text>{result.message}</Text>}
      {result?.question && <Text>{result.question}</Text>}
      {result?.next && <div style={{ borderLeft: "3px solid #7252d8", padding: "8px 10px", background: "rgba(114,82,216,0.06)" }}>{result.next}</div>}
      {result?.needs?.map((need, index) => (
        <div key={`${need.need}-${index}`} style={{ display: "flex", gap: "7px", alignItems: "flex-start" }}>
          <span>{needIcons[need.need] ?? "•"}</span>
          <div style={{ display: "flex", flexDirection: "column", gap: "3px" }}>
            <span style={{ fontWeight: 600 }}>{need.need}</span>
            <span style={{ fontSize: "12px", opacity: 0.8 }}>{need.detail}</span>
            {!!need.candidates?.length && (
              <Inline gap={5} wrap>
                <Text>{t("tactics.traitCandidates")}</Text>
                {need.candidates.map((candidate) => <Chip key={candidate}>{candidate}</Chip>)}
              </Inline>
            )}
          </div>
        </div>
      ))}
      {!!result?.wanted_components?.length && (
        <Inline gap={6} wrap>
          <Text>{t("tactics.wantedComponents")}</Text>
          {result.wanted_components.map((item) => <Chip key={item}>{item}</Chip>)}
        </Inline>
      )}
      {result?.stale && <Alert tone="warning" message={t("tactics.searchCache")} />}
    </Pane>
  )
}

function CarouselPane({ result, action, checkingMatch, t, onResult, onError }: {
  result?: AdvisorResult
  action?: EquipmentAction
  checkingMatch: boolean
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}) {
  return (
    <Pane
      icon="🎠"
      title={t("tactics.carousel")}
      extra={action && !checkingMatch && (
        <ActionButton action={action} values={{ topic: "carousel" }} tone="primary" onResult={onResult} onError={onError}>
          {t("tactics.analyzeCarousel")}
        </ActionButton>
      )}
    >
      {!result && !checkingMatch && <Text>{t("tactics.analysisNotRun")}</Text>}
      {!result && checkingMatch && <Alert tone="info" message={t("tactics.confirmMatch")} />}
      {result?.message && <Text>{result.message}</Text>}
      {result?.question && <Text>{result.question}</Text>}
      {result?.next && <div style={{ borderLeft: "3px solid #7252d8", padding: "8px 10px", background: "rgba(114,82,216,0.06)" }}>{result.next}</div>}
      {result?.slots?.map((pick, index) => (
        <Tile key={`${pick.champion}-${pick.item}-${index}`} highlight={index === 0}>
          <div style={{ display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" }}>
            {index === 0 && <Chip tone="accent">{t("tactics.carouselBest")}</Chip>}
            <span style={{ fontWeight: 700 }}>{pick.champion}</span>
            {pick.item && <Chip>{pick.item}</Chip>}
          </div>
          <ScoreBar label={t("tactics.scoreValue")} value={pick.score} />
          {!!pick.reasons?.length && <span style={{ fontSize: "12px", opacity: 0.8 }}>{pick.reasons.join(" · ")}</span>}
        </Tile>
      ))}
      {!!result?.wanted_components?.length && (
        <Inline gap={6} wrap>
          <Text>{t("tactics.wantedComponents")}</Text>
          {result.wanted_components.map((item) => <Chip key={item}>{item}</Chip>)}
        </Inline>
      )}
      {result?.stale && <Alert tone="warning" message={t("tactics.searchCache")} />}
    </Pane>
  )
}

const boardRows = [0, 1, 2, 3]
const boardColumns = [0, 1, 2, 3, 4, 5, 6]

function BoardGrid({ units, t }: { units: BoardUnit[]; t: Translate }) {
  const [flipped, setFlipped] = useState(false)
  const rows = flipped ? [...boardRows].reverse() : boardRows
  const cell = (row: number, col: number) => units.find((unit) => unit.row === row && unit.col === col)
  const hex = "polygon(50% 0%, 100% 25%, 100% 75%, 50% 100%, 0% 75%, 0% 25%)"
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "8px" }}>
      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
        <span style={{ fontSize: "12px", opacity: 0.75 }}>{t("tactics.boardHint")}</span>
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
      <div style={{ display: "flex", flexDirection: "column", alignItems: "flex-start", gap: "7px" }}>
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
      </div>
    </div>
  )
}

type LineupActions = {
  explain: ExplainProps
  pick?: EquipmentAction
  ask?: EquipmentAction
  videos?: EquipmentAction
}

function SeasonPicks({ entries, pick, t, onResult, onError, explain }: {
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

function MatchRecap({ rows, t, role }: { rows: NonNullable<TacticsState["recap"]>; t: Translate; role: string }) {
  return (
    <section className="jcc-recap">
      <h2 style={{ fontSize: "16px", margin: "0 0 12px" }}>{t("tactics.recapTitle")}</h2>
      {rows.map(row => (
        <details key={row.round} className="jcc-recap-row">
          <summary>
            <strong>{row.round}</strong>
            {row.action || row.picked.join(" · ") || row.outcome || row.advice[row.advice.length - 1] || t("tactics.recapTitle")}
          </summary>
          {row.action && <p>{t("tactics.recapAction", { action: row.action })}</p>}
          {row.spent != null && <p>{t("tactics.recapSpent", { gold: row.spent })}</p>}
          {!!row.picked.length && <p>{t("tactics.recapAugments", { names: row.picked.join(" · ") })}</p>}
          {row.advice.map((text, index) => <p key={index}>{t("tactics.recapAdvice", { role, text })}</p>)}
          {row.outcome && <p>{t("tactics.recapResult", { result: row.outcome })}</p>}
        </details>
      ))}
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

function TargetLineupCard({ target, question, actions, role, t, onResult, onError }: {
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

function LineupSection({ state, find, actions, role, t, onResult, onError, onVideos }: {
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
          {lineups.stale && <Alert tone="warning" message={t("tactics.cache")} />}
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

function MatchupSection({ result, scout, action, checkingMatch, t, onResult, onError, explain }: {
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

const advisorTopics = ["craft", "loadout", "strength", "augments", "emblems", "stars"] as const
type AdvisorTopic = typeof advisorTopics[number]

type AdvisorEntry<K extends keyof AdvisorResult> = NonNullable<AdvisorResult[K]> extends (infer Entry)[] ? Entry : never
type AdvisorRow = Partial<AdvisorEntry<"entries"> & AdvisorEntry<"champions"> & AdvisorEntry<"plan">
  & AdvisorEntry<"craftable"> & AdvisorEntry<"candidates"> & AdvisorEntry<"options"> & AdvisorEntry<"levels">>
  & { stats?: string; detail?: string; notes?: string[] }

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

function AdvisorSection({ action, results, checkingMatch, t, onResult, onError, explain }: {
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

function VideoSection({ result, action, suggestion, t, onResult, onError }: {
  result?: VideoResult | null
  action: EquipmentAction
  suggestion: string
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}) {
  const [query, setQuery] = useState("")
  const value = query.trim() || suggestion
  return (
    <Stack gap={12}>
      <Pane icon="📺" title={t("tactics.videos")}>
        <Stack gap={8}>
          <Text>{t("tactics.videosHint")}</Text>
          <Inline gap={8} wrap align="end">
            <label style={{ flex: 1, minWidth: "180px" }}>
              {t("tactics.videosQuery")}
              <input
                value={query}
                onChange={(event) => setQuery(event.currentTarget.value)}
                maxLength={40}
                placeholder={suggestion}
                style={fieldStyle}
              />
            </label>
            <ActionButton action={action} values={{ query: value }} tone="primary" onResult={onResult} onError={onError}>
              {t("tactics.videosRun")}
            </ActionButton>
          </Inline>
          {result?.keyword && <Text>{t("tactics.videosKeyword", { keyword: result.keyword })}</Text>}
          {result?.status === "unavailable" && <Alert tone="warning" message={t("tactics.videosUnavailable")} />}
          {result?.status === "not_found" && <Text>{t("tactics.videosNotFound")}</Text>}
          {result?.search_url && (
            <Inline gap={8}>
              <FileDownload href={result.search_url} label={t("tactics.videosOpenSearch")} tone="default" />
            </Inline>
          )}
        </Stack>
      </Pane>
      {result?.videos?.map((video) => (
        <Tile key={video.url}>
          <Stack gap={4}>
            <span style={{ fontWeight: 700, fontSize: "14px" }}>▶ {video.title}</span>
            <Text>{[
              video.author && t("tactics.videoAuthor", { name: video.author }),
              video.duration,
              video.plays != null && t("tactics.videoPlays", { count: video.plays }),
              video.published,
            ].filter(Boolean).join(" · ")}</Text>
            {video.description && <Text>{video.description}</Text>}
            <Inline gap={8}>
              <FileDownload href={video.url} label={t("tactics.videoOpen")} tone="default" />
            </Inline>
          </Stack>
        </Tile>
      ))}
    </Stack>
  )
}

export default function Tactics(props: PluginSurfaceProps<TacticsState> & {
  workspace?: { section: Section; onSectionChange: (section: Section) => void }
}) {
  const { actions, state, t } = props
  const [error, setError] = useState("")
  const [displayMode, setDisplayMode] = useState<DisplayMode>("normal")
  const [localSection, setLocalSection] = useState<Section>("match")
  const section = props.workspace?.section ?? localSection
  const setSection = props.workspace?.onSectionChange ?? setLocalSection
  const findLineups = actions.find(({ id }) => id === "tactics_lineups")
  const loadEquipment = actions.find(({ id }) => id === "tactics_equipment")
  const reportOutcome = actions.find(({ id }) => id === "tactics_reaction")
  const askReaction = actions.find(({ id }) => id === "tactics_ask_reaction")
  const searchCatalogue = actions.find(({ id }) => id === "tactics_search")
  const refreshCatalogue = actions.find(({ id }) => id === "tactics_refresh_catalogue")
  const pickLineup = actions.find(({ id }) => id === "tactics_pick_lineup")
  const askLineup = actions.find(({ id }) => id === "tactics_ask_lineup")
  const findVideos = actions.find(({ id }) => id === "tactics_videos")
  const analyze = actions.find(({ id }) => id === "tactics_analyze")
  const explainAction = actions.find(({ id }) => id === "tactics_explain")
  const autoExplain = actions.find(({ id }) => id === "tactics_auto_explain")
  const [savingExplain, setSavingExplain] = useState(false)
  const enabled = Boolean(findLineups)
  const role = state?.role ?? "YUI"
  const showError = (problem: Error) => setError(problem.message || t("panel.actionFailed"))
  const clearError = () => setError("")
  const explain = { action: explainAction, state: state ?? undefined, t, onResult: clearError, onError: showError }
  const lineupActions: LineupActions = { pick: pickLineup, ask: askLineup, videos: findVideos, explain }
  const visibleMetrics = metrics.filter((key) => state?.facts?.[key] != null)
  const reaction = state?.reaction
  const reactionDelivery = state?.reaction_delivery
  const checkingMatch = state?.match_needs_confirmation === true
  const target = state?.target_lineup
  const ended = Boolean(state?.match_outcome) && !checkingMatch
  const delivery = reactionDelivery?.status ?? (reactionDelivery ? reactionDelivery.submitted ? "submitted" : "failed" : "recorded")
  const deliveryLabels = {
    submitted: "tactics.responseSubmitted", failed: "tactics.responseNotSubmitted",
    pending: "tactics.responsePending", recorded: "tactics.responseRecorded", muted: "tactics.responseMuted",
    previewed: "panel.narrationOutcome.previewed", retry_wait: "panel.narrationOutcome.retry_wait",
  }
  const hasBoard = Boolean(visibleMetrics.length || state?.has_lineup_facts || target)
  const available: Record<Section, boolean> = {
    match: enabled,
    lineup: Boolean(findLineups),
    equipment: Boolean(loadEquipment),
    matchup: Boolean(analyze),
    videos: Boolean(findVideos),
    library: enabled,
  }
  const visibleSections = sections.filter((option) => available[option])
  const current = available[section] ? section : visibleSections[0]

  async function toggleExplain(enabled: boolean) {
    if (!autoExplain || savingExplain) return
    setSavingExplain(true)
    try {
      await props.api.call(autoExplain.id, { enabled })
      await props.api.refresh()
      clearError()
    } catch (problem) {
      showError(problem instanceof Error ? problem : new Error(String(problem)))
    } finally {
      setSavingExplain(false)
    }
  }

  useEffect(() => {
    let mounted = true
    let unsubscribe = () => {}
    props.api.display.getState()
      .then((display) => {
        if (mounted) setDisplayMode(display.mode)
      })
      .catch(() => {})
    unsubscribe = props.api.display.onStateChange((display) => {
      if (mounted) setDisplayMode(display.mode)
    })
    return () => {
      mounted = false
      unsubscribe()
    }
  }, [props.api])

  useEffect(() => {
    if (!enabled || props.workspace) return
    let refreshing = false
    const timer = setInterval(async () => {
      if (refreshing) return
      refreshing = true
      try {
        await props.api.refresh()
      } catch {
        // Leave the last visible result available during a transient failure.
      } finally {
        refreshing = false
      }
    }, 5000)
    return () => clearInterval(timer)
  }, [enabled, props.api, Boolean(props.workspace)])

  async function toggleFocusMode() {
    setError("")
    try {
      const result = displayMode === "normal"
        ? await props.api.display.requestMode("focus")
        : await props.api.display.exit()
      setDisplayMode(result.state.mode)
      if (result.status !== "applied") {
        setError(t(`panel.focusResult.${result.status}`, { defaultValue: t("panel.focusFailed") }))
      }
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : String(problem))
    }
  }

  return (
    <Page title={props.workspace ? undefined : t("tactics.title")} subtitle={props.workspace ? undefined : t("tactics.subtitle")}>
      <Stack gap={14}>
        {!enabled && <Alert tone="warning" message={t("panel.startPlugin")} />}
        {enabled && (!props.workspace || (current === "match" && !checkingMatch)) && (
          <HeroHeader
            state={state}
            role={role}
            t={t}
            extra={!props.workspace && (
              <>
                <Button tone={displayMode !== "normal" ? "success" : "default"} onClick={toggleFocusMode}>
                  {t(displayMode === "normal" ? "panel.openFocus" : "panel.exitFocus")}
                </Button>
                <RefreshButton label={t("panel.refresh")} onRefresh={clearError} onError={showError} />
              </>
            )}
          />
        )}
        {enabled && !props.workspace && <TabBar options={visibleSections} current={current} t={t} onSelect={setSection} />}
        {error && <Alert tone="danger" message={error} />}
        {autoExplain && current !== "library" && current !== "videos" && (
          <div className="jcc-explain-controls" style={{ display: "flex", gap: "10px", alignItems: "center", flexWrap: "wrap" }}>
            <Switch checked={state?.auto_explain === true} disabled={savingExplain}
              label={t("tactics.autoExplain")} onChange={toggleExplain} />
            {current === "match" && state?.analysis?.scout && (
              <Button tone="primary" onClick={() => setSection("matchup")}>{t("tactics.scouted")}</Button>
            )}
          </div>
        )}
        {current === "match" && (
          <>
            {!checkingMatch && !ended && (
              <div className="jcc-shortcuts" style={{ display: "flex", gap: "10px", flexWrap: "wrap" }}>
                {findLineups && (
                  <ActionButton action={findLineups} values={{ mode: state?.has_lineup_facts ? "fit" : "browse" }}
                    tone="primary" onResult={() => { clearError(); setSection("lineup") }} onError={showError}>
                    {t(state?.has_lineup_facts ? "tactics.fit" : "tactics.browse")}
                  </ActionButton>
                )}
                {loadEquipment && <Button tone="default" onClick={() => setSection("equipment")}>{t("tactics.quickGear")}</Button>}
                {searchCatalogue && <Button tone="default" onClick={() => setSection("library")}>{t("tactics.quickSearch")}</Button>}
              </div>
            )}
            {!hasBoard && !checkingMatch && !ended && pickLineup && state?.preview_lineups?.length ? (
              <SeasonPicks entries={state.preview_lineups} pick={pickLineup} t={t} onResult={clearError} onError={showError} explain={explain} />
            ) : null}
            {ended && state?.recap?.length ? <MatchRecap rows={state.recap} role={role} t={t} /> : null}
            {!ended && state?.recent_events?.length ? (
              <Pane icon="⚡" title={t("panel.recentEvents")}>
                {state.recent_events.map((event, index) => (
                  <Inline key={`${event.type}-${index}`} gap={8} align="center" wrap>
                    <StatusBadge tone={event.priority === "critical" ? "warning" : "info"}>
                      {t(`panel.eventPriority.${event.priority}`)}
                    </StatusBadge>
                    <Text>{event.summary}</Text>
                  </Inline>
                ))}
              </Pane>
            ) : null}
            {state?.event_narration && (state.event_narration.pending_count > 0 || Boolean(state.event_narration.last_outcome)) && !ended && (
              <Pane icon="🔊" title={t("panel.eventNarration")}>
                <Text>
                  {t("panel.eventNarrationSummary", {
                    pending: state.event_narration.pending_count,
                    deferred: state.event_narration.deferred_count,
                    duplicates: state.event_narration.dropped_duplicates,
                  })}
                </Text>
                {state.event_narration.last_outcome && (
                  <Stack gap={4}>
                    <Text>{t(`panel.narrationOutcome.${state.event_narration.last_outcome.status}`)}</Text>
                    <Text>{state.event_narration.last_outcome.summaries.join(" · ")}</Text>
                  </Stack>
                )}
              </Pane>
            )}
            {!ended && state?.advice?.length ? (
              <Pane icon="💡" title={t("tactics.advice", { round: state.advice_round })}>
                {state.advice.map((advice, index) => (
                  <div key={index} style={{ borderLeft: "3px solid #55b6a4", paddingLeft: "10px", display: "flex", flexDirection: "column", gap: "2px" }}>
                    <span style={{ fontWeight: 600 }}>{advice.next}</span>
                    {advice.reason && <span style={{ fontSize: "12px", opacity: 0.8 }}>{advice.reason}</span>}
                    {advice.recheck && <span style={{ fontSize: "12px", opacity: 0.8 }}>{advice.recheck}</span>}
                  </div>
                ))}
              </Pane>
            ) : null}
            {!checkingMatch && !ended && hasBoard && (
              <div className="jcc-analysis-pair" style={{ display: "grid", gap: "14px" }}>
                <NeedsPane
                  result={state?.analysis?.needs}
                  action={analyze}
                  checkingMatch={checkingMatch}
                  t={t}
                  onResult={clearError}
                  onError={showError}
                />
                <CarouselPane
                  result={state?.analysis?.carousel}
                  action={analyze}
                  checkingMatch={checkingMatch}
                  t={t}
                  onResult={clearError}
                  onError={showError}
                />
              </div>
            )}
            {target && !ended ? (
              <TargetLineupCard target={target} question={state?.lineup_question} actions={lineupActions} role={role} t={t} onResult={clearError} onError={showError} />
            ) : findLineups && !ended && !checkingMatch && hasBoard && (
              <Pane icon="🧩" title={t("tactics.noTarget")} extra={<Button tone="success" onClick={() => { setSection("lineup") }}>{t("tactics.goConsult")}</Button>} />
            )}
            {reportOutcome && !checkingMatch && (
              <Pane icon="🎉" title={t("tactics.cheers")}>
                <Stack gap={10}>
                  <div className="jcc-result-actions" style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}>
                    {outcomes.filter(outcome => !ended || outcome.startsWith("match_")).map((outcome) => (
                      <ActionButton
                        key={outcome}
                        action={reportOutcome}
                        values={{ outcome }}
                        tone={reaction?.outcome === outcome ? "primary" : "default"}
                        onResult={clearError}
                        onError={showError}
                      >
                        {t(`tactics.outcome.${outcome}`)}
                      </ActionButton>
                    ))}
                  </div>
                  {reaction && (
                    <>
                      {reaction.round && <Text>{t("tactics.reactionRound", { round: reaction.round })}</Text>}
                      <div role="status" className="jcc-delivery" data-status={delivery}>
                        {t(deliveryLabels[delivery], { role })}
                      </div>
                      {askReaction && delivery !== "pending" && delivery !== "retry_wait" && (
                        <Inline gap={8} align="center" wrap>
                          <ActionButton
                            action={askReaction}
                            values={{}}
                            onResult={clearError}
                            onError={showError}
                          >
                            {t("tactics.askAgain", { role })}
                          </ActionButton>
                        </Inline>
                      )}
                    </>
                  )}
                </Stack>
              </Pane>
            )}
          </>
        )}
        {current === "lineup" && findLineups && (
          <LineupSection
            state={state}
            find={findLineups}
            actions={lineupActions}
            role={role}
            t={t}
            onResult={clearError}
            onError={showError}
            onVideos={() => setSection("videos")}
          />
        )}
        {current === "equipment" && loadEquipment && (
          <Stack gap={12}>
            {checkingMatch
              ? <Text>{t("tactics.confirmMatch")}</Text>
              : <EquipmentCard action={loadEquipment} result={state?.equipment} t={t} onResult={clearError} onError={showError} explain={explain} />
            }
            <AdvisorSection
              explain={explain}
              action={analyze}
              results={state?.analysis}
              checkingMatch={checkingMatch}
              t={t}
              onResult={clearError}
              onError={showError}
            />
          </Stack>
        )}
        {current === "matchup" && (
          <MatchupSection result={state?.analysis?.matchup} scout={state?.analysis?.scout} explain={explain}
            action={analyze} checkingMatch={checkingMatch} t={t} onResult={clearError} onError={showError} />
        )}
        {current === "videos" && findVideos && (
          <VideoSection
            result={state?.videos}
            action={findVideos}
            suggestion={target?.lineup.name ?? t("tactics.videosDefault")}
            t={t}
            onResult={clearError}
            onError={showError}
          />
        )}
        {current === "library" && (
          <>
            {searchCatalogue && (
              <SearchCard action={searchCatalogue} result={state?.search} role={role} t={t} onResult={clearError} onError={showError} />
            )}
            <CatalogueCard
              action={refreshCatalogue}
              status={state?.catalogue}
              refresh={state?.catalogue_refresh}
              t={t}
              onResult={clearError}
              onError={showError}
            />
          </>
        )}
      </Stack>
    </Page>
  )
}

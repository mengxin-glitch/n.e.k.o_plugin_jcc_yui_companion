import type { PluginSurfaceProps } from "@neko/plugin-ui"

export const metrics = ["round", "health", "gold", "level"] as const
export const outcomes = ["battle_win", "battle_loss", "match_win", "match_loss"] as const
export const searchCategories = ["auto", "hero", "trait", "equipment", "augment"] as const

type Metric = typeof metrics[number]
type Outcome = typeof outcomes[number]
export type DisplayMode = "normal" | "focus" | "fullscreen"
export const sections = ["match", "lineup", "equipment", "matchup", "videos", "library"] as const
export type Section = typeof sections[number]
export const sectionAction: Record<Section, string> = {
  match: "tactics_lineups", lineup: "tactics_lineups", equipment: "tactics_equipment",
  matchup: "tactics_analyze", videos: "tactics_videos", library: "tactics_search",
}
export type LineupPath = "fit" | "search" | "browse"
type BoardItemIcon = { name: string; url: string }
export type BoardUnit = {
  hero: string
  carry: boolean
  items: string[]
  portrait_url?: string
  item_icons?: BoardItemIcon[]
  row: number
  col: number
}
export type Lineup = {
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
  page?: number
  pages?: number
  total?: number
  status: "ok" | "not_found" | "needs_board" | "unavailable" | "updated"
  entries: Lineup[]
  season?: string
  version?: string
  stale: boolean
  bundled?: boolean
}
export type RosterGroup = {
  complete: boolean
  age_seconds: number
  until_ms: number
  gear_until_ms?: number
  members: {
    name: string
    form?: string
    stars?: number
    portrait_url?: string
    row?: number
    col?: number
    carry?: boolean
    confirmed_fields?: string[]
    equipment_complete?: boolean
    items: { name: string; url?: string | null }[]
  }[]
}
type ShopCard = {
  name: string
  form: string
  portrait_url?: string
  slots?: [number, number | null][]
}
type ShopReport = {
  status: "bought" | "skipped"
  picks: { name: string; form: string; count: number; prices?: (number | null)[] }[]
  outcome: "still_losing" | "stabilized" | ""
}
export type ShopInputs = Partial<Record<"gold" | "reserve_gold" | "bench_slots", number>>
export type TacticsState = {
  scan?: { reason: string; last_success: number | null; counts: Record<string, number> } | null
  roster?: { board?: RosterGroup; bench?: RosterGroup }
  guide?: (RosterGroup & {
    steps?: { step: number; level?: number; units: string[] }[]
    options?: (RosterGroup & { row: number; matching_units?: string[] })[]
  }) | null
  augment_panel?: {
    until_ms: number
    cards: { slot: number; name: string; rarity: string; image_url?: string; effect?: string }[]
    rules: { option?: string; next?: string; reason?: string; question?: string; partial_panel?: boolean;
      comparison?: { name: string; tags: string[]; notes: string[] }[] }
  } | null
  worn_until_ms?: number
  figures?: {
    status: "unavailable" | "ready" | "catalogue" | "bars" | "obscured"
    token?: string; round?: string; known?: number; held?: boolean; learned?: string[]
    names?: string[]; until_ms?: number; live_until_ms?: number
    positions?: { x: number; y: number; name?: string; confirmed?: string }[]
  } | null
  local_board?: {
    status: "waiting" | "reading" | "unavailable" | "backend_missing" | "unclear" | "read" | "lobby" | "reference" | "augments"
    age?: number
    gold?: number
    health?: number
    round?: string
    shop?: string[]
    shop_prices?: (number | null)[]
    worn_groups?: { x: number; y: number; equipment: string[]; crowded?: boolean }[]
    item_bar?: string[]
    equipment?: string[]
  } | null
  possible_recipes?: { item: string; recipe: string[] }[]
  recipes_until_ms?: number
  target_progress?: {
    gaps: { name: string; stars: number; count: number }[]
    name: string; board: string[]; bench: string[]; reported: string[]; pending: string[]; has_records: boolean
  }
  shop_plan?: {
    until_ms: number; gold: number | null; floor: number; spend: number; remaining: number | null; check_slots: number
    buys: (ShopCard & { count: number; stars: number; prices: number[]; available: number;
      buy_slots?: number[]; remaining: number; cost: number; carry: boolean; on_board: boolean })[]
    deferred: (ShopCard & { reason: string; short?: number })[]
  }
  shop_token?: string
  shop_row_key?: string
  shop_inputs?: ShopInputs
  shop_input_until_ms?: number
  shop_source?: "player" | "screen"
  shop_feedback?: ShopReport & { round: string; token: string; can_balance: boolean;
    offers: { name: string; form?: string; cost?: number }[]; selected: number[] }
  shop_until_ms?: number
  shop_upgrades?: { name: string; form?: string; count: number; stars: number; cost: number; remaining: number; floor: number }[]
  worn_equipment?: { name: string; form?: string; equipment: string[] }[]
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
    shop_feedback?: ShopReport
    advice: string[]
    action?: string
    spent?: number
    outcome?: string
  }[]
  search?: SearchResult | null
  catalogue?: CatalogueStatus
  item_icons?: { ready: number; total: number; failed: boolean } | null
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
export type VideoResult = {
  status: "ok" | "not_found" | "unavailable" | "query_required"
  keyword?: string
  search_url?: string
  videos?: Video[]
}
export type AdvisorResult = {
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
export type Translate = PluginSurfaceProps<TacticsState>["t"]
export type SearchCategory = typeof searchCategories[number]
export type SearchEntry = {
  image_url?: string
  ability_url?: string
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
export type SearchResult = {
  query: string
  category: SearchCategory
  status?: string
  message?: string
  season?: string
  version?: string
  version_checked_at?: string
  stale?: boolean
  bundled?: boolean
  entries: SearchEntry[]
  unavailable_categories?: string[]
}
export type CatalogueStatus = {
  season: string
  version: string
  checked_at: string
  stale: boolean
  bundled?: boolean
  tables?: number
  images?: number
  pack?: { tables: number; images: number }
  local?: { saved: number; total: number; failed: boolean }
  issues: { resource: string; status: string }[]
} | null
export type EquipmentChoice = {
  item: string
  champion: string
  form: string
  availability: "ready" | "craft" | "reference"
  location: string
  wearable: boolean
  free_slots: number | null
  additional_slots: number
  components_used?: string[]
  missing_parts?: string[]
  equipped_component?: string
  preview_required?: boolean
  reasons: string[]
  stats: string
  effect: string
}
export type EquipmentResult = {
  observed_item?: string
  components?: string[]
  items?: string[]
  icons?: Record<string, string>
  confirm_token?: string
  confirm_worn?: string[]
  conflict?: { item: string; part: string } | null
  remaining?: string[]
  until_ms?: number
  status?: string
  request?: { champion?: string; form?: string; options?: string[] }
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
export type EquipmentAction = PluginSurfaceProps<TacticsState>["actions"][number]

export type ExplainProps = {
  action?: EquipmentAction
  state?: TacticsState
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}

export type LineupActions = {
  explain: ExplainProps
  pick?: EquipmentAction
  ask?: EquipmentAction
  videos?: EquipmentAction
}

export const advisorTopics = ["craft", "loadout", "strength", "augments", "emblems", "stars"] as const
export type AdvisorTopic = typeof advisorTopics[number]

type AdvisorEntry<K extends keyof AdvisorResult> = NonNullable<AdvisorResult[K]> extends (infer Entry)[] ? Entry : never
export type AdvisorRow = Partial<AdvisorEntry<"entries"> & AdvisorEntry<"champions"> & AdvisorEntry<"plan">
  & AdvisorEntry<"craftable"> & AdvisorEntry<"candidates"> & AdvisorEntry<"options"> & AdvisorEntry<"levels">>
  & { stats?: string; detail?: string; notes?: string[] }

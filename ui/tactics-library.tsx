import { ActionButton, Alert, Card, FileDownload, Heading, Inline, Stack, StatusBadge, Text, useState } from "@neko/plugin-ui"
import { searchCategories } from "./tactics-types"
import type { TacticsState, VideoResult, Translate, SearchCategory, SearchEntry, SearchResult, CatalogueStatus, EquipmentChoice, EquipmentResult, EquipmentAction, ExplainProps } from "./tactics-types"
import { Explain, fieldStyle, Pane, Tile, useReadingVisible } from "./tactics-kit"

function assignmentLabel(choice: EquipmentChoice, t: Translate) {
  return t("tactics.equipmentAssignment", {
    item: choice.item,
    champion: [choice.champion, choice.form].filter(Boolean).join(" · "),
  })
}

export function EquipmentCard({ action, result: current, origin, t, onResult, onError, explain }: {
  explain: ExplainProps
  action: EquipmentAction
  result?: EquipmentResult
  origin?: string
  t: Translate
  onResult: () => void
  onError: (problem: Error) => void
}) {
  const live = useReadingVisible(current?.until_ms ?? 0)
  const result = current?.until_ms && !live ? undefined : current
  const [champion, setChampion] = useState(result?.request?.champion ?? "")
  const [form, setForm] = useState(result?.request?.form ?? "")
  const [items, setItems] = useState(result?.request?.options?.join(", ") ?? "")
  const options = items.split(/[、,，]/).map((name) => name.trim()).filter(Boolean).slice(0, 3)
  const plan = result?.actions ?? []
  const comparisons = result?.comparisons ?? []
  const choices = comparisons.length ? comparisons : plan
  const first = plan[0]
  const target = first ?? comparisons[0]
  const board = explain.state?.roster?.board
  const boardLive = useReadingVisible(board?.until_ms ?? 0)
  const gearLive = useReadingVisible(board?.gear_until_ms ?? board?.until_ms ?? 0)
  const matches = boardLive ? board?.members.filter(unit => unit.name === target?.champion &&
    (!target?.form || unit.form === target.form)) ?? [] : []
  const unit = matches.length === 1 ? matches[0] : undefined
  const confirmed = unit?.confirmed_fields?.includes("equipment")
  const worn = unit && (gearLive || confirmed) ? unit.items : []
  const icon = (name: string, size = 28, wornUrl?: string | null) => {
    const url = wornUrl || result?.icons?.[name]
    return <span className="jcc-gear-piece">
      {url && <img src={origin ? new URL(url, origin).href : url} width={size} height={size} alt=""
        onError={event => { event.currentTarget.hidden = true }} />}{name}
    </span>
  }
  const inventory = [...(result?.components ?? []), ...(result?.items ?? [])]
  const fields = (
    <Stack gap={8}>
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
        <ActionButton action={action} values={{ champion: champion.trim(), form: form.trim(), options }}
          tone="primary" onResult={onResult} onError={onError}>{t("tactics.equipmentAnalyze")}</ActionButton>
      </Inline>
    </Stack>
  )
  return (
    <Card>
      <Stack gap={10}>
        <Heading>{t("tactics.equipment")}</Heading>
        {current && !result && <Text>{t("tactics.gearExpired")}</Text>}
        {result?.status === "disputed" && <Alert tone="warning" message={t("tactics.gearDisputed")} />}
        {result?.advice && <section className="jcc-gear-step">
          {result.observed_item && target && <div className="jcc-gear-why" role="status">
            {t("tactics.gearObserved", { name: target.champion, item: result.observed_item })}
          </div>}
          <p className="jcc-equipment-lead">{result.advice}</p>
          {first && <div className="jcc-gear-recipe">
            {first.equipped_component && <span>{t("tactics.equipmentWornPart", { part: first.equipped_component })} ＋</span>}
            {first.components_used?.map((name, index, parts) => <span key={index}>{icon(name)} {index === parts.length - 1 ? " →" : " ＋"}</span>)}
            <strong>{icon(first.item, 38)}</strong>
          </div>}
          {(first || !inventory.length) && result.reason && <div className="jcc-gear-why">{result.reason}</div>}
          {target && <div className="jcc-gear-record">
            <span>{t("tactics.gearOn", { name: target.champion })}</span>
            <strong>{worn.length ? worn.map((item, index) => <span key={index}>{icon(item.name, 24, item.url)}</span>)
              : t(matches.length > 1 ? "tactics.gearMultiple"
                : unit?.equipment_complete && (gearLive || confirmed) ? "tactics.gearEmpty" : "tactics.gearUnknown")}
              {!!worn.length && !unit?.equipment_complete && <small>{t("tactics.gearPartial")}</small>}
            </strong>
            <span>{t("tactics.gearBag")}</span>
            <strong>{inventory.length ? inventory.map((name, index) => <span key={index}>{icon(name, 24)}</span>)
              : t(result.components || result.items ? "tactics.gearNone" : "tactics.gearBagUnknown")}</strong>
          </div>}
          {first && result.confirm_token && unit && (gearLive || confirmed) && <>
            {result.conflict && <small>{t("tactics.gearConflict", { name: result.conflict.item, part: result.conflict.part })}</small>}
            <div className="jcc-gear-confirm">
              <ActionButton action={action} tone="primary" values={{ confirm_token: result.confirm_token }}
                onResult={onResult} onError={onError}>
                {result.confirm_worn ? t("tactics.gearConfirmKnown", { names: result.confirm_worn.join("、") })
                  : t("tactics.gearConfirm")}
              </ActionButton>
              <span>{t(first.availability === "craft" ? "tactics.gearLeft" : "tactics.gearReadyLeft",
                { names: result.remaining?.join(" · ") || t("tactics.gearNone") })}</span>
            </div>
          </>}
          {first && !result.confirm_token && <small>{t("tactics.gearCheck")}</small>}
          {confirmed && !first && <small role="status">{t("tactics.gearRecorded")}</small>}
        </section>}
        {result?.request?.champion && (comparisons.length > 0 || result.status === "disputed") ? (
          <details className="jcc-equipment-query">
            <summary>{t("tactics.equipmentEditComparison", { name: result.request.champion })}</summary>
            {fields}
          </details>
        ) : fields}
        {result?.status === "updated" && <Text>{t("tactics.equipmentUpdated")}</Text>}
        {result?.status === "catalogue_refreshing" && <Text>{t("tactics.equipmentRefreshing")}</Text>}
        {result?.status === "catalogue_unavailable" && <Text>{t("tactics.equipmentUnavailable")}</Text>}
        {result?.stale && <Alert tone="warning" message={t("tactics.equipmentCache")} />}
        {result && <Explain details={explain} topic="equipment" />}
        {result?.reason && !choices.length && <Text>{result.reason}</Text>}
        {result?.question && <Text>{result.question}</Text>}
        {!!result?.unmatched_items?.length && (
          <Text>{t("tactics.equipmentUnmatched", { items: result.unmatched_items.join(" · ") })}</Text>
        )}
        {!!choices.length && <details className="jcc-equipment-query">
        <summary>{t("tactics.gearDetails")}</summary>
        {comparisons.length > 0 && plan.length > 1 && (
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
              {!!choice.missing_parts?.length && result?.components && !result.stale &&
                <Text>{t("tactics.gearMissing", { names: choice.missing_parts.join(" · ") })}</Text>}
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
        </details>}
        {result?.version && <Text>{t("tactics.equipmentVersion", { version: result.version })}</Text>}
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

function SearchEntryCard({ entry, t, origin }: { entry: SearchEntry; t: Translate; key?: string; origin?: string }) {
  const artwork = (url: string, side: number) => (
    <img alt="" width={side} height={side} key={url} src={origin ? new URL(url, origin).href : url}
      style={{ objectFit: "contain", background: "#142530", borderRadius: "6px", flexShrink: 0 }}
      onError={event => { event.currentTarget.style.display = "none" }} />
  )
  return (
    <Card>
      <Stack gap={6}>
        <Inline gap={8} wrap align="center">
          {entry.image_url && artwork(entry.image_url, 46)}
          <Heading>{entry.name}</Heading>
          <StatusBadge tone="default">{entry.type}</StatusBadge>
          {entry.cost != null && <StatusBadge tone="default">{t("tactics.entryCost", { value: entry.cost })}</StatusBadge>}
          {entry.rarity && <StatusBadge tone="default">{t("tactics.entryRarity", { value: entry.rarity })}</StatusBadge>}
        </Inline>
        {!!entry.traits?.length && <Text>{t("tactics.entryTraits", { value: entry.traits.join(" · ") })}</Text>}
        {entry.ability && <Inline gap={8} align="center" wrap>
          {entry.ability_url && artwork(entry.ability_url, 28)}
          <Text>{t("tactics.entryAbility", { value: entry.ability })}</Text>
        </Inline>}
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

export function SearchCard({ action, result, role, t, origin, onResult, onError }: {
  origin?: string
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
            {result.stale && <Alert tone="warning" message={t(result.bundled ? "tactics.bundledLookup" : "tactics.searchCache")} />}
            {!!result.unavailable_categories?.length && (
              <Text>{t("tactics.searchMissing", { categories: result.unavailable_categories.join(" · ") })}</Text>
            )}
            {result.entries.length
              ? result.entries.map((entry, index) => <SearchEntryCard key={`${entry.type}-${entry.name}-${index}`} entry={entry} t={t} origin={origin} />)
              : result.status && result.status !== "ok" && (
                <Text>{t(`tactics.searchStatus.${result.status}`, { query: result.query, defaultValue: result.message ?? "" })}</Text>
              )}
          </>
        )}
      </Stack>
    </Card>
  )
}

export function CatalogueCard({ action, status, icons, refresh, t, onResult, onError }: {
  action?: EquipmentAction
  status?: CatalogueStatus
  icons?: TacticsState["item_icons"]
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
        {status?.bundled && <Alert tone="info" message={t("tactics.bundledStatus", { tables: status.tables, images: status.images })} />}
        {status?.pack && <Text>{t("tactics.offlineReady", { tables: status.pack.tables, images: status.pack.images })}</Text>}
        {status?.stale && !status.bundled && <Alert tone="warning" message={t("tactics.catalogueStale")} />}
        {status && !status.bundled && (
          <Inline gap={10} wrap align="center">
            <StatusBadge tone={status.local && status.local.saved === status.local.total ? "success" : "default"}>
              {status.local
                ? t("tactics.localTables", { saved: status.local.saved, total: status.local.total })
                : t("tactics.memoryOnly")}
            </StatusBadge>
            {icons && icons.total > 0 && (
              <StatusBadge tone={icons.ready === icons.total ? "success" : "default"}>
                {t("tactics.iconCoverage", { ready: icons.ready, total: icons.total })}
              </StatusBadge>
            )}
          </Inline>
        )}
        {(status?.local?.failed || icons?.failed) && <Text>{t("tactics.localSaveFailed")}</Text>}
        {icons && icons.ready < icons.total && <Text>{t("tactics.iconRetry")}</Text>}
        {!!status?.issues?.length && (
          <Text>{t("tactics.catalogueIssues", { resources: status.issues.map(({ resource }) => t(`catalogue.${resource}`, { defaultValue: resource })).join(" · ") })}</Text>
        )}
        {refresh && <Text>{t(`tactics.catalogueRefresh.${refresh.status}`)}</Text>}
      </Stack>
    </Card>
  )
}

export function VideoSection({ result, action, suggestion, t, onResult, onError }: {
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

import ast
import asyncio
import hashlib
import importlib
import json
import re
import sys
import tomllib
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from plugin.plugins.jcc_yui_companion import YuiJccCompanion
from plugin.plugins.jcc_yui_companion.advisor import STAR_FIELDS
from plugin.plugins.jcc_yui_companion.capture import is_game_window, normalize_executable
from plugin.plugins.jcc_yui_companion.event_narration import NARRATION_EVENT_TYPES
from plugin.plugins.jcc_yui_companion.game_chat import CHAT_MODES
from plugin.plugins.jcc_yui_companion.live_dialogue import LiveDialogue
from plugin.plugins.jcc_yui_companion.look_feedback import LOOK_TEXT, VISION_NOTICE, LookStatus
from plugin.plugins.jcc_yui_companion.personas import PERSONAS
from plugin.plugins.jcc_yui_companion.reactions import OUTCOMES
from plugin.plugins.jcc_yui_companion.tactics import SEARCH_CATEGORIES
from plugin.sdk.plugin import NekoPluginBase

ROOT = Path(__file__).resolve().parents[1]


def test_manifest_loads_sdk_entrypoint() -> None:
    manifest = tomllib.loads((ROOT / "plugin.toml").read_text(encoding="utf-8"))

    package = importlib.import_module("plugin.plugins.jcc_yui_companion")
    assert sys.modules["__init__"] is package
    assert manifest["plugin"]["id"] == "jcc_yui_companion"
    assert manifest["plugin"]["entry"] == "plugin.plugins.jcc_yui_companion:YuiJccCompanion"
    assert issubclass(YuiJccCompanion, NekoPluginBase)
    panels = {panel["id"]: panel for panel in manifest["plugin"]["ui"]["panel"]}
    assert set(panels) == {"main", "tactics"}
    assert all((ROOT / panel["entry"]).is_file() for panel in panels.values())


def test_manifest_lists_panel_actions_when_the_host_falls_back_from_package_metadata() -> None:
    plugin = tomllib.loads((ROOT / "plugin.toml").read_text(encoding="utf-8"))["plugin"]
    entries = {entry["id"] for entry in plugin["entries"]}
    assert entries == {
        "companion_control", "companion_vision", "set_launch_invitation", "set_companion_persona", "answer_launch_invitation",
        "set_game_chat_mode", "set_event_narration", "test_local_board",
        "tactics_window", "tactics_explain", "tactics_auto_explain", "tactics_shop_feedback", "tactics_identify", "tactics_figure_edit",
        "tactics_lineups", "tactics_equipment", "tactics_reaction", "tactics_ask_reaction",
        "tactics_search", "tactics_refresh_catalogue", "tactics_analyze",
        "tactics_pick_lineup", "tactics_ask_lineup", "tactics_videos", "tactics_matchup",
        "jcc_coach",
    }
    assert all(callable(getattr(YuiJccCompanion, entry, None)) for entry in entries)
    assert all(entry["metadata"]["agent_auto"] is False for entry in plugin["entries"])
    source = ast.parse((ROOT / "__init__.py").read_text(encoding="utf-8"))
    decorators = [
        node for node in ast.walk(source) if isinstance(node, ast.Call) and getattr(node.func, "id", None) == "plugin_entry"
    ]
    declarations = [{kw.arg: kw.value for kw in node.keywords} for node in decorators]
    assert len(entries) == len(plugin["entries"]) == len(declarations)
    package = importlib.import_module("plugin.plugins.jcc_yui_companion")
    entry_ids = [row["id"] for row in declarations]
    # The invitation card and its panel action share the INVITE_ACTION constant.
    assert {getattr(package, node.id) if isinstance(node, ast.Name) else ast.literal_eval(node)
            for node in entry_ids} == entries
    assert all(ast.literal_eval(row["metadata"])["agent_auto"] is False for row in declarations)
    for document in ("README.md", "REVIEW.md"):
        assert f"普通入口共 {len(entries)} 个" in (ROOT / document).read_text(encoding="utf-8")


def test_legacy_coach_entry_forwards_to_the_canonical_handler() -> None:
    coach = AsyncMock(return_value={"status": "ok", "rules": {"next": "继续稳血"}})
    live = LiveDialogue()
    plugin = SimpleNamespace(match_coach=SimpleNamespace(coach=coach), session=SimpleNamespace(live=live))

    result = asyncio.run(YuiJccCompanion.jcc_coach(plugin, focus="auto"))

    assert result.unwrap() == {"status": "ok", "rules": {"next": "继续稳血"}}
    coach.assert_awaited_once_with(focus="auto")
    assert live.view(live.clock())["recent"][0]["tool"] == "jcc_coach"
    assert live.player_recently_spoke(live.clock())


def test_review_permissions_and_defaults() -> None:
    manifest = tomllib.loads((ROOT / "plugin.toml").read_text(encoding="utf-8"))
    defaults = tomllib.loads((ROOT / "config.example.toml").read_text(encoding="utf-8"))

    assert manifest["plugin_runtime"]["auto_start"] is False
    assert manifest["plugin_runtime"]["timeout"] == 30
    assert defaults["companion"]["game_executable"] == ""
    assert defaults["companion"]["game_chat_mode"] == "auto"
    assert defaults["companion"]["game_chat_executables"] == []
    assert defaults["companion"]["narration"] == {"preview": False, "muted_events": []}
    assert manifest["permissions"]["require"]["system.network:connect"]["hosts"] == [
        "jcc.qq.com",
        "game.gtimg.cn",
        "api.bilibili.com",
        "127.0.0.1",
    ]
    assert set(manifest["permissions"]["ask"]) == {"plugin_sdk.main_agent.conversations:read", "system.process:spawn"}
    assert "system.process:spawn" not in manifest["permissions"]["require"]


def test_license_and_version_match_between_repository_and_manifest() -> None:
    manifest_text = (ROOT / "plugin.toml").read_text(encoding="utf-8")
    manifest = tomllib.loads(manifest_text)["plugin"]
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    assert manifest["version"] == metadata["version"]
    assert metadata["license"] == "Apache-2.0"
    assert f"# SPDX-License-Identifier: {metadata['license']}" in manifest_text.splitlines()
    assert metadata["license-files"] == ["LICENSE"]
    assert "Version 2.0, January 2004" in (ROOT / "LICENSE").read_text(encoding="utf-8")


def test_panel_distinguishes_launcher_from_board_state() -> None:
    panel = (ROOT / "ui" / "panel.tsx").read_text(encoding="utf-8")

    assert "state?.board_window_available" in panel
    assert "panel.boardDetected" in panel
    assert "panel.launcherDetected" in panel
    assert "panel.waitingForBoardWindow" in panel


def test_game_window_needs_matching_executable() -> None:
    game = r"C:\Games\金铲铲之战\game\x64\package\jkchess_hd.exe"
    browser = r"C:\Program Files\Browser\browser.exe"

    assert is_game_window("jkchess_hd", game)
    assert not is_game_window("金铲铲之战", browser)
    assert not is_game_window("jkchess_hd", game, normalize_executable(r"D:\OtherGame\board.exe"))


def test_panel_locales_cover_dynamic_statuses_and_personas() -> None:
    english, chinese = (
        json.loads((ROOT / "i18n" / f"{locale}.json").read_text(encoding="utf-8"))
        for locale in ("en", "zh-CN")
    )
    assert english.keys() == chinese.keys()
    assert {
        "panel.boardDetected",
        "panel.launcherDetected",
        "panel.waitingForGameWindow",
        "panel.waitingForBoardWindow",
    } <= english.keys()
    assert {f"look.{status.value}" for status in LookStatus} <= english.keys()
    assert {status: chinese[f"look.{status.value}"] for status in LookStatus} == LOOK_TEXT
    assert {f"persona.{persona}.{field}" for persona in PERSONAS for field in ("label", "preview", "approach")} <= english.keys()
    assert chinese["panel.visionNotice"] == VISION_NOTICE
    assert "third-party cloud provider" in english["panel.visionNotice"]


def test_all_surface_translation_keys_and_dynamic_key_families_exist():
    surface_source = "\n".join(path.read_text(encoding="utf-8") for path in (ROOT / "ui").glob("*.tsx"))
    literal_keys = set(re.findall(r"\bt\(\s*[\"']([^\"']+)[\"']", surface_source))
    other_sources = "\n".join(
        (ROOT / path).read_text(encoding="utf-8")
        for path in ("__init__.py", "static/client.js", "static/desktop.js", "plugin.toml")
    )
    namespaces = "catalogue|desktop|gameChat|look|mode|mouse|panel|persona|tactics"
    literal_keys.update(re.findall(rf'["\']((?:{namespaces})\.[\w.]+)["\']', surface_source + "\n" + other_sources))

    modes = ("idle", "quiet", "watching")
    metrics = ("round", "health", "gold", "level")
    families = {
        "mode.{}.hint": modes,
        "mode.{}.label": modes,
        "persona.{}.label": PERSONAS,
        "persona.{}.approach": PERSONAS,
        "persona.{}.preview": PERSONAS,
        "gameChat.{}": CHAT_MODES,
        "catalogue.{}": ("herourl", "raceurl", "joburl", "equipurl", "hexurl", "traiturl", "missionurl", "lineup"),
        "look.{}": tuple(status.value for status in LookStatus),
        "mouse.{}": ("host_layout", "failed"),
        "panel.equipmentCatalogue.{}": ("checking", "current", "stale", "unavailable"),
        "panel.focusResult.{}": ("declined", "cancelled", "unsupported", "busy", "failed"),
        "panel.diagnostic.board.{}": (
            "reading", "readingHint", "failed", "failedHint", "failedDetail", "localUnavailable",
            "backendMissing", "backendMissingHint", "stale", "staleDetail", "ready", "readSummary",
            "readEmpty", "unclear", "reference", "augmentHint", "gear", "round", "gold", "health",
            "shopCount", "waitingLocalHint", "lobby", "augments", "waiting", "waitingHint", "noData", "noDataHint",
        ),
        "panel.installation.{}": ("board_available", "launcher_only", "not_found", "configured_missing", "checking", "unavailable"),
        "panel.metric.{}": metrics,
        "panel.tool.{}": ("jcc_companion", "jcc_knowledge", "jcc_coach", "jcc_pool", "jcc_augment_pool", "jcc_advisor"),
        "panel.eventPriority.{}": ("critical", "normal"),
        "panel.eventNarration.{}": ("idle", "deferred", "ready", "blocked"),
        "panel.narrationEvent.{}": NARRATION_EVENT_TYPES,
        "panel.voiceConnection.{}": ("unknown", "other_role", "connecting", "connected", "off"),
        "panel.voiceActivity.{}": ("analyzing", "waiting", "listening", "heard", "responding", "awaiting_audio", "playing"),
        "panel.narrationOutcome.{}": ("previewed", "submitted", "retry_wait", "failed"),
        "panel.source.{}": ("screen", "player", "example", "mixed"),
        "tactics.{}": ("early_game", "leveling", "positioning", "augments"),
        "tactics.analysis.{}": ("craft", "loadout", "strength", "augments", "emblems", "stars"),
        "tactics.catalogueRefresh.{}": ("refreshing", "current", "stale", "unavailable"),
        "tactics.equipmentAvailability.{}": ("ready", "craft", "reference"),
        "tactics.lineupStatus.{}": ("not_found", "needs_board", "unavailable", "updated"),
        "tactics.location.{}": ("board", "bench"),
        "tactics.planArea.{}": ("board", "bench", "reported", "pending"),
        "tactics.planSkip.{}": ("budget", "price", "space", "pressure", "held", "form", "unverified"),
        "tactics.roster.{}": ("board", "bench", "guide"),
        "tactics.confirmed.{}": ("stars", "equipment", "emblems"),
        "tactics.metricLabel.{}": metrics,
        "tactics.outcome.{}": OUTCOMES,
        "tactics.searchCategoryOption.{}": SEARCH_CATEGORIES,
        "tactics.searchStatus.{}": ("not_found", "unavailable", "query_required", "invalid_category"),
        "tactics.section.{}": ("match", "lineup", "equipment", "matchup", "videos", "library"),
        "tactics.starStat.{}": STAR_FIELDS.values(),
        "tactics.streak.{}": ("win", "loss"),
    }
    templates = {
        re.sub(r"\$\{[^}]+\}", "{}", template)
        for template in re.findall(rf"`((?:{namespaces})\.[^`\n]*\$\{{[^}}]+\}}[^`\n]*)`", surface_source)
    }
    assert templates == set(families)
    required = literal_keys | {template.format(value) for template, values in families.items() for value in values}
    for locale in ("en", "zh-CN"):
        messages = json.loads((ROOT / "i18n" / f"{locale}.json").read_text(encoding="utf-8"))
        assert not (missing := required - messages.keys()), f"{locale} UI translations missing {sorted(missing)}"
        assert not (unused := messages.keys() - required), f"{locale} unused UI translations {sorted(unused)}"


def test_dedicated_golden_spatula_panel_is_packaged_alongside_hosted_surfaces() -> None:
    manifest = tomllib.loads((ROOT / "plugin.toml").read_text(encoding="utf-8"))["plugin"]
    metadata = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    surfaces = {panel["id"] for panel in manifest["ui"]["panel"]}
    html = (ROOT / "static" / "index.html").read_text(encoding="utf-8")
    generated = json.loads((ROOT / "static" / "build.json").read_text(encoding="utf-8"))
    dedicated_css = (ROOT / "static" / "desktop.css").read_text(encoding="utf-8")
    tactics_source = (ROOT / "ui" / "tactics.tsx").read_text(encoding="utf-8")

    assert manifest["version"] == metadata["version"]
    assert manifest["ui"]["expose_legacy_static_panel"] is False
    assert surfaces == {"main", "tactics"}
    assert html.count('id="root"') == 1
    assert '<script type="module" src="./desktop.js"></script>' in html
    assert '"/ui/plugins/' not in html
    assert 'className="jcc-match-hero"' in tactics_source
    assert ".jcc-content .jcc-match-hero" in dedicated_css
    companion_source = (ROOT / "ui" / "panel.tsx").read_text(encoding="utf-8")
    assert "state?.dedicated_panel_available" in companion_source
    assert "encodeURIComponent(props.plugin.id)" in companion_source
    assert 'dedicatedUrl?.searchParams.set("locale", props.locale)' in companion_source
    assert "ui/desktop.tsx" in generated["sources"]
    assert {f"ui/{p.name}" for p in (ROOT / "ui").glob("*.tsx")} <= generated["sources"].keys()
    assert set(generated["sources"]) >= {
        "ui/panel.tsx", "ui/tactics.tsx", "ui/desktop.tsx", "i18n/en.json", "i18n/zh-CN.json",
    }
    assert generated["host"]["commit"]
    assert set(generated["host"]["files"]) == {
        "frontend/plugin-manager/src/components/plugin/hosted/ui-kit/runtime.js",
        "frontend/plugin-manager/src/components/plugin/hosted/ui-kit/styles.css",
        "static/plugin-ui-sdk/display.js",
    }
    for source, expected_hash in generated["sources"].items():
        text = (ROOT / source).read_text(encoding="utf-8")
        assert hashlib.sha256(text.encode("utf-8")).hexdigest() == expected_hash
    for asset in (
        "desktop.css", "desktop.js", "client.js", "favicon.svg", "neko-ui.js", "neko-ui.css", "surfaces.js",
        "startup-locales.js", "navigation.css",
    ):
        assert (ROOT / "static" / asset).is_file(), asset


def test_plugin_startup_registers_the_dedicated_static_panel(monkeypatch) -> None:
    import plugin.plugins.jcc_yui_companion as companion_module

    calls = []

    class FakePlugin:
        logger = None
        session = SimpleNamespace(load_settings=AsyncMock(), role="Yui", game_chat=SimpleNamespace(refresh=AsyncMock(return_value=None)))
        references = SimpleNamespace(warm=AsyncMock(), catalogue=SimpleNamespace(open_pack=AsyncMock(), missing_tables_due=lambda: False))
        tactics = SimpleNamespace(refresh_equipment=AsyncMock())
        match_coach = object()
        game_input = SimpleNamespace(start=Mock())

        def register_static_ui(self, **kwargs):
            calls.append(kwargs)
            return True

    monkeypatch.setattr(companion_module, "register_tools", lambda *_: None)

    async def worker():
        await companion_module.YuiJccCompanion.detect_game_chat(fake_plugin)
        fake_plugin.references.warm.assert_not_awaited()
        await companion_module.YuiJccCompanion.refresh_equipment_catalogue(fake_plugin)
        assert fake_plugin._warmup.done() and not fake_plugin._warmup.cancelled()
        await companion_module.YuiJccCompanion.detect_game_chat(fake_plugin)
        fake_plugin.references.warm.assert_awaited_once()

    fake_plugin = FakePlugin()
    result = asyncio.run(companion_module.YuiJccCompanion.startup(fake_plugin))
    assert result.unwrap() == {"role": "Yui"}
    fake_plugin.references.warm.assert_not_called()
    asyncio.run(worker())

    assert calls == [{"cache_control": "no-cache"}]
    assert fake_plugin.dedicated_panel_available is True

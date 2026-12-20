"""Exercise the read-only pack through chat, tactical views and the warm-up timer."""

import asyncio
import hashlib
import json
import time
from dataclasses import asdict, replace
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion import catalogue, local_board, reference_pack
from plugin.plugins.jcc_yui_companion.board_icons import icon_set_id, signature_record
from plugin.plugins.jcc_yui_companion.catalogue import CacheEntry, Season
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession, ScreenObservation
from plugin.plugins.jcc_yui_companion.local_board import LocalBoardReader
from plugin.plugins.jcc_yui_companion.match_roster import local_lineups
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel
from plugin.plugins.jcc_yui_companion.tool_registration import register_tools

BASE = "https://game.gtimg.cn/images/lol/act/jkzlk/"
STAMP = "2026-12-16T12:49+08:00"


def write_pack(root, document):
    resources = root / "resources"
    resources.mkdir(exist_ok=True)
    blob = json.dumps(document, ensure_ascii=False).encode("utf8")
    (resources / "season.json").write_bytes(blob)
    (resources / "season.sha256").write_text(hashlib.sha256(blob).hexdigest(), encoding="ascii")


@pytest.fixture
def document(tmp_path):
    urls = {key: f"{catalogue.DATA_ROOT}/19/19.19.2-S20/{key}.js" for key in catalogue.DATA_TABLES}
    urls["lineup"] = catalogue.LINEUP_ROOT + "m19/1/2/lineup_detail_total.json"
    season = Season("测试", "19", "S20", "19.19.2", "", urls)
    tables = {key: {"1": {"name": "测试"}} for key in urls}
    tables["lineup"] = {}
    tables["herourl"] = {
        str(i): {"name": name, "price": 4, "heroType": 0, "showHeroTag": 1, "picture": BASE + f"{i}.png"}
        for i, name in enumerate(("金克丝", "阿卡丽(K/DA)", "阿卡丽(真实伤害)"), 101)
    }
    tables["equipurl"] = {
        "1": {"name": "反曲之弓", "type": "基础装备", "picture": BASE + "bow.png"},
        "2": {"name": "无用大棒", "type": "基础装备"},
        "3": {"name": "鬼索的狂暴之刃", "type": "成型装备", "synthesis1": 1, "synthesis2": 2,
              "picture": BASE + "blade.png"},
    }
    files = {}
    atlas = tmp_path / "static/atlas"
    atlas.mkdir(parents=True)
    for image in ("101.png", "102.png", "103.png", "bow.png", "blade.png"):
        data = image.encode()
        digest = hashlib.sha256(data).hexdigest()
        filename = digest[:20] + ".png"
        (atlas / filename).write_bytes(data)
        files[BASE + image] = {"file": filename, "sha256": digest}
    doc = {
        "format": 1, "season": asdict(season), "checked": STAMP, "tables": tables, "files": files,
        "icons": {"season": icon_set_id(season), "items": {"反曲之弓": signature_record(BASE + "bow.png", b"a" * 108)}},
    }
    write_pack(tmp_path, doc)
    return doc


@pytest.fixture
def setup(document, tmp_path, monkeypatch):
    session = CompanionSession(Mock())
    refs = ReferenceQueries(session)
    client = refs.catalogue
    load = reference_pack.load_pack
    monkeypatch.setattr(reference_pack, "load_pack", lambda: load(tmp_path))
    asyncio.run(client.open_pack(session.host.logger))
    assert client.pack
    session.local_board = LocalBoardReader(session, client)
    coach = MatchCoach(session, refs, session.host.logger)
    register_tools(session.host, session, refs, coach)
    tools = {call.kwargs["name"]: call.kwargs["handler"] for call in session.host.register_llm_tool.call_args_list}
    monkeypatch.setattr(catalogue, "download", Mock(side_effect=OSError("offline")))
    return session, client, TacticsPanel(session, refs), tools


def test_cold_offline_lookup_is_immediate_and_cannot_pass_as_live_data(setup):
    _, client, panel, tools = setup
    result = asyncio.run(tools["jcc_knowledge"](category="equipment", names=["羊刀"]))
    assert result["bundled"] and result["stale"] and "19.19.2" in result["answer_guide"]
    assert result["matches"][0]["entries"][0]["recipe"] == ["反曲之弓", "无用大棒"]
    assert asyncio.run(panel.search_catalogue("羊刀", "equipment"))["status"] == "ok"
    assert panel.state()["search"]["bundled"] and panel.state()["catalogue"]["images"] == 5
    assert panel.state()["search"]["entries"][0]["image_url"] == client.pack.images[BASE + "blade.png"]
    catalogue.download.assert_not_called()
    assert not client.cached_rows("equipurl") and not client.cached_season()
    assert asyncio.run(client.tables(("equipurl",)))[0] is None
    assert client.resource_status("equipurl")["status"] == "unavailable"


def test_pack_never_overwrites_the_same_patch_or_crosses_seasons(setup):
    _, client, _, _ = setup
    pack = client.pack
    now = time.monotonic()
    client._cache["season"] = CacheEntry(pack.season, now + 60, STAMP, 1)
    assert client.lookup_pack(("equipurl",))
    key = client._table_key(pack.season, "equipurl")
    client._cache[key] = CacheEntry({"9": {"name": "新版装备"}}, now + 60, STAMP, 2)
    assert not client.lookup_pack(("equipurl",))
    assert asyncio.run(client.lookup("equipment", ["新版装备"]))["matches"][0]["entries"][0]["name"] == "新版装备"
    client._cache["season"] = CacheEntry(replace(pack.season, season_id="S21"), now + 60, STAMP, 3)
    assert not client.lookup_pack(("herourl",)) and not client.pack_compatible()
    assert not client.cached_rows("equipurl")


def test_only_verified_slots_reuse_pack_signatures(setup, monkeypatch):
    session, client, _, _ = setup
    pack = client.pack
    now = time.monotonic()
    client._cache["season"] = CacheEntry(pack.season, now + 60, STAMP, 1)
    key = client._table_key(pack.season, "equipurl")
    rows = pack.tables["equipurl"]
    client._cache[key] = CacheEntry(rows, now + 60, STAMP, 2)
    load = AsyncMock(return_value={})
    monkeypatch.setattr(local_board, "load_icons", load)
    reader = session.local_board
    client.library = Mock()
    client.library.store.get = AsyncMock(return_value=Mock(unwrap=Mock(return_value=None)))
    asyncio.run(reader.restore_icons())
    assert reader.icons == {"反曲之弓": b"a" * 108}
    load.assert_not_awaited()
    asyncio.run(reader.refresh_icons(preload=True))
    assert reader.icons == {"反曲之弓": b"a" * 108}
    assert set(load.await_args.args[0]) == {"3"}
    changed = {**rows, "1": {**rows["1"], "picture": BASE + "replacement.png"}}
    client._cache[key] = CacheEntry(changed, now + 60, STAMP, 3)
    asyncio.run(reader.refresh_icons(preload=True))
    assert not reader.icons and set(load.await_args.args[0]) == {"1", "3"}


@pytest.mark.parametrize("problem", ["checksum", "foreign_origin", "missing_index", "malformed"])
def test_damaged_pack_falls_back_to_online_mode(tmp_path, document, monkeypatch, problem):
    if problem == "checksum":
        (tmp_path / "resources/season.json").write_bytes(b"{}")
    elif problem == "missing_index":
        (tmp_path / "resources/season.sha256").unlink()
    else:
        if problem == "foreign_origin":
            document["season"]["urls"]["herourl"] = "https://example.invalid/hero.js"
        else:
            document["tables"]["herourl"] = []
        write_pack(tmp_path, document)
    load = reference_pack.load_pack
    monkeypatch.setattr(reference_pack, "load_pack", lambda: load(tmp_path))
    client = catalogue.OfficialCatalogue()
    asyncio.run(client.open_pack(Mock()))
    assert client.pack is None and not client.season_status()


def test_one_bad_image_cannot_replace_other_portraits_or_change_the_source_guide(tmp_path, document, setup):
    _, client, _, _ = setup
    art = document["files"][BASE + "101.png"]
    (tmp_path / "static/atlas" / art["file"]).write_bytes(b"bad")
    client.pack = reference_pack.load_pack()
    assert len(client.pack.images) == 4 and BASE + "101.png" not in client.pack.images
    source = [{"board": [{"portrait_url": BASE + "102.png", "item_icons": [{"name": "弓", "url": BASE + "bow.png"}]}]}]
    view = local_lineups(source, client)[0]["board"][0]
    assert view["portrait_url"].startswith("/plugin/") and view["item_icons"][0]["url"].startswith("/plugin/")
    assert source[0]["board"][0]["portrait_url"] == BASE + "102.png"


def test_roster_retains_duplicates_forms_and_known_empty_slots_without_inventing_members(setup):
    session, client, panel, tools = setup
    snapshot = {
        "round": "3-2", "board": [
            {"name": "金克丝", "stars": 2, "equipment": ["羊刀", "羊刀"]},
            {"name": "阿卡丽"}, {"name": "阿卡丽", "form": "K/DA", "stars": 1},
        ], "bench": [{"name": "金克丝", "stars": 1, "equipment": [], "equipment_complete": True}],
    }
    asyncio.run(tools["jcc_coach"](source="player", focus="position", snapshot=snapshot))
    state = panel.state()["roster"]
    assert not state["board"]["complete"]
    carry, ambiguous, explicit = state["board"]["members"]
    assert carry["stars"] == 2 and carry["portrait_url"] == client.pack.images[BASE + "101.png"]
    assert [item["url"] for item in carry["items"]] == [client.pack.images[BASE + "blade.png"]] * 2
    assert [item["name"] for item in carry["items"]] == ["鬼索的狂暴之刃"] * 2
    assert "portrait_url" not in ambiguous and "stars" not in ambiguous
    assert explicit["portrait_url"] == client.pack.images[BASE + "102.png"]
    assert state["bench"]["members"][0]["equipment_complete"]
    session.screen_observation = ScreenObservation("scout", time.monotonic(), screen={
        "view": "opponent_board", "opponent_units": [{"name": "敌方棋子"}],
    })
    chat = asyncio.run(tools["jcc_companion"](action="status"))
    assert "敌方棋子" not in str(chat["roster"]) and "portrait_url" not in str(chat["roster"])
    assert chat["roster"]["bench"]["members"][0]["stars"] == 1
    assert list(chat["roster"]["board"]["members"][0]["equipment"]) == ["羊刀", "羊刀"]
    session.match_needs_confirmation = True
    assert not panel.state()["roster"]
    assert "roster" not in asyncio.run(tools["jcc_companion"](action="status"))
    session.match_needs_confirmation = False
    asyncio.run(tools["jcc_coach"](source="player", focus="position", snapshot={"round": "3-3"}))
    assert not panel.state()["roster"]


def test_new_patch_uses_only_unchanged_augment_art_without_reusing_old_effects(setup):
    _, client, _, _ = setup
    pack = client.pack
    row = {"name": "经济强化", "level": "2", "icon": "art", "desc": "获得1金币"}
    pack.tables["hexurl"] = {"1": row}
    pack.augment_tiles["art"] = b"image"
    update = replace(pack.season, version="19.19.3")
    live = {"1": {**row, "desc": "获得2金币"}}
    assert pack.live_augment_tiles(update, live) == {"art": b"image"}
    assert not pack.live_augment_tiles(replace(update, season_id="S21"), live)
    assert not pack.live_augment_tiles(replace(update, mode="20"), live)
    for field in ("name", "level", "icon"):
        assert not pack.live_augment_tiles(update, {"1": {**row, field: "changed"}})
    assert not pack.live_augment_tiles(update, {**live, "2": {**row, "name": "另一个强化"}})


def test_offline_augment_search_finds_effects_and_keeps_tiers_separate(setup):
    session, client, panel, _ = setup
    client.pack.tables["hexurl"] = {
        "1": {"name": "知识下载 I", "level": "1", "desc": "获得20点经验"},
        "2": {"name": "知识下载 II", "level": "2", "desc": "获得30点经验"},
    }
    assert asyncio.run(panel.search_catalogue("30点经验", "augment"))["count"] == 1
    assert panel.search["entries"][0]["name"] == "知识下载 II"
    assert panel.search["bundled"] and panel.search["stale"]
    assert asyncio.run(panel.search_catalogue("知识下载", "augment"))["count"] == 2
    assert not session.match.view(time.monotonic())[0]
    catalogue.download.assert_not_called()


def test_paged_offline_library_covers_every_guide_and_combines_unit_trait_and_item(setup):
    session, client, panel, _ = setup
    data = client.pack.tables
    data["herourl"]["101"]["species"] = "9"
    data["raceurl"]["9"] = {"name": "摇滚乐"}
    data["lineup"] = {
        str(i): {"detail": {"line_name": f"攻略{i}", "hero_location": [
            {"hero_id": "101", "is_carry_hero": True, "equipment_id": "3" if i > 5 else "1", "location": "1,1"},
            {"hero_id": "102", "location": "2,2"},
        ]}} for i in range(14)
    }

    async def check():
        assert len((await client.lookup("lineup", []))["matches"][0]["entries"]) == 3
        seen = []
        for page in range(1, 4):
            await panel.load_lineups("browse", page=page)
            results = panel.state()["lineups"]
            assert (results["total"], results["page"], results["pages"]) == (14, page, 3)
            seen.extend(row["lineup_id"] for row in results["entries"])
        assert seen == list(data["lineup"])
        await panel.load_lineups("search", "阿卡丽 摇滚乐 鬼索", page=2)
        assert panel.lineups["total"] == 8
        assert [r["lineup_id"] for r in panel.lineups["entries"]] == ["12", "13"]
        assert panel.pick_lineup("1")["status"] == "not_found"
        assert panel.pick_lineup("13")["status"] == "ok"
        await panel.load_lineups("browse", page=1)
        assert panel.state()["target_lineup"]["lineup"]["lineup_id"] == "13"
        session.host.push_message.assert_not_called()
        catalogue.download.assert_not_called()

    asyncio.run(check())


def test_full_package_covers_all_guide_portraits_and_gear():
    pack = reference_pack.load_pack()
    if not pack:
        pytest.skip("Reference pack is generated in the full Windows build")
    from plugin.plugins.jcc_yui_companion.catalogue_art import illustrated_entries
    from plugin.plugins.jcc_yui_companion.knowledge import reference_records

    recognition = {row.get("picture") for key in ("herourl", "equipurl") for row in pack.tables[key].values()
                   if str(row.get("type")) != "-1"}
    assert set(pack.signatures) == recognition & set(pack.images)
    assert set(pack.augment_tiles) == {row["icon"] for row in pack.tables["hexurl"].values()}
    assert all(len(tile) == 16 * 16 * 3 for tile in pack.augment_tiles.values())
    for key, field in (("raceurl", "picture"), ("joburl", "picture"), ("hexurl", "icon"), ("herourl", "skillIcon")):
        for row in pack.tables[key].values():
            # Public tables also flag neutral monsters as visible. Only actual champion
            # skills are served by hero_records. Guide summons are checked below.
            if key != "herourl" or (str(row.get("showHeroTag")) == "1" and str(row.get("heroType")) == "0"):
                assert row[field] in pack.images
    assert all(len(tile) == 8 * 8 * 3 for tile in pack.signatures.values())
    client = Mock(pack=pack)
    client.pack_compatible.return_value = True
    for category in ("hero", "trait", "equipment", "augment"):
        results = [record.result() for record in reference_records(category, pack.tables, pack.season, None)]
        cards = illustrated_entries(results, pack.reference(())[2], client)
        assert cards and all(card.get("image_url") for card in cards)
        if category == "hero":
            assert all(card.get("ability_url") for card in cards)
    records = reference_records("lineup", pack.tables, pack.season, None)
    assert records
    for record in records:
        row = record.result()
        positions = pack.tables["lineup"][row["lineup_id"]]["detail"]["hero_location"]
        assert len(row["board"]) == len(positions)
        for raw, unit in zip(positions, row["board"], strict=True):
            if unit.get("unlisted_pet"):
                assert raw.get("chess_type") == "pet" and str(raw["hero_id"]) not in pack.tables["herourl"]
                assert unit["hero"] == "召唤物" and unit["hero"] not in row["units"] and not unit["carry"]
                continue
            assert unit["portrait_url"] in pack.images
            assert all(icon["url"] in pack.images for icon in unit.get("item_icons", []))


def test_artwork_must_match_the_result_edition_name_and_actual_source(setup):
    from plugin.plugins.jcc_yui_companion.catalogue_art import illustrated_entries

    _, client, _, _ = setup
    pack = client.pack
    result = {"version": pack.season.version, "season": pack.season.name, "bundled": True}
    entry = {"name": "金克丝", "source_url": pack.season.urls["herourl"], "ability": ""}
    assert illustrated_entries([entry], result, client)[0]["image_url"] == pack.images[BASE + "101.png"]
    for changed in ({"version": "next"}, {"season": "other"}, {"bundled": False}):
        assert illustrated_entries([entry], {**result, **changed}, client) == [entry]
    pack.tables["herourl"]["104"] = {**pack.tables["herourl"]["101"], "picture": BASE + "missing.png"}
    assert illustrated_entries([entry], result, client) == [entry]
    assert "image_url" not in entry


def test_guide_form_keeps_the_matched_picture_and_rejects_another_name(setup):
    from plugin.plugins.jcc_yui_companion.match_roster import guide_cards

    _, client, _, _ = setup
    pack = client.pack
    pack.tables["herourl"]["102"]["name"] = "金克丝"
    client.pack = replace(pack, signatures={url: b"tile" for url in pack.images})
    guide = guide_cards({"age": 2, "guide_units": [
        {"name": "金克丝", "portrait_id": "102"}, {"name": "金克丝", "portrait_id": "103"}, {"name": "金克丝"},
    ]}, client, 2100)
    first, other, ambiguous = guide["members"]
    assert first["portrait_url"] == pack.images[BASE + "102.png"]
    assert "portrait_url" not in other and "portrait_url" not in ambiguous

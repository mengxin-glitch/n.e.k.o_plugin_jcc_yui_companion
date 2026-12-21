import asyncio
import hashlib
import http.client
import json
import time
import urllib.error
import urllib.parse
from dataclasses import replace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from plugin.plugins.jcc_yui_companion import YuiJccCompanion, bilibili
from plugin.plugins.jcc_yui_companion.catalogue import Season
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.lineups import board_positions, lineup_records
from plugin.plugins.jcc_yui_companion.matchup import clean_matchup
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel, lineup_progress

SEASON = Season("测试赛季", "19", "S20", "19.19.1", "", {"lineup": "https://example.invalid/lineups"})
LINEUP = {
    "name": "金克丝攻略", "lineup_id": "7", "units": ["金克丝", "布隆", "星守 薇恩"],
    "carries": [{"hero": "金克丝", "items": ["羊刀"]}],
}


def make_panel():
    session = CompanionSession(Mock())
    session.host.push_message.return_value = {"submitted": True}
    references = Mock()
    return session, references, TacticsPanel(session, references)


def test_home_previews_have_independent_search_state_and_follow_table_revisions():
    session, references, panel = make_panel()
    catalogue = references.catalogue
    season = replace(SEASON, urls={**SEASON.urls, "herourl": "heroes", "equipurl": "items"})
    catalogue.cached_season.return_value = season
    catalogue.season_status.return_value = {"version": season.version}
    revisions = {"lineup": 1, "herourl": 2, "equipurl": 3}
    catalogue.resource_status.side_effect = lambda key: {"status": "current", "revision": revisions[key]}
    catalogue.lookup = AsyncMock(return_value={
        "status": "ok", "version": season.version, "matches": [{"entries": [LINEUP]}],
    })
    panel.lineups = {"mode": "search", "entries": [], "query": "别的阵容", "version": season.version}

    async def check():
        await panel.refresh_previews()
        await panel.refresh_previews()
        assert catalogue.lookup.await_count == 1
        state = panel.state()
        assert state["preview_lineups"] == [LINEUP] and state["lineups"]["query"] == "别的阵容"
        token = state["explain_tokens"]["preview.7"]
        assert panel.explain("preview.7", token)["status"] == "submitted"
        assert "金克丝" in session.follow_up("recipient", time.monotonic())["next"]
        revisions["equipurl"] += 1
        assert not panel.state()["preview_lineups"]
        assert panel.explain("preview.7", token)["status"] == "updated"
        assert session.follow_up("recipient", time.monotonic())["status"] == "clarify"
        assert panel.pick_lineup("7")["status"] == "not_found"
        await panel.refresh_previews()
        assert catalogue.lookup.await_count == 2
        assert panel.pick_lineup("7")["status"] == "ok"
        assert panel.state()["target_lineup"]["lineup"] == LINEUP
        assert "lineup.7" in panel.state()["explain_tokens"]
        revisions["lineup"] += 1
        assert "lineup.7" not in panel.state()["explain_tokens"]
        catalogue.season_status.return_value = {"version": "20.1"}
        assert panel.state()["target_lineup"] is None
        assert panel.state()["lineups"]["status"] == "updated"
        assert not panel.state()["preview_lineups"] and not session.match_revision

    asyncio.run(check())


def test_preview_failure_is_throttled_and_does_not_block_manual_search():
    _, references, panel = make_panel()
    references.catalogue.cached_season.return_value = SEASON
    references.catalogue.lookup = AsyncMock(side_effect=[
        TimeoutError(), {"status": "ok", "matches": [{"entries": [LINEUP]}]},
    ])

    async def check():
        await panel.refresh_previews()
        await panel.refresh_previews()
        assert references.catalogue.lookup.await_count == 1
        assert not panel.state()["preview_lineups"]
        assert (await panel.load_lineups("search", "金克丝"))["status"] == "ok"

    asyncio.run(check())


def test_recap_is_bounded_and_never_mixes_advice_with_picks_or_other_matches():
    session, _, panel = make_panel()
    for step in range(1, 8):
        session.match.review.report(f"3-{step}", {"action": "保留金币", "spent": 0})
    session.match.review.selected_augments("3-2", ["玩家选择"])
    session.match.review.advice({"round": "3-2"}, {"priority": "augment_pick", "next": "教练建议"})
    assert panel.state()["recap"] == []
    asyncio.run(session.companion(action="reaction", outcome="match_win"))
    state = panel.state()
    assert len(state["recap"]) == 6 and not state["advice"]
    first = state["recap"][0]
    assert first["round"] == "3-2" and first["spent"] == 0
    assert first["picked"] == ["玩家选择"] and first["advice"] == ["教练建议"]
    session.require_match_confirmation()
    assert not panel.state()["recap"] and panel.state()["match_outcome"] is None
    asyncio.run(session.companion(action="new_match"))
    assert not panel.state()["recap"] and panel.state()["match_outcome"] is None


def test_guides_with_coordinates_get_a_board_and_unreadable_ones_do_not():
    one_based = board_positions([({"location": "1,1"}, {"hero": "甲"}), ({"location": "4,7"}, {"hero": "乙"})])
    assert [(unit["row"], unit["col"]) for unit in one_based] == [(0, 0), (3, 6)]
    zero_based = board_positions([({"position": [0, 3]}, {"hero": "甲"}), ({"location": "2-4"}, {"hero": "乙"})])
    assert [(unit["row"], unit["col"]) for unit in zero_based] == [(0, 3), (2, 4)]
    assert board_positions([({"location": "1,1"}, {"hero": "甲"}), ({}, {"hero": "乙"})]) == []
    assert board_positions([({"location": "0,9"}, {"hero": "甲"})]) == []
    assert board_positions([({"location": "1,1"}, {"hero": "甲"}), ({"location": "1,1"}, {"hero": "乙"})]) == []


def test_guide_pet_without_catalogue_entry_reserves_a_tile_but_cannot_be_bought():
    rows = {"1": {"detail": {"line_name": "测试", "hero_location": [
        {"hero_id": "100", "location": "1,1"}, {"hero_id": "999", "location": "1,2", "chess_type": "pet"},
        {"hero_id": "101", "location": "1,3", "chess_type": "pet"},
    ]}}}
    guide = lineup_records(rows, {"100": {"name": "安妮"}, "101": {"name": "魔像"}}, {}, SEASON)[0].result()
    assert guide["units"] == ["安妮"]
    assert [u["hero"] for u in guide["board"]] == ["安妮", "召唤物", "魔像"]
    assert guide["board"][1]["unlisted_pet"]


def test_large_guide_includes_the_thirteenth_position_and_its_items():
    heroes = {str(100 + n): {"name": f"弈子{n}"} for n in range(13)}
    positions = [
        {"hero_id": str(100 + n), "location": f"{1 + n // 7},{1 + n % 7}"}
        for n in range(13)
    ]
    positions[-1].update(location="4,7", equipment_id="1,2,3")
    rows = {"7": {"detail": {"line_name": "多形态阵容", "hero_location": positions}}}
    items = {str(n): {"name": f"装备{n}"} for n in (1, 2, 3)}
    guide = lineup_records(rows, heroes, items, SEASON)[0].result()
    assert len(guide["units"]) == len(guide["board"]) == 13
    last = guide["board"][-1]
    assert (last["row"], last["col"], last["hero"]) == (3, 6, "弈子12")
    assert last["items"] == ["装备1", "装备2", "装备3"]


def test_lineup_records_carry_board_positions_and_items():
    heroes = {"101": {"name": "金克丝"}, "102": {"name": "布隆"}}
    gear = {"1": {"name": "羊刀"}, "2": {"name": "狂徒"}}
    rows = {"7": {"detail": json.dumps({"line_name": "金克丝攻略", "hero_location": [
        {"hero_id": "101", "equipment_id": "1", "is_carry_hero": True, "location": "4,3"},
        {"hero_id": "102", "equipment_id": "2", "location": "1,4"},
    ]})}}
    record = lineup_records(rows, heroes, gear, SEASON)[0].result()
    assert record["board"] == [
        {"hero": "金克丝", "carry": True, "items": ["羊刀"], "row": 3, "col": 2},
        {"hero": "布隆", "carry": False, "items": ["狂徒"], "row": 0, "col": 3},
    ]


def test_lineup_board_uses_only_official_portrait_and_item_images():
    heroes = {
        "101": {"name": "金克丝", "picture": "https://game.gtimg.cn/images/lol/act/jkzlk/mode19s20/hero/jinx.png"},
    }
    gear = {
        "1": {"name": "羊刀", "picture": "https://game.gtimg.cn/images/lol/act/jkzlk/gamedata/equip/1.png"},
        "2": {"name": "无尽", "picture": "https://images.example.invalid/item.png"},
    }
    rows = {"7": {"detail": json.dumps({"line_name": "金克丝攻略", "hero_location": [
        {"hero_id": "101", "equipment_id": "1,2", "is_carry_hero": True, "location": "4,3"},
    ]})}}

    [record] = lineup_records(rows, heroes, gear, SEASON)

    assert record.facts["board"] == [{
        "hero": "金克丝",
        "carry": True,
        "items": ["羊刀", "无尽"],
        "portrait_url": heroes["101"]["picture"],
        "item_icons": [{"name": "羊刀", "url": gear["1"]["picture"]}],
        "row": 3,
        "col": 2,
    }]


def test_progress_matches_names_and_requires_the_named_form():
    facts = {"board": ({"name": "金克丝"}, {"name": "薇恩"}), "units": ("布隆",)}
    assert lineup_progress(LINEUP, facts) == {"have": ["金克丝", "布隆"], "missing": ["星守 薇恩"]}
    facts = {"board": ({"name": "薇恩", "form": "星守"},)}
    assert lineup_progress(LINEUP, facts)["have"] == ["星守 薇恩"]
    assert lineup_progress(LINEUP, {}) is None


def test_target_progress_and_question_use_the_season_aliases():
    session, references, panel = make_panel()
    references.catalogue.cached_season.return_value = SEASON
    lineup = {**LINEUP, "units": ["厄运小姐", "蕾欧娜", "凯尔", "崔斯特", "星守 薇恩"]}
    panel.lineups = {"mode": "browse", "entries": [lineup]}
    panel.pick_lineup("7")
    session.match.update({
        "board": ({"name": "女枪"}, {"name": "薇恩"}),
        "bench": ({"name": "日女"},),
        "units": ("天使",),
        "pairs": ("卡牌",),
    }, "player", time.monotonic())

    assert panel.state()["target_lineup"]["progress"] == {
        "have": ["厄运小姐", "蕾欧娜", "凯尔", "崔斯特"], "missing": ["星守 薇恩"],
    }
    assert panel.ask_about_lineup("7")["status"] == "ok"
    question = session.host.push_message.call_args.kwargs["parts"][0]["text"]
    assert "已有：厄运小姐、蕾欧娜、凯尔、崔斯特；还缺：星守 薇恩" in question
    references.catalogue.cached_season.return_value = None
    assert panel.state()["target_lineup"]["progress"]["have"] == []


@pytest.mark.parametrize("action", ["start", "watch"])
def test_lobby_selection_survives_start_but_not_an_explicit_new_match(action, monkeypatch):
    session, _, panel = make_panel()
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    panel.lineups = {"mode": "browse", "entries": [LINEUP]}
    assert panel.pick_lineup("7")["status"] == "ok"
    before = session.match_generation
    asyncio.run(session.companion(action=action, from_panel=True))
    assert session.match_generation > before
    assert panel.state()["target_lineup"]["lineup"] == LINEUP
    asyncio.run(session.companion(action="new_match"))
    assert panel.state()["target_lineup"] is None


def test_existing_match_in_idle_mode_cannot_be_mistaken_for_a_lobby_plan():
    session, _, panel = make_panel()
    panel.lineups = {"mode": "browse", "entries": [LINEUP]}
    session.match.update({"round": "4-2", "health": 13}, "player", time.monotonic())
    panel.pick_lineup("7")
    asyncio.run(session.companion(action="start"))
    assert not panel.state()["target_lineup"] and not panel.state()["facts"]


def test_new_facts_before_the_first_panel_refresh_cannot_restore_a_previous_target():
    session, _, panel = make_panel()
    panel.lineups = {"mode": "browse", "entries": [LINEUP]}
    panel.pick_lineup("7")
    asyncio.run(session.companion(action="new_match"))
    session.match.update({"round": "1-2", "board": ({"name": "布隆"},)}, "player", time.monotonic())
    assert panel.state()["target_lineup"] is None


def test_resuming_without_recent_facts_keeps_the_target():
    session, _, panel = make_panel()
    panel.lineups = {"mode": "browse", "entries": [LINEUP]}
    panel.pick_lineup("7")
    session.require_match_confirmation()
    assert panel.state()["target_lineup"] is None
    asyncio.run(session.companion(action="resume_match"))
    assert panel.state()["target_lineup"] == {"lineup": LINEUP, "progress": None}


def test_old_fit_actions_cannot_reapply_or_ask_about_a_hidden_recommendation():
    session, references, panel = make_panel()
    references.catalogue.lookup = AsyncMock(return_value={"status": "ok", "options": [LINEUP]})
    session.match.update({"board": ({"name": "金克丝"},)}, "player", time.monotonic())
    assert asyncio.run(panel.load_lineups("fit"))["status"] == "ok"
    assert panel.pick_lineup("7")["status"] == "ok"
    asyncio.run(session.companion(action="new_match"))
    assert panel.ask_about_lineup("7")["status"] == "not_found"
    session.host.push_message.assert_not_called()
    assert panel.pick_lineup("7")["status"] == "not_found"
    assert panel.state()["target_lineup"] is None


def test_lineup_search_pick_ask_and_new_match_clears_the_target():
    session, references, panel = make_panel()
    references.catalogue.lookup = AsyncMock(return_value={
        "status": "ok", "season": "测试赛季", "version": "1.0", "matches": [{"query": "金克丝", "entries": [LINEUP]}],
    })

    async def check():
        assert await panel.load_lineups("search", "") == {"status": "query_required"}
        assert (await panel.load_lineups("search", "  金克丝 "))["status"] == "ok"
        assert references.catalogue.lookup.await_args.args == ("lineup", ["金克丝"])
        assert panel.state()["lineups"]["query"] == "金克丝"

        await session.companion(action="start")
        assert panel.pick_lineup("missing")["status"] == "not_found"
        assert panel.pick_lineup("7") == {"status": "ok", "name": "金克丝攻略"}
        session.match.update({"board": ({"name": "金克丝"},)}, "player", time.monotonic())
        target = panel.state()["target_lineup"]
        assert target["lineup"]["lineup_id"] == "7"
        assert target["progress"] == {"have": ["金克丝"], "missing": ["布隆", "星守 薇恩"]}

        assert panel.ask_about_lineup("7", "现在该转吗？")["status"] == "ok"
        text = session.host.push_message.call_args.kwargs["parts"][0]["text"]
        assert "金克丝攻略" in text and "还缺：布隆、星守 薇恩" in text and "现在该转吗？" in text
        assert panel.state()["lineup_question"]["submitted"] is True

        session.host.push_message.side_effect = RuntimeError
        assert panel.ask_about_lineup("7")["status"] == "not_submitted"
        assert panel.state()["lineup_question"]["submitted"] is False
        session.host.push_message.side_effect = None

        with session.lock:
            session.require_match_confirmation()
        assert panel.state()["target_lineup"] is None
        await session.companion(action="resume_match")
        assert panel.state()["target_lineup"]["lineup"]["lineup_id"] == "7"

        await session.companion(action="new_match")
        assert panel.state()["target_lineup"] is None

    asyncio.run(check())


def test_legacy_matchup_action_does_not_expose_placeholder_data():
    session, _, panel = make_panel()

    async def check():
        assert await panel.load_matchup() == {
            "status": "needs_opponent",
            "message": "请在对位面板填写侦察到的对手弈子，再运行对位分析。",
        }
        assert "matchup" not in panel.state()
        with session.lock:
            session.require_match_confirmation()
        assert (await panel.load_matchup())["status"] == "match_confirmation"

    asyncio.run(check())


def test_matchup_placeholder_contract_is_explicit():
    cleaned = clean_matchup({
        "status": "placeholder",
        "message": "示例数据只用于预览布局。",
        "streak": {"kind": "win", "count": 3},
    })
    assert cleaned["status"] == "placeholder"
    assert cleaned["placeholder"] is True
    assert cleaned["streak"] == {"kind": "win", "count": 3}


def test_matchup_cleans_streak_carousel_needs_and_unit_stats():
    cleaned = clean_matchup({
        "status": "ok",
        "streak": {"kind": "loss", "count": 4, "source": "识图"},
        "carousel": [{"hero": "金克丝", "item": "弓", "score": 120}, {"item": "无名"}],
        "needs": [{"kind": "odd", "label": "补前排", "priority": 90}],
        "units": [{"hero": "金克丝", "star": 5, "stats": {"攻击力": 60, "攻速": 0.7512, "坏": True, "法力": "0/60"}}],
    })
    assert cleaned["streak"] == {"kind": "loss", "count": 4, "source": "识图"}
    assert cleaned["carousel"] == [{"hero": "金克丝", "item": "弓", "score": 100}]
    assert cleaned["needs"] == [{"kind": "unit", "label": "补前排", "priority": 90}]
    assert cleaned["units"] == [{"hero": "金克丝", "stats": {"攻击力": 60, "攻速": 0.75, "法力": "0/60"}}]
    assert "streak" not in clean_matchup({"status": "ok", "streak": {"kind": "win", "count": True}})
    assert clean_matchup("bad") == {"status": "unavailable"}


def test_wbi_signature_matches_the_published_algorithm():
    key = bilibili.mixin_key(
        "https://i0.hdslb.com/bfs/wbi/7cd084941338484aae1ad9425b84077c.png",
        "https://i0.hdslb.com/bfs/wbi/4932caff0ff746eab6f01bf08b70ac45.png",
    )
    assert key == "ea1db124af3c7062474693fa704f4ff8"
    query = bilibili.sign({"foo": "114", "bar": "514", "zab": 1919810}, key, 1702204169)
    assert query == "bar=514&foo=114&wts=1702204169&zab=1919810&w_rid=8f6f2b5b3d485fe1886cec6a0be8c5d4"
    unsigned, w_rid = query.rsplit("&w_rid=", 1)
    assert hashlib.md5((unsigned + key).encode()).hexdigest() == w_rid


def make_search(search_payload):
    calls = []

    def fetch(url, cookie=""):
        calls.append((url, cookie))
        if url == bilibili.NAV_URL:
            return {"code": -101, "data": {"wbi_img": {
                "img_url": "https://i0.hdslb.com/bfs/wbi/7cd084941338484aae1ad9425b84077c.png",
                "sub_url": "https://i0.hdslb.com/bfs/wbi/4932caff0ff746eab6f01bf08b70ac45.png",
            }}}
        if url == bilibili.SPI_URL:
            return {"code": 0, "data": {"b_3": "ABCDEF12-3456-7890", "b_4": "x"}}
        if isinstance(search_payload, Exception):
            raise search_payload
        return search_payload

    return bilibili.BilibiliSearch(fetch=fetch), calls


def test_video_search_signs_requests_cleans_results_and_caches():
    payload = {"code": 0, "data": {"result": [
        {"type": "video", "bvid": "BV1xx411c7mD", "title": "<em class=\"keyword\">金铲铲</em> 金克丝 &amp; 上分",
         "author": "UP", "play": 1200, "duration": "12:34", "pubdate": 1700000000, "description": "  讲解  "},
        {"type": "video", "bvid": "not-a-bvid", "title": "坏数据"},
        {"type": "ad", "bvid": "BV1xx411c7mE", "title": "广告"},
    ]}}
    search, calls = make_search(payload)

    async def check():
        assert await search.search("  ") == {"status": "query_required"}
        result = await search.search("金克丝 阵容")
        assert result["status"] == "ok" and result["keyword"] == "金铲铲 金克丝 阵容"
        assert result["search_url"] == bilibili.SEARCH_PAGE + urllib.parse.quote("金铲铲 金克丝 阵容")
        [video] = result["videos"]
        assert video["title"] == "金铲铲 金克丝 & 上分"
        assert video["url"] == "https://www.bilibili.com/video/BV1xx411c7mD"
        assert video["plays"] == 1200 and video["description"] == "讲解"
        search_url, cookie = calls[-1]
        assert search_url.startswith(bilibili.SEARCH_URL + "?") and "w_rid=" in search_url
        assert cookie == "buvid3=ABCDEF12-3456-7890"
        count = len(calls)
        assert (await search.search("金克丝 阵容"))["videos"] == [video]
        assert len(calls) == count

    asyncio.run(check())


def test_video_search_falls_back_to_the_search_page():
    search, _ = make_search({"code": -412, "message": "blocked"})

    async def check():
        result = await search.search("金铲铲 羊刀")
        assert result == {
            "keyword": "金铲铲 羊刀", "search_url": bilibili.search_page("金铲铲 羊刀"),
            "status": "unavailable", "videos": [],
        }

    asyncio.run(check())


def test_video_search_shares_queries_and_retries_after_a_short_failure_cache():
    search, calls = make_search(http.client.IncompleteRead(b"partial"))
    now = 100.0
    search.clock = lambda: now

    async def check():
        nonlocal now
        first, other = await asyncio.gather(search.search("羊刀"), search.search(" 金铲铲 羊刀 "))
        assert first == other and first["status"] == "unavailable"
        assert len(calls) == 3 and not search._pending
        now += 44
        assert (await search.search("羊刀"))["status"] == "unavailable"
        assert len(calls) == 3
        now += 2
        assert (await search.search("羊刀"))["status"] == "unavailable"
        assert len(calls) > 3

    asyncio.run(check())


def test_video_api_requests_reject_cross_domain_redirects():
    redirect = urllib.error.HTTPError(
        bilibili.NAV_URL, 302, "redirect", {}, None,
    )
    opener = Mock()
    opener.open.side_effect = redirect
    with patch("plugin.plugins.jcc_yui_companion.bilibili.urllib.request.build_opener") as build_opener:
        build_opener.return_value = opener
        with pytest.raises(bilibili.SearchUnavailable, match="network"):
            bilibili.fetch_json("https://api.bilibili.com/x/web-interface/nav")

    (handler,) = build_opener.call_args.args
    assert isinstance(handler, bilibili.RejectRedirects)
    assert handler.redirect_request(None, None, 302, "Found", {}, "https://elsewhere.example") is None
    opener.open.assert_called_once()


def test_panel_video_search_keeps_only_the_latest_result():
    _, _, panel = make_panel()
    panel.video_search = Mock()
    panel.video_search.search = AsyncMock(return_value={"status": "ok", "keyword": "金铲铲 x", "videos": [{"url": "u"}]})

    async def check():
        assert await panel.search_videos("x") == {"status": "ok", "count": 1}
        assert panel.state()["videos"]["keyword"] == "金铲铲 x"

    asyncio.run(check())


def test_new_entries_reject_missing_input():
    plugin = Mock()
    plugin.tactics.search_videos = AsyncMock()
    plugin.tactics.load_lineups = AsyncMock(return_value={"status": "query_required"})
    plugin.tactics.pick_lineup.return_value = {"status": "not_found"}
    plugin.tactics.ask_about_lineup.return_value = {"status": "not_found"}

    async def check():
        for call in (
            YuiJccCompanion.tactics_lineups(plugin, mode="search"),
            YuiJccCompanion.tactics_lineups(plugin, mode="other"),
            YuiJccCompanion.tactics_pick_lineup(plugin, lineup_id="x"),
            YuiJccCompanion.tactics_ask_lineup(plugin),
            YuiJccCompanion.tactics_videos(plugin, query=" "),
        ):
            with pytest.raises(Exception):
                (await call).unwrap()
        plugin.tactics.search_videos.assert_not_awaited()

    asyncio.run(check())

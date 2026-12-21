import asyncio
import io
import threading
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from PIL import Image, ImageDraw
from plugin.plugins.jcc_yui_companion import YuiJccCompanion, board_icons, local_board, observation
from plugin.plugins.jcc_yui_companion.board_ocr import BoardOCR, Label, labels, parse_board
from plugin.plugins.jcc_yui_companion.capture import Frame, Window
from plugin.plugins.jcc_yui_companion.catalogue import Season
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession, ScreenObservation
from plugin.plugins.jcc_yui_companion.local_board import BoardReading, LocalBoardReader, supplement
from plugin.plugins.jcc_yui_companion.look_feedback import LookStatus
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.tactical_dialogue import analysis_decision
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel
from plugin.plugins.jcc_yui_companion.tool_registration import register_tools

BOARD = Window(5, 19)
FRAME = Frame(b"fixture", bytes([80] * 336), BOARD)
HEROES = {str(101 + i): {"name": name, "showHeroTag": 1, "heroType": 0, "price": 2}
          for i, name in enumerate(("金克丝", "扎克", "安妮"))}
EQUIPMENT = {"1": {"name": "反曲之弓", "type": "基础装备"}}


def text(value, x, y, confidence=0.99):
    return Label(value, confidence, x, y, x + 36, y + 20)


def test_local_board_rejects_timer_streak_and_opponent_hp_keeps_duplicates_and_season_names():
    image = Image.new("RGB", (1280, 720), "#102339")
    ImageDraw.Draw(image).ellipse((576, 554, 594, 571), fill="#ffdc52")
    boxes = [
        text("3-2", 604, 15), text("10", 744, 20), text("54", 600, 553), text("1", 707, 553),
        text("我", 1010, 217), text("67", 1190, 217), text("22", 1190, 300), text("玩家昵称", 1010, 300),
        text("金克丝", 215, 673), text("安妮", 416, 674), text("金克丝", 615, 672),
        text("过季弈子", 750, 673), text("反曲之弓", 31, 185, 0.89), text("装备方案", 650, 320),
    ]
    assert parse_board(image, boxes, HEROES, EQUIPMENT) == {
        "round": "3-2", "gold": 54, "health": 67, "shop": ["金克丝", "安妮", "金克丝"], "equipment": ["反曲之弓"],
    }
    assert parse_board(image, boxes + [text("阵容详情", 41, 40)], HEROES, EQUIPMENT) == {}


def test_conflicting_values_and_ambiguous_health_are_omitted():
    image = Image.new("RGB", (1280, 720))
    boxes = [text("4-2", 606, 14), text("金币33", 600, 570), text("金币34", 660, 570), text("我方血量0", 1090, 203),
             text("100", 1142, 298), text("金克丝", 200, 673, 0.81)]
    assert parse_board(image, boxes, HEROES, EQUIPMENT) == {"round": "4-2"}
    assert not parse_board(image, boxes + [text("4-3", 703, 10)], HEROES, EQUIPMENT)
    assert not parse_board(image, [text("10", 640, 15), text("67", 1192, 216)], HEROES, EQUIPMENT)
    points = [[100, 15], [144, 15], [144, 34], [100, 34]]
    parsed = labels([(points, "３ - ２", 0.98), (points, "99", 0.2)], 1280, 720)
    assert len(parsed) == 1 and parsed[0].text == "3-2"


def test_only_missing_shop_round_gets_one_header_read():
    def detected(value, x, y, score=0.99):
        return ([[x, y], [x + 48, y], [x + 48, y + 22], [x, y + 22]], value, score)

    with Image.new("RGB", (1280, 720)) as image, io.BytesIO() as buf:
        image.save(buf, "PNG")
        data = buf.getvalue()
    shop = [detected("金币40", 610, 562), detected("金克丝", 210, 674), detected("安妮", 420, 674)]
    stage = detected("4-1", 380, 20)
    other = detected("4-2", 533, 20)
    reader = BoardOCR()

    def read(frame, crop=None):
        replies = [(frame, None)]
        if crop is not None:
            replies.append((crop, None))
        reader.engine = Mock(side_effect=replies, text_rec=None)
        result = reader.read(data, HEROES, {}, {})
        assert reader.engine.call_count == len(replies)
        return result.get("round")

    assert read(shop, [stage]) == "4-1"
    assert read(shop, [stage, other]) is None
    assert read(shop, [detected("4-1", 380, 20, 0.91)]) is None
    assert read(shop + [stage]) == "4-1"
    assert read(shop + [stage, other]) is None
    assert read(shop + [detected("4-2", 630, 20, 0.89)]) is None
    assert read(shop + [detected("阵容详情", 44, 42)]) is None
    assert read(shop[:1]) is None
    three = [*shop[1:], detected("扎克", 630, 674)]
    assert read(three, [detected("阶段：4−1", 380, 20)]) == "4-1"
    assert read(three, [stage, other]) is None
    assert read(three + [detected("推荐阵容", 60, 36)]) is None
    with Image.new("RGB", (960, 540)) as small:
        reader.engine = Mock(return_value=([stage], None))
        assert reader._missing_round(small, []) == "4-1"
        reader.engine.assert_called_once()
        assert reader.engine.call_args.args[0].height >= 120


def test_shop_prices_and_streak_never_replace_the_pc_coin_counter():
    with Image.new("RGB", (1600, 900), "#151820") as image:
        draw = ImageDraw.Draw(image)
        for x, y in ((348, 859), (964, 865), (945, 728)):
            draw.ellipse((x - 24, y + 1, x - 6, y + 18), fill="#efbb2b")
        boxes = [text("6-1", 640, 38), text("2", 348, 859), text("2", 964, 865), text("11", 945, 728)]
        assert parse_board(image, boxes, {}, {}) == {"round": "6-1"}
        draw.ellipse((842, 735, 855, 746), fill="#ffda55")
        assert parse_board(image, boxes + [text("50", 860, 730)], {}, {}) == {"round": "6-1", "gold": 50}


def test_room_controls_are_distinct_from_board_counters():
    with Image.new("RGB", (1280, 720)) as image:
        navigation = [text("大厅", 85, 18), text("商城", 369, 18), text("藏品", 543, 18)]
        start = text("开始游戏", 1124, 667)
        counters = [text("3-2", 604, 15), text("金币50", 600, 570)]
        assert parse_board(image, navigation + [start] + counters, {}, {}) == {"lobby": True}
        assert parse_board(image, navigation + [text("本局自动接受匹配", 1105, 633)], {}, {}) == {"lobby": True}
        for extras in (navigation, [start], [text("大厅", 85, 18), start],
                       navigation + [text("开始游戏", 800, 333)]):
            assert parse_board(image, extras + counters, {}, {}) == {"round": "3-2", "gold": 50}


def test_lobby_skips_automatic_upload_then_reads_next_board(board, monkeypatch):
    reader, session = board.reader, board.session
    host = session.host
    host.ctx.images.upload = AsyncMock(return_value={"type": "image", "url": "/mock"})
    host.push_message.return_value = {"submitted": True}
    reader.ocr.read = Mock(side_effect=[{"lobby": True}, {"round": "1-2", "gold": 3}])
    monkeypatch.setattr(observation, "check_launch_invitation", AsyncMock())
    monkeypatch.setattr(observation, "read_shared_board", AsyncMock(return_value=None))
    monkeypatch.setattr(observation, "capture_game", lambda path, scope: FRAME)
    monkeypatch.setattr(observation, "is_current_board_window", lambda *_: True)
    observer = observation.BoardObservation(host, session)

    async def check():
        await observer.observe_board()
        await reader.task
        assert reader.view(time.monotonic()) == {"status": "lobby"}
        assert not reader.matching(FRAME.fingerprint, time.monotonic())
        assert session.screen_observation is None
        session.next_watch = 0
        await observer.observe_board()
        assert session.next_watch == reader.next_scan
        reader.ocr.read.assert_called_once()
        host.ctx.images.upload.assert_not_awaited()
        host.push_message.assert_not_called()
        session.next_watch = reader.next_scan = 0
        await observer.observe_board()
        await reader.task
        host.ctx.images.upload.assert_awaited_once()
        assert reader.view(time.monotonic())["round"] == "1-2"
        assert not session.match.view(time.monotonic())[0]
        await reader.close()

    asyncio.run(check())


def test_model_lobby_keeps_panel_and_next_local_scan_in_sync(board, monkeypatch):
    reader, session = board.reader, board.session
    now = time.monotonic()
    session.screen_observation = ScreenObservation("room", now, fingerprint=FRAME.fingerprint)
    session.next_watch = now + session.watch_interval
    reader.reading = BoardReading({"gold": 22}, now - 1, FRAME.fingerprint, reader._context(), "")
    monkeypatch.setattr(local_board, "capture_game", lambda path, scope: FRAME)
    reader.ocr.read = Mock(return_value={"round": "1-2", "gold": 3})

    async def check():
        result = await board.coach.coach(
            source="screen", observation_id="room", screen_context={"view": "lobby"},
        )
        assert result["status"] == "lobby"
        assert reader.view(time.monotonic()) == {"status": "lobby"}
        assert board.panel.state()["local_board"] == {"status": "lobby"}
        assert session.next_watch <= time.monotonic() + local_board.SCAN_INTERVAL
        assert not reader.matching(FRAME.fingerprint, time.monotonic())
        reader.next_scan = 0
        await reader.schedule()
        assert reader.view(time.monotonic())["round"] == "1-2"
        assert not session.match.view(time.monotonic())[0]
        await reader.close()

    asyncio.run(check())


def test_model_lobby_cannot_erase_same_frame_board_evidence(board):
    reader, session = board.reader, board.session
    now = time.monotonic()
    session.screen_observation = ScreenObservation("board", now, fingerprint=FRAME.fingerprint)
    values = {"round": "3-2", "gold": 56, "item_bar": ["反曲之弓", "无用大棒"]}
    reader.reading = BoardReading(values, now, FRAME.fingerprint, reader._context(), "")
    result = asyncio.run(board.coach.coach(
        source="screen", observation_id="board", screen_context={"view": "lobby"},
    ))
    assert result["status"] == "view_required"
    assert reader.view(time.monotonic())["round"] == "3-2"
    assert session.screen_observation.screen is None
    assert not session.match.view(now)[0]


@pytest.mark.parametrize("age", [1, 15])
def test_delayed_lobby_answer_cannot_replace_a_newer_board_or_extend_its_lifetime(board, age):
    reader, session = board.reader, board.session
    now = time.monotonic()
    session.screen_observation = ScreenObservation("old-room", now - age, fingerprint=FRAME.fingerprint)
    reader.reading = BoardReading({"round": "1-2", "gold": 3}, now, FRAME.fingerprint, reader._context(), "")
    asyncio.run(board.coach.coach(
        source="screen", observation_id="old-room", screen_context={"view": "lobby"},
    ))
    assert reader.view(now)["round"] == "1-2"
    reader.clear()
    reader.confirm_lobby(now - age, now)
    assert reader.view(now)["status"] == ("lobby" if age == 1 else "waiting")
    assert reader.view(now + local_board.READING_TTL)["status"] == "waiting"


def test_automatic_scan_keeps_the_same_frame_when_ocr_takes_two_seconds(board, monkeypatch):
    reader, session = board.reader, board.session
    host = session.host
    host.ctx.images.upload = AsyncMock(return_value={"type": "image", "url": "/mock"})
    host.push_message.return_value = {"submitted": True}
    monkeypatch.setattr(observation, "check_launch_invitation", AsyncMock())
    monkeypatch.setattr(observation, "read_shared_board", AsyncMock(return_value=None))
    monkeypatch.setattr(observation, "capture_game", lambda path, scope: FRAME)
    monkeypatch.setattr(observation, "is_current_board_window", lambda *_: True)
    reader.ocr.read = Mock(return_value={"round": "3-2", "item_bar": ["反曲之弓"], "worn_groups": [
        {"x": 36, "y": 47, "equipment": ["羊刀"]},
        {"x": 62, "y": 37, "equipment": ["狂徒"], "crowded": True},
    ]})
    read = reader._run

    async def scan(*args):
        await asyncio.sleep(2)
        await read(*args)

    monkeypatch.setattr(reader, "_run", scan)
    plugin = SimpleNamespace(session=session, observation=observation.BoardObservation(host, session))
    asyncio.run(YuiJccCompanion.observe_board(plugin))
    host.ctx.images.upload.assert_awaited_once()
    assert session.screen_observation.observed_at == reader.reading.observed_at
    assert session.screen_observation.fingerprint == reader.reading.fingerprint
    text = host.push_message.call_args.kwargs["parts"][0]["text"]
    assert "(36,47)" in text and "(62,37)" not in text
    stamp = reader.reading.observed_at
    later = ScreenObservation("later", stamp + 1, fingerprint=FRAME.fingerprint)
    assert not reader.wearer_positions(later, stamp + 1)
    assert not reader.wearer_positions(session.screen_observation, stamp + local_board.MATCH_TTL + .1)


@pytest.mark.parametrize("action", ["quiet", "request", "timeout"])
def test_automatic_lobby_check_yields_to_new_actions_and_slow_ocr(board, monkeypatch, action):
    reader, session = board.reader, board.session
    host = session.host
    host.ctx.images.upload = AsyncMock(return_value={"type": "image", "url": "/mock"})
    host.push_message.return_value = {"submitted": True}
    monkeypatch.setattr(observation, "check_launch_invitation", AsyncMock())
    monkeypatch.setattr(observation, "read_shared_board", AsyncMock(return_value=None))
    monkeypatch.setattr(observation, "capture_game", lambda path, scope: FRAME)
    monkeypatch.setattr(observation, "is_current_board_window", lambda *_: True)
    observer = observation.BoardObservation(host, session)
    started, release = asyncio.Event(), asyncio.Event()

    async def slow(*args):
        started.set()
        await release.wait()

    monkeypatch.setattr(reader, "_run", slow)
    if action == "timeout":
        monkeypatch.setattr(observation, "LOBBY_CHECK_SECONDS", 0.01)

    async def check():
        task = asyncio.create_task(observer.observe_board())
        await asyncio.wait_for(started.wait(), 1)
        if action == "timeout":
            await asyncio.wait_for(task, 1)
            host.ctx.images.upload.assert_not_awaited()
            assert not reader.task.done()
            await observer.observe_board()
            host.ctx.images.upload.assert_not_awaited()
        else:
            await session.companion(action="quiet" if action == "quiet" else "look", from_panel=True)
        release.set()
        await task
        await reader.task
        host.ctx.images.upload.assert_not_awaited()
        if action == "timeout":
            await observer.observe_board()
            host.ctx.images.upload.assert_awaited_once()
        if action == "request":
            await observer.observe_board()
            host.ctx.images.upload.assert_awaited_once()
            assert session.screen_observation.requested
        await reader.close()

    asyncio.run(check())


def test_equipment_icons_match_locally_and_reject_close_ties():
    pytest.importorskip("numpy")
    with Image.new("RGB", (24, 24), "#185572") as icon, io.BytesIO() as buf:
        icon.paste("#fde800", (1, 1, 11, 12))
        icon.paste("#cf1167", (11, 11, 23, 23))
        icon.save(buf, "PNG")
        signature = board_icons.icon_signature(buf.getvalue())
        board = Image.new("RGB", (1280, 720), "#151821")
        board.paste(icon, (168, 220))
    assert board_icons.visible_icons(board, {"反曲之弓": signature}) == ["反曲之弓"]
    assert not board_icons.visible_icons(board, {"甲": signature, "乙": signature})


def test_pc_item_bar_survives_missing_numbers_and_preserves_separate_slots():
    pytest.importorskip("numpy")
    with Image.new("RGB", (28, 28), "#1b2358") as icon, io.BytesIO() as buf:
        icon.paste("#4adbea", (0, 0, 14, 15))
        icon.paste("#b9174c", (14, 14, 28, 28))
        icon.save(buf, "PNG")
        signature = board_icons.icon_signature(buf.getvalue())
        with Image.new("RGB", (1280, 720), "#1e1f27") as image, io.BytesIO() as frame:
            image.paste(icon, (20, 421))
            image.paste(icon, (20, 385))
            image.paste(icon, (344, 122))
            image.save(frame, "JPEG", quality=84)
            payload = frame.getvalue()
    reader = BoardOCR()
    reader.engine = Mock(return_value=([], None))
    icons = {"反曲之弓": signature}
    result = reader.read(payload, {}, EQUIPMENT, icons)
    assert result["item_bar"] == ["反曲之弓", "反曲之弓"]
    assert not ({"items", "components", "gold", "round"} & result.keys())
    assert reader.read(payload, {}, EQUIPMENT, {**icons, "相似装备": signature}) == {}
    reader.engine.return_value = ([([[64, 4], [161, 4], [161, 23], [64, 23]], "阵容推荐", 0.99)], None)
    assert reader.read(payload, {}, EQUIPMENT, icons) == {"reference": True}


def test_timer_finishes_local_work_before_host_closes_its_loop(board, monkeypatch):
    reader, session = board.reader, board.session
    session.next_watch = session.next_shared_check = time.monotonic() + 40
    monkeypatch.setattr(observation, "check_launch_invitation", AsyncMock())
    monkeypatch.setattr(local_board, "capture_game", Mock(return_value=FRAME))
    reader.ocr.read = Mock(return_value={"round": "3-2", "item_bar": ["反曲之弓"]})
    plugin = SimpleNamespace(session=session, observation=observation.BoardObservation(session.host, session))
    # Each host timer tick uses its own asyncio.run, including its task cancellation phase.
    asyncio.run(YuiJccCompanion.observe_board(plugin))
    assert reader.task.done() and not reader.task.cancelled()
    assert reader.view(time.monotonic())["item_bar"] == ["反曲之弓"]
    assert not session.match.view(time.monotonic())[0]
    session.host.ctx.images.upload.assert_not_called()
    session.host.push_message.assert_not_called()


def test_late_unknown_perspective_does_not_freeze_local_scans_forever(board, monkeypatch):
    reader, session = board.reader, board.session
    now = time.monotonic()
    session.screen_observation = ScreenObservation("old", now - 80, local_read_blocked=True)
    monkeypatch.setattr(local_board, "capture_game", Mock(return_value=FRAME))
    reader.ocr.read = Mock(return_value={"round": "3-2", "item_bar": ["反曲之弓"]})

    async def check():
        await reader.schedule()
        assert reader.view(time.monotonic())["item_bar"] == ["反曲之弓"]
        assert not session.match.view(time.monotonic())[0]
        await reader.close()

    asyncio.run(check())


def test_icon_refresh_retries_missing_templates_and_stops_after_watching(board, monkeypatch):
    reader = board.reader
    base = "https://game.gtimg.cn/images/lol/act/jkzlk/"
    rows = {"1": {"type": "基础装备", "picture": base + "a.png", "name": "反曲之弓"},
            "2": {"type": "基础装备", "picture": base + "b.png", "name": "无用大棒"}}
    monkeypatch.setattr(reader.catalogue, "cached_season", lambda: Season("测试", "19", "S20", "current", "", {}))
    monkeypatch.setattr(reader.catalogue, "cached_rows", lambda _: rows)

    async def download(remaining, active):
        assert active()
        if "1" in remaining:
            return {"反曲之弓": b"bow"}
        assert set(remaining) == {"2"}
        return {"无用大棒": b"rod"}

    load = AsyncMock(side_effect=download)
    monkeypatch.setattr(local_board, "load_icons", load)
    asyncio.run(reader.refresh_icons())
    assert reader.icons == {"反曲之弓": b"bow"}
    reader.next_icon_retry = 0
    asyncio.run(reader.refresh_icons())
    asyncio.run(reader.refresh_icons())
    assert reader.icons == {"反曲之弓": b"bow", "无用大棒": b"rod"}
    board.session.set_mode("quiet")
    reader.next_icon_retry = 0
    asyncio.run(reader.refresh_icons())
    assert load.await_count == 2


@pytest.mark.parametrize("age", [1, 20])
def test_wrong_frame_never_confirms_gear_or_replays_the_old_question(board, age):
    reader, session = board.reader, board.session
    now = time.monotonic()
    session.screen_observation = ScreenObservation("current", now, fingerprint=FRAME.fingerprint)
    values = {"round": "3-2", "item_bar": ["反曲之弓", "反曲之弓"], "equipment": ["无尽之刃"]}
    reader.reading = BoardReading(values, now - age, FRAME.fingerprint, reader._context(), "")
    response = asyncio.run(board.coach.coach(
        source="screen", focus="equipment", observation_id="wrong", screen_context={"view": "own_board", "evidence": "自身"},
        snapshot={"items": ["鬼索的狂暴之刃"], "gold": 81},
    ))
    assert response["status"] == "expired" and response["observation_issue"] == "wrong_id"
    assert "鬼索" not in str(response) and "无尽" not in str(response)
    assert "answer_guide" in response and "observation_id" not in response["message"]
    if age == 1:
        assert response["local_board"]["item_bar"] == values["item_bar"]
    else:
        assert "local_board" not in response and "反曲之弓" not in str(response)
    assert session.match.view(now)[0] == {} and not session.pending_look
    session.host.push_message.assert_not_called()


@pytest.mark.parametrize("components", [["反曲之弓", "反曲之弓"], ["无用大棒"], []])
def test_screen_gear_disagreement_cannot_generate_false_inventory_or_a_craft_tip(board, components):
    reader, session = board.reader, board.session
    now = time.monotonic()
    session.screen_observation = ScreenObservation("current", now, fingerprint=FRAME.fingerprint)
    reader.reading = BoardReading({"item_bar": ["反曲之弓"]}, now, FRAME.fingerprint, reader._context(), "")
    result = asyncio.run(board.coach.coach(
        source="screen", observation_id="current", focus="equipment", screen_context={"view": "own_board", "evidence": "自身"},
        snapshot={"components": components, "round": "3-2"},
    ))
    assert result["rules"]["priority"] == "equipment_clarify"
    assert result["item_bar"] == ["反曲之弓"]
    assert "components" not in session.match.view(time.monotonic())[0]
    assert "official_equipment" not in result and not session.pending_tip


@pytest.mark.parametrize("reading", ["busy", "late", "different", "expired"])
def test_missing_or_slow_scan_never_turns_a_guessed_inventory_into_a_craft(board, reading):
    reader, session = board.reader, board.session
    now = time.monotonic()
    captured = now - (5 if reading == "late" else 15 if reading == "expired" else 1)
    session.match.update({"items": ("无尽之刃",), "components": ("无用大棒",)}, "screen", captured - 5)
    session.screen_observation = ScreenObservation("current", captured, requested=True, fingerprint=FRAME.fingerprint)
    if reading != "busy":
        timestamp = captured - 0.2 if reading == "different" else captured
        values = {"round": "3-2", "gold": 56, "item_bar": ["反曲之弓"]}
        reader.reading = BoardReading(values, timestamp, FRAME.fingerprint, reader._context(), "")
    result = asyncio.run(board.coach.coach(
        source="screen", focus="equipment", observation_id="current",
        screen_context={"view": "own_board", "evidence": "本人棋盘"},
        snapshot={"components": ["反曲之弓", "无用大棒"]},
    ))
    assert result["rules"]["priority"] == "equipment_clarify"
    assert not ({"components", "items", "gold"} & result["facts"].keys())
    assert result.get("item_bar") == (["反曲之弓"] if reading == "late" else None)
    assert session.match.view(now)[0] == {}
    assert "official_equipment" not in result and not session.pending_tip


def test_verified_aliases_count_individual_slots_and_do_not_overwrite_player_corrections(board, monkeypatch):
    reader, session = board.reader, board.session
    season = Season("测试", "19", "S20", "19.19.2", "", {})
    monkeypatch.setattr(reader.catalogue, "cached_season", lambda: season)
    rows = {**EQUIPMENT, "2": {"name": "女神之泪", "type": "基础装备"},
            "3": {"name": "鬼索的狂暴之刃", "type": "成型装备"}}
    monkeypatch.setattr(reader.catalogue, "cached_rows", lambda _: rows)
    now = time.monotonic()
    slots = ["女神之泪", "反曲之弓", "反曲之弓", "鬼索的狂暴之刃"]
    session.screen_observation = ScreenObservation("current", now, fingerprint=FRAME.fingerprint)
    reader.reading = BoardReading({"item_bar": slots}, now, FRAME.fingerprint, reader._context(), board_icons.icon_set_id(season))
    args = {"observation_id": "current", "screen_context": {"view": "own_board", "evidence": "本人棋盘"}}
    answer = asyncio.run(board.coach.coach(
        **args, focus="position", snapshot={"components": ["弓", "水滴", "反曲弓"], "items": ["羊刀"]},
    ))
    assert answer["observations"]["components"]["source"] == "screen"
    assert answer["facts"]["items"] == ["羊刀"] and answer["item_bar"] == slots
    corrected = asyncio.run(board.coach.coach(**args, source="player", focus="position", snapshot={"components": ["腰带"]}))
    assert corrected["facts"]["components"] == ["腰带"]
    assert corrected["observations"]["components"]["source"] == "player"


@pytest.mark.parametrize("current", [{"components": ["反曲之弓"]}, {"items": ["羊刀"]}, {}])
def test_dragging_equipment_off_the_bar_does_not_merge_two_screen_inventories(board, monkeypatch, current):
    reader, session = board.reader, board.session
    season = Season("测试", "19", "S20", "19.19.2", "", {})
    monkeypatch.setattr(reader.catalogue, "cached_season", lambda: season)
    rows = {**EQUIPMENT, "2": {"name": "鬼索的狂暴之刃", "type": "成型装备"}}
    monkeypatch.setattr(reader.catalogue, "cached_rows", lambda _: rows)
    now = time.monotonic()
    session.match.update({"items": ("羊刀",), "components": ("反曲之弓",)}, "screen", now - 4)
    session.match.remember_events()
    session.screen_observation = ScreenObservation("after", now, requested=True, fingerprint=FRAME.fingerprint)
    values = {"round": "3-2", "item_bar": ["鬼索的狂暴之刃" if "items" in current else "反曲之弓"]}
    reader.reading = BoardReading(values, now, FRAME.fingerprint, reader._context(), board_icons.icon_set_id(season))
    args = {"source": "screen", "observation_id": "after", "focus": "position",
            "screen_context": {"view": "own_board", "evidence": "本人棋盘"}}
    answer = asyncio.run(board.coach.coach(**args, snapshot=current))
    repeated = asyncio.run(board.coach.coach(**args, snapshot={"items": ["无尽"]}))
    for facts in (answer["facts"], repeated["facts"], session.match.view(now)[0]):
        assert {key: facts[key] for key in ("items", "components") if key in facts} == current
    if "items" not in current:
        assert "items" not in session.match.event_basis(now, session.watch_interval)


def test_new_board_without_items_preserves_the_players_own_correction(board):
    session = board.session
    now = time.monotonic()
    session.match.update({"items": ("羊刀",)}, "player", now - 2)
    session.screen_observation = ScreenObservation("new", now, fingerprint=FRAME.fingerprint)
    answer = asyncio.run(board.coach.coach(
        source="screen", observation_id="new", focus="position", snapshot={"round": "3-2"},
        screen_context={"view": "own_board", "evidence": "本人棋盘"},
    ))
    assert answer["facts"]["items"] == ["羊刀"]
    assert answer["observations"]["items"]["source"] == "player"


def test_equipment_followup_cannot_spend_a_screen_item_after_the_next_scan_is_due(board):
    now = time.monotonic()
    match = board.session.match
    match.update({"components": ("反曲之弓",)}, "screen", now)
    match.update({"items": ("羊刀",)}, "player", now)
    assert match.view(now + 2)[0]["components"] == ["反曲之弓"]
    assert match.view(now + local_board.SCAN_INTERVAL + 0.1)[0] == {"items": ["羊刀"]}


def test_new_capture_retires_the_old_lobby_in_chat(board):
    now = time.monotonic()
    board.reader.confirm_lobby(now - 1, now)
    board.session.screen_observation = ScreenObservation("new", now, fingerprint=FRAME.fingerprint)
    assert asyncio.run(board.session.companion(action="status"))["local_board"] == {"status": "waiting"}


@pytest.mark.parametrize("superseded", [False, True])
def test_chat_status_does_not_recycle_old_items_while_waiting_for_a_new_read(board, superseded):
    reader, session = board.reader, board.session
    now = time.monotonic()
    captured = now - (1 if superseded else local_board.SCAN_INTERVAL + 0.1)
    reader.reading = BoardReading({"item_bar": ["反曲之弓"], "gold": 56}, captured, FRAME.fingerprint, reader._context(), "")
    if superseded:
        session.screen_observation = ScreenObservation("new", now, requested=True, fingerprint=FRAME.fingerprint)
    answer = asyncio.run(session.companion(action="status"))
    assert answer["local_board"] == {"status": "waiting"}
    assert board.panel.state()["local_board"]["age"] >= 1


def test_companion_panel_shows_recognition_fields_without_stale_inventory(board, monkeypatch):
    reader, session = board.reader, board.session
    captured_at = time.monotonic() - local_board.SCREEN_INVENTORY_TTL - 1
    session.screen_observation = ScreenObservation("captured", captured_at, fingerprint=FRAME.fingerprint)
    reader.reading = BoardReading(
        {
            "round": "4-1",
            "gold": 38,
            "health": 63,
            "shop": ["金克丝"],
            "shop_prices": [3],
            "item_bar": ["反曲之弓"],
            "equipment": ["羊刀"],
            "worn_groups": [{"equipment": ["羊刀"], "x": 50, "y": 25}],
        },
        captured_at, FRAME.fingerprint, reader._context(), "",
    )
    monkeypatch.setattr(session.voice, "refresh", AsyncMock())

    async def check():
        panel_state = await session.companion(action="status", from_panel=True)
        panel_reading = panel_state["local_board"]
        assert panel_reading["status"] == "read"
        assert panel_reading["age"] >= local_board.SCREEN_INVENTORY_TTL
        assert {key: panel_reading[key] for key in ("round", "gold", "health")} == {
            "round": "4-1", "gold": 38, "health": 63,
        }
        assert not ({"shop", "shop_prices", "item_bar", "equipment", "worn_groups"} & panel_reading.keys())
        chat_state = await session.companion(action="status")
        assert chat_state["local_board"] == {"status": "waiting"}

    asyncio.run(check())


@pytest.mark.parametrize("view", ["own_board", "opponent_board", "unknown", None])
def test_chat_only_offers_conditional_recipes_for_the_same_own_board(board, monkeypatch, view):
    session, reader = board.session, board.reader
    season = Season("测试", "19", "S20", "19.19.2", "", {})
    rows = {
        **EQUIPMENT, "2": {"name": "无用大棒", "type": "基础装备"},
        "3": {"name": "鬼索的狂暴之刃", "type": "成型装备", "synthesis1": 1, "synthesis2": 2},
        "4": {"name": "双弓", "type": "成型装备", "synthesis1": 1, "synthesis2": 1},
    }
    monkeypatch.setattr(reader.catalogue, "cached_season", lambda: season)
    monkeypatch.setattr(reader.catalogue, "cached_rows", lambda _: rows)
    now = time.monotonic()
    slots = ["反曲之弓", "无用大棒"]
    reader.reading = BoardReading({"item_bar": slots}, now, FRAME.fingerprint, reader._context(), board_icons.icon_set_id(season))
    if view:
        session.screen_observation = ScreenObservation(
            "board", now, fingerprint=FRAME.fingerprint, screen={"view": view}, local_read_blocked=view != "own_board",
        )
    register_tools(session.host, session, board.coach.references, board.coach)
    tools = {call.kwargs["name"]: call.kwargs["handler"] for call in session.host.register_llm_tool.call_args_list}
    answer = asyncio.run(tools["jcc_companion"](action="status"))
    if view == "own_board":
        assert answer["possible_recipes"] == [{"item": "鬼索的狂暴之刃", "recipe": slots}]
        assert answer["chat_names"]["鬼索的狂暴之刃"] == "羊刀"
        assert "如果" in answer["answer_guide"]
    else:
        assert "possible_recipes" not in answer
    assert session.match.view(now)[0] == {}
    state = board.panel.state()
    assert "possible_recipes" not in state["local_board"]
    assert state["possible_recipes"] == answer.get("possible_recipes", [])
    if view == "own_board":
        assert time.time() * 1000 < state["recipes_until_ms"] <= (time.time() + 6) * 1000
        session.match.update({"round": "3-2"}, "player", now)
        assert not board.panel.state()["possible_recipes"]
        assert not reader.chat_recipes(now)
        session.screen_observation.match_round = "3-2"
        reader.reading.values["round"] = "3-3"
        assert not reader.chat_recipes(now)
        reader.reading.values["round"] = "3-2"
        assert reader.chat_recipes(now)
        assert not reader.chat_recipes(now + 6.1)
        monkeypatch.setattr(reader.catalogue, "cached_season", lambda: Season("换季", "19", "S21", season.version, "", {}))
        assert not board.panel.state()["possible_recipes"]
    else:
        assert not state["recipes_until_ms"]


def test_panel_only_shows_recorded_board_wearers_and_retires_loose_items_on_change(board):
    session = board.session
    register_tools(session.host, session, board.coach.references, board.coach)
    tools = {call.kwargs["name"]: call.kwargs["handler"] for call in session.host.register_llm_tool.call_args_list}

    def update(snapshot):
        return asyncio.run(tools["jcc_coach"](source="player", focus="position", snapshot=snapshot))

    update({"round": "3-2", "board": [{"name": "金克丝"}], "components": ["弓", "大棒"],
            "bench": [{"name": "扎克", "equipment": ["狂徒"]}]})
    assert not board.panel.state()["worn_equipment"]
    answer = update({"equipment_updates": [{"name": "金克丝", "equipment": ["羊刀"]}]})
    assert "components" not in answer["facts"]
    assert board.panel.state()["worn_equipment"] == [{"name": "金克丝", "equipment": ["羊刀"]}]
    session.match_needs_confirmation = True
    assert not board.panel.state()["worn_equipment"]
    session.match_needs_confirmation = False
    update({"equipment_changed": True})
    assert not board.panel.state()["worn_equipment"]
    update({"board": [{"name": "金克丝", "equipment": ["青龙刀"]}]})
    assert board.panel.state()["worn_equipment"]
    update({"round": "3-3"})
    assert not board.panel.state()["worn_equipment"]


def test_new_round_can_be_shown_without_rewriting_the_previous_round(board):
    now = time.monotonic()
    board.session.match.update({"round": "3-1"}, "player", now - 10)
    board.reader.reading = BoardReading({"round": "3-2"}, now, FRAME.fingerprint, board.reader._context(), "")
    assert board.reader.view(now)["round"] == "3-2"
    assert board.session.match.current_round == "3-1"


def test_omitted_source_with_visual_arguments_still_requires_a_valid_frame(board):
    result = asyncio.run(board.coach.coach(screen_context={}, snapshot={"items": ["无尽"], "gold": 90}))
    assert result["status"] == "expired" and result["observation_issue"] == "missing_id"
    assert not board.session.match.view(time.monotonic())[0]


def test_same_frame_followup_can_consult_late_slots_without_spending_them(board, monkeypatch):
    reader, session = board.reader, board.session
    now = time.monotonic()
    session.screen_observation = ScreenObservation("current", now, requested=True, fingerprint=FRAME.fingerprint)
    rows = {
        "1": {"name": "反曲之弓", "type": "基础装备"},
        "2": {"name": "无用大棒", "type": "基础装备"},
        "3": {"name": "鬼索的狂暴之刃", "type": "成型装备", "synthesis1": 1, "synthesis2": 2},
        "4": {"name": "双弓", "type": "成型装备", "synthesis1": 1, "synthesis2": 1},
    }
    monkeypatch.setattr(reader.catalogue, "cached_rows", lambda _: rows)
    session.match.update({"items": ("玩家说的装备",)}, "player", now - 1)
    args = {"source": "screen", "observation_id": "current", "focus": "equipment",
            "screen_context": {"view": "own_board", "evidence": "本人棋盘"}}
    first = asyncio.run(board.coach.coach(**args, snapshot={"components": ["猜错的装备"]}))
    assert first["rules"]["priority"] == "equipment_clarify"
    slots = ["反曲之弓", "无用大棒"]
    reader.reading = BoardReading({"item_bar": slots}, now, FRAME.fingerprint, reader._context(), "")
    revision = session.match_revision
    repeat = asyncio.run(board.coach.coach(**args, snapshot={"components": ["反曲之弓"] * 2}))
    assert repeat["item_bar"] == slots and repeat["rules"]["priority"] == "equipment_clarify"
    assert repeat["possible_recipes"] == [{"item": "鬼索的狂暴之刃", "recipe": slots}]
    assert session.match.view(now)[0] == {"items": ["玩家说的装备"]}
    assert session.match_revision == revision and not session.pending_tip
    assert "official_equipment" not in repeat


def test_panel_can_show_an_older_reading_without_offering_it_to_the_coach(board, monkeypatch):
    session, reader = board.session, board.reader
    captured = time.monotonic() - 7
    session.screen_observation = ScreenObservation("current", captured, requested=True, fingerprint=FRAME.fingerprint)
    slots = ["反曲之弓", "无用大棒"]
    reader.reading = BoardReading({"item_bar": slots}, captured, FRAME.fingerprint, reader._context(), "")
    rows = {
        **EQUIPMENT, "2": {"name": "无用大棒", "type": "基础装备"},
        "3": {"name": "鬼索的狂暴之刃", "type": "成型装备", "synthesis1": 1, "synthesis2": 2},
    }
    monkeypatch.setattr(reader.catalogue, "cached_rows", lambda _: rows)
    answer = asyncio.run(board.coach.coach(
        source="screen", observation_id="current", focus="equipment",
        screen_context={"view": "own_board", "evidence": "本人棋盘"}, snapshot={"components": slots},
    ))
    assert reader.view(time.monotonic())["item_bar"] == slots
    assert "item_bar" not in board.panel.state()["local_board"]
    assert answer["rules"]["priority"] == "equipment_clarify"
    assert "item_bar" not in answer and "possible_recipes" not in answer
    assert not reader.chat_recipes(time.monotonic())


def test_wrong_frame_cannot_clear_fresher_inventory_or_use_stale_candidates(board):
    now = time.monotonic()
    session, reader = board.session, board.reader
    session.match.update({"components": ("反曲之弓",)}, "screen", now - 1)
    session.screen_observation = ScreenObservation("current", now - 8, fingerprint=FRAME.fingerprint)
    reader.reading = BoardReading({"item_bar": ["大棒"]}, now - 6.5, FRAME.fingerprint, reader._context(), "")
    args = {"source": "screen", "focus": "equipment", "snapshot": {"items": ["无尽"]},
            "screen_context": {"view": "own_board", "evidence": "本人棋盘"}}
    wrong = asyncio.run(board.coach.coach(**args, observation_id="other"))
    assert "local_board" not in wrong and wrong["status"] == "expired"
    asyncio.run(board.coach.coach(**args, observation_id="current"))
    assert session.match.view(now)[0]["components"] == ["反曲之弓"]


@pytest.mark.parametrize("case", ["late", "wrong_type", "different_round"])
def test_item_names_alone_cannot_confirm_current_components(board, monkeypatch, case):
    reader, session = board.reader, board.session
    now = time.monotonic()
    captured = now - 5 if case == "late" else now
    monkeypatch.setattr(reader.catalogue, "cached_rows", lambda _: EQUIPMENT)
    session.screen_observation = ScreenObservation("current", captured, requested=True, fingerprint=FRAME.fingerprint)
    values = {"round": "3-2", "item_bar": ["反曲之弓"]}
    reader.reading = BoardReading(values, captured, FRAME.fingerprint, reader._context(), "")
    field = "items" if case == "wrong_type" else "components"
    answer = asyncio.run(board.coach.coach(
        source="screen", observation_id="current", focus="equipment",
        screen_context={"view": "own_board", "evidence": "本人棋盘"},
        snapshot={field: ["反曲之弓"], "round": "3-3" if case == "different_round" else "3-2"},
    ))
    assert field not in answer["facts"] and answer["rules"]["priority"] == "equipment_clarify"
    assert "official_equipment" not in answer


def test_late_ocr_can_correct_a_premature_lobby_reply(board, monkeypatch):
    reader, session = board.reader, board.session
    started, release = threading.Event(), threading.Event()

    def slow(*args):
        started.set()
        assert release.wait(3)
        return {"round": "3-2", "gold": 56}

    monkeypatch.setattr(reader.ocr, "read", slow)

    async def check():
        now = time.monotonic()
        session.screen_observation = ScreenObservation("current", now, fingerprint=FRAME.fingerprint)
        task = reader.schedule(FRAME, captured_at=now)
        try:
            assert await asyncio.to_thread(started.wait, 2)
            await board.coach.coach(source="screen", observation_id="current", screen_context={"view": "lobby"})
            assert reader.view(time.monotonic())["status"] == "lobby"
        finally:
            release.set()
            await task
        assert reader.view(time.monotonic())["round"] == "3-2"
        assert session.screen_observation.screen is None
        assert not session.match.view(time.monotonic())[0]
        await reader.close()

    asyncio.run(check())


def test_reference_icons_only_fetch_approved_assets_and_skip_failed_requests(monkeypatch):
    fetch = Mock(return_value=b"signature")
    monkeypatch.setattr(board_icons, "_fetch", fetch)
    rows = {str(i): {"type": "基础装备", "name": str(i), "picture": url} for i, url in enumerate([
        "https://game.gtimg.cn/images/lol/act/jkzlk/equip/1001.png",
        "https://example.invalid/equip/1002.png", "https://game.gtimg.cn/images/lol/act/jkzlk/../other.png",
    ])}
    assert asyncio.run(board_icons.load_icons(rows, lambda: True)) == {"0": b"signature"}
    fetch.assert_called_once()
    fetch.side_effect = OSError()
    assert not asyncio.run(board_icons.load_icons(rows, lambda: True))
    assert not asyncio.run(board_icons.load_icons(rows, lambda: False))
    assert fetch.call_count == 2


@pytest.fixture
def board(monkeypatch):
    host = Mock()
    session = CompanionSession(host)
    monkeypatch.setattr(session.voice, "allow_automatic_reply", AsyncMock(return_value=True))
    refs = ReferenceQueries(session)
    reader = session.local_board = LocalBoardReader(session, refs.catalogue)
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    monkeypatch.setattr(local_board, "foreground_board", lambda path, pid: BOARD)
    session.start_watching(time.monotonic())
    session.match_board_pid = BOARD.process_id
    return SimpleNamespace(session=session, reader=reader, coach=MatchCoach(session, refs, host.logger),
                           panel=TacticsPanel(session, refs))


def test_voice_busy_keeps_authorized_local_scans_but_never_uploads(board, monkeypatch):
    session, reader = board.session, board.reader
    monkeypatch.setattr(observation, "check_launch_invitation", AsyncMock())
    monkeypatch.setattr(session.voice, "busy", lambda _: True)
    capture = Mock(return_value=FRAME)
    monkeypatch.setattr(local_board, "capture_game", capture)
    reader.ocr.read = Mock(return_value={"round": "3-2", "gold": 54})

    async def check():
        await observation.BoardObservation(session.host, session).observe_board()
        await reader.finish_timer_scan()
        assert reader.view(time.monotonic())["round"] == "3-2"
        assert board.panel.state()["scan"]["counts"] == {"read": 1}
        assert reader.next_scan - reader.reading.observed_at < local_board.SCREEN_INVENTORY_TTL
        session.host.ctx.images.upload.assert_not_called()
        session.host.push_message.assert_not_called()
        session.vision_acknowledged = False
        reader.next_scan = 0
        reader.schedule()
        capture.assert_called_once()
        await reader.close()

    asyncio.run(check())


def test_capture_diagnostics_retry_and_clear_without_exposing_text(board, monkeypatch):
    reader = board.reader
    monkeypatch.setattr(local_board, "capture_game", Mock(side_effect=[
        local_board.CaptureUnavailable(LookStatus.MOUSE_BUSY), None, FRAME, FRAME]))
    reader.ocr.read = Mock(side_effect=[{}, {"round": "3-2", "shop": ["安妮"]}])

    async def check():
        for reason in ("mouse_busy", "window", "unclear", ""):
            reader.next_scan = 0
            await reader.schedule()
            assert board.panel.state()["scan"]["reason"] == reason
            if reason == "mouse_busy":
                assert reader.next_scan <= time.monotonic() + local_board.RETRY_INTERVAL
        scan = board.panel.state()["scan"]
        assert scan["last_success"] == 0 and "安妮" not in str(scan)
        reader.clear()
        assert reader.diagnostics(time.monotonic())["counts"] == {}
        await reader.close()

    asyncio.run(check())


def test_local_values_supplement_only_verified_own_board_and_never_guess_inventory(board):
    values = {"round": "3-2", "gold": 54, "health": 67, "shop": ["安妮", "安妮"], "equipment": ["反曲之弓"]}
    assert supplement({}, values, "opponent_board") == {}
    assert supplement({"round": "3-3"}, values, "own_board") == {"round": "3-3"}
    assert "shop" not in supplement({}, values, "own_combat")
    assert supplement({"shop": ()}, values, "own_board")["shop"] == ()
    now = time.monotonic()
    board.reader.reading = BoardReading(values, now, FRAME.fingerprint, board.reader._context(), "")
    board.session.screen_observation = ScreenObservation("tracked", now, requested=True, fingerprint=FRAME.fingerprint)
    result = asyncio.run(board.coach.coach(source="screen", observation_id="tracked", focus="position",
                         screen_context={"view": "own_board", "evidence": "我方标识"}, snapshot={"gold": 46}))
    assert result["facts"]["round"] == "3-2" and result["facts"]["gold"] == 46
    assert result["facts"]["health"] == 67 and len(result["facts"]["shop"]) == 2
    assert result["visible_equipment"] == ["反曲之弓"] and "components" not in result["facts"]
    assert board.panel.state()["local_board"]["age"] == 0
    assert not board.reader.matching(bytes([90] * 336), now)
    assert board.reader.matching(bytes([81] * 336), now + 2) == values
    assert not board.reader.matching(bytes([81] * 336), now + 4)
    assert not board.reader.matching(FRAME.fingerprint, now + 13)


@pytest.mark.parametrize("action", ["quiet", "new_match", "finish", "expire", "switch", "purchase", "normal"])
def test_single_flight_ocr_discards_late_answers_and_never_uploads(board, action):
    started, release = threading.Event(), threading.Event()

    def slow(*_):
        started.set()
        release.wait(3)
        return {"gold": 54}

    reader, session = board.reader, board.session
    reader.ocr.read = Mock(side_effect=slow)

    async def check():
        reader.schedule(FRAME)
        assert await asyncio.to_thread(started.wait, 2)
        task = reader.task
        reader.next_scan = 0
        reader.schedule(FRAME)
        assert reader.task is task and await reader.self_test() == "busy"
        if action == "expire":
            session.expire_watch(session.watch_until)
        elif action == "switch":
            session.match_board_pid = 555
        elif action == "purchase":
            await board.coach.coach(source="player", focus="position", snapshot={"shop_changed": True, "gold": 51})
        elif action != "normal":
            await session.companion(action=action)
        release.set()
        await task
        reader.ocr.read.assert_called_once()
        if action == "normal":
            assert (await session.companion(action="status"))["local_board"]["gold"] == 54
            assert not session.match.view(time.monotonic())[0]
        else:
            assert reader.reading is None
        session.host.ctx.images.upload.assert_not_called()
        session.host.push_message.assert_not_called()
        await reader.close()
        assert reader.reading is None

    asyncio.run(check())


def test_requested_frame_can_be_read_during_speech_without_another_capture(board, monkeypatch):
    reader, session = board.reader, board.session
    capture = Mock()
    monkeypatch.setattr(local_board, "capture_game", capture)
    reader.ocr.read = Mock(return_value={"gold": 41})

    async def check():
        now = time.monotonic()
        session.live.last_heard = now
        reader.schedule(FRAME)
        reader.schedule(requested=True)
        reader.schedule(FRAME, requested=True, captured_at=now - 13)
        assert reader.task is None
        reader.schedule(FRAME, requested=True, captured_at=now - 4)
        await reader.task
        assert reader.view(time.monotonic())["gold"] == 41
        assert not reader.matching(FRAME.fingerprint, time.monotonic())
        capture.assert_not_called()
        session.host.ctx.images.upload.assert_not_called()
        reader.ocr.read.assert_called_once()

    asyncio.run(check())


@pytest.mark.parametrize("change", ["latest", "expired", "quiet", "new_match", "other_window", "player_update"])
def test_busy_ocr_only_reads_the_latest_authorized_request(board, monkeypatch, change):
    reader, session = board.reader, board.session
    clock = SimpleNamespace(now=time.monotonic())
    monkeypatch.setattr(local_board, "time", SimpleNamespace(monotonic=lambda: clock.now))
    started, release = threading.Event(), threading.Event()
    capture = Mock()
    monkeypatch.setattr(local_board, "capture_game", capture)

    def read(jpeg, *_):
        if jpeg == FRAME.jpeg:
            started.set()
            assert release.wait(3)
            return {"gold": 50}
        return {"gold": 37}

    reader.ocr.read = Mock(side_effect=read)

    async def check():
        reader.schedule(FRAME)
        assert await asyncio.to_thread(started.wait, 2)
        try:
            session.live.last_heard = clock.now
            reader.schedule(Frame(b"replaced", FRAME.fingerprint, BOARD), requested=True)
            clock.now += 0.1
            observed = clock.now
            reader.schedule(Frame(b"latest", FRAME.fingerprint, BOARD), requested=True, captured_at=observed)
            reader.schedule(Frame(b"delayed", FRAME.fingerprint, BOARD), requested=True, captured_at=observed - 1)
            reader.schedule(FRAME)
            if change == "expired":
                clock.now += 13
            elif change in ("quiet", "new_match"):
                await session.companion(action=change)
            elif change == "other_window":
                session.match_board_pid += 1
            elif change == "player_update":
                await board.coach.coach(source="player", focus="position", snapshot={"gold": 31})
        finally:
            release.set()
        await reader.task
        frames = [call.args[0] for call in reader.ocr.read.call_args_list]
        if change == "latest":
            assert frames == [FRAME.jpeg, b"latest"]
            assert reader.view(clock.now)["gold"] == 37
            assert reader.reading.observed_at == observed
        else:
            assert frames == [FRAME.jpeg]
            assert not reader.matching(FRAME.fingerprint, clock.now)
        capture.assert_not_called()
        session.host.ctx.images.upload.assert_not_called()
        await reader.close()

    asyncio.run(check())


def test_delayed_shared_shop_cannot_displace_the_next_round_reading(board):
    reader, session = board.reader, board.session
    reader.ocr.read = Mock(return_value={"round": "4-1", "gold": 40, "shop": ["金克丝"]})

    async def check():
        now = time.monotonic()
        session.match.update({"round": "4-2"}, "player", now)
        current = BoardReading({"round": "4-2", "gold": 38, "shop": ["布隆"]}, now,
                               FRAME.fingerprint, reader._context(), "")
        reader.reading = current
        task = reader.schedule(FRAME, captured_at=now - 1, requested=True)
        if task:
            await task
        assert reader.reading is current
        assert reader.view(time.monotonic())["gold"] == 38
        reader.ocr.read.assert_not_called()

    asyncio.run(check())


def test_finished_ocr_task_cannot_leave_panel_stuck_reading(board):
    reader = board.reader
    reader.ocr.read = Mock(side_effect=local_board.CaptureUnavailable(LookStatus.DARK_FRAME))

    async def check():
        reader.schedule(FRAME)
        await reader.task
        assert reader.view(time.monotonic()) == {"status": "waiting"}
        reader.status = "reading"
        assert reader.view(time.monotonic()) == {"status": "waiting"}

    asyncio.run(check())


def test_old_round_and_other_season_do_not_supply_candidates(board):
    now = time.monotonic()
    reader = board.reader
    board.session.match.update({"round": "4-2"}, "player", now)
    for stage, version in (("3-2", ""), ("4-2", "old")):
        reader.reading = BoardReading({"round": stage, "gold": 50}, now, FRAME.fingerprint, reader._context(), version)
        assert reader.view(now) == {"status": "waiting"}
        assert reader.matching(FRAME.fingerprint, now) == {}


def test_self_test_uses_only_a_fixture_and_recovers_from_an_unavailable_engine(board, monkeypatch):
    reader = board.reader
    board.session.set_mode("quiet")
    capture = Mock()
    monkeypatch.setattr(local_board, "capture_game", capture)
    reader.ocr.self_test = Mock(side_effect=[ImportError(), True])

    async def check():
        reader.schedule()
        assert reader.task is None
        assert await reader.self_test() == "failed"
        assert await reader.self_test() == "ready"
        assert reader.view(time.monotonic()) is None
        capture.assert_not_called()
        assert board.session.screen_observation is None

    asyncio.run(check())


def test_self_test_reports_a_missing_ocr_backend_separately(board):
    reader = board.reader
    error = ModuleNotFoundError("No module named 'rapidocr_onnxruntime'")
    error.name = "rapidocr_onnxruntime"
    reader.ocr.self_test = Mock(side_effect=error)

    assert asyncio.run(reader.self_test()) == "backend_missing"


def test_local_board_view_reports_a_missing_ocr_backend(board):
    board.reader.status = "backend_missing"

    assert board.reader.view(time.monotonic()) == {"status": "backend_missing"}


def test_automatic_read_reports_missing_ocr_backend_and_backs_off(board):
    reader = board.reader
    error = ModuleNotFoundError("No module named 'rapidocr_onnxruntime'")
    error.name = "rapidocr_onnxruntime"
    reader.ocr.read = Mock(side_effect=error)

    async def check():
        reader.schedule(FRAME)
        await reader.task

    asyncio.run(check())

    assert reader.status == "backend_missing"
    assert reader.view(time.monotonic()) == {"status": "backend_missing"}
    assert reader.next_scan >= time.monotonic() + 59
    reader.ocr.read.assert_called_once()
    reader.ocr.self_test = Mock(return_value=True)
    assert asyncio.run(reader.self_test()) == "ready"
    assert reader.view(time.monotonic()) == {"status": "waiting"}
    assert reader.next_scan <= time.monotonic()


def test_detail_page_overrides_misreported_perspective_without_changing_the_match(board):
    reader, session = board.reader, board.session
    now = time.monotonic()
    session.match.update({"round": "3-2", "board": ({"name": "安妮"},), "gold": 33, "items": ("无尽",)}, "player", now - 1)
    before = session.match.view(now)[0]
    session.screen_observation = ScreenObservation("ref", now, requested=True, fingerprint=FRAME.fingerprint)
    cards = [{"name": "金克丝", "stars": 3, "equipment": ["羊刀", "羊刀"]}]
    values = {"reference": True, "guide_units": cards}
    reader.reading = BoardReading(values, now, FRAME.fingerprint, reader._context(), "")
    register_tools(session.host, session, board.coach.references, board.coach)
    tools = {call.kwargs["name"]: call.kwargs["handler"] for call in session.host.register_llm_tool.call_args_list}
    result = asyncio.run(tools["jcc_coach"](
        source="screen", observation_id="ref", screen_context={"view": "own_board", "evidence": "误判"},
        snapshot={"board": cards, "board_complete": True, "health": 0, "gold": 0, "round": "4-2"},
    ))
    assert result["status"] == "reference" and result["guide_units"] == cards
    assert not session.match_outcome and not session.recent_events
    assert session.match.view(now)[0] == before and not session.match_revision
    chat = asyncio.run(tools["jcc_companion"](action="status"))
    assert chat["local_board"]["guide_units"] == cards and "roster" not in chat
    panel = board.panel.state()
    assert not panel["roster"] and not panel["worn_equipment"]
    assert len(panel["guide"]["members"][0]["items"]) == 2
    assert time.time() * 1000 < panel["guide"]["until_ms"] <= (time.time() + 6) * 1000
    assert not reader.matching(FRAME.fingerprint, now)
    assert reader.view(now + 7) == {"status": "waiting"}
    assert reader.reference_frame(session.screen_observation, now + 7) == {"status": "reference"}
    assert reader.reference_frame(ScreenObservation("other", now + 1, fingerprint=FRAME.fingerprint), now + 1) is None


@pytest.mark.parametrize("issue", ["ok", "stale", "other_frame", "other_pixels", "other_round", "wrong_item", "no_marker"])
def test_binding_requires_a_current_own_capture_and_independent_local_icons(board, monkeypatch, issue):
    reader, session = board.reader, board.session
    now = time.monotonic()
    captured = now - 7 if issue == "stale" else now
    session.screen_observation = ScreenObservation("board", captured, requested=True, fingerprint=FRAME.fingerprint)
    season = Season("测试", "19", "S20", "19.19.2", "", {})
    monkeypatch.setattr(reader.catalogue, "cached_season", lambda: season)
    monkeypatch.setattr(reader.catalogue, "cached_rows", lambda key: HEROES if key == "herourl" else {})
    group = {"equipment": ["鬼索的狂暴之刃"], "x": 54, "y": 32}
    values = {"round": "3-3" if issue == "other_round" else "3-2", "worn_groups": [group]}
    reader.reading = BoardReading(values, captured - .1 if issue == "other_frame" else captured,
                                  bytes([81] * 336) if issue == "other_pixels" else FRAME.fingerprint,
                                  reader._context(), board_icons.icon_set_id(season))
    marker = {"name": "金克丝", "x": 54, "y": 32}
    unit = {"name": "金克丝", "equipment": ["青龙刀" if issue == "wrong_item" else "羊刀"]}
    result = asyncio.run(board.coach.coach(
        focus="position", source="screen", observation_id="board",
        screen_context={"view": "own_board", "evidence": "本人棋盘", "wearers": [] if issue == "no_marker" else [marker]},
        snapshot={"board": [unit, {"name": "过季弈子"}], "board_complete": True, "round": "3-2", "carry_items": ["羊刀"]},
    ))
    assert "carry_items" not in result["facts"] and not result["facts"]["board_complete"]
    if issue == "ok":
        assert result["facts"]["board"] == [unit]
        assert board.panel.state()["worn_equipment"] == [unit]
        assert session.match.view(now + 7)[0]["board"] == [{"name": "金克丝"}]
    else:
        assert result["facts"]["board"] == [{"name": "金克丝"}]
        assert result["screen"]["unverified_wearers"] == ["金克丝"]
        assert not board.panel.state()["worn_equipment"]


@pytest.mark.parametrize("bow_on_unit", [False, True], ids=["both-in-bag", "bow-on-jinx"])
def test_new_worn_item_needs_the_matching_spend_before_retiring_a_report(board, monkeypatch, bow_on_unit):
    session, reader = board.session, board.reader
    now = time.monotonic()
    season = Season("测试", "19", "S20", "19.19.2", "", {})
    pieces = {**EQUIPMENT, "2": {"name": "拳套", "type": "基础装备"}, "3": {"name": "暴风之剑", "type": "基础装备"},
              "4": {"name": "最后的轻语", "type": "成型装备", "synthesis1": 1, "synthesis2": 2}}
    monkeypatch.setattr(reader.catalogue, "cached_season", lambda: season)
    monkeypatch.setattr(reader.catalogue, "cached_rows", lambda key: HEROES if key == "herourl" else pieces)
    match = session.match
    match.update({"round": "4-1", "board": ({"name": "金克丝"},), "gold": 32}, "screen", now - 4)
    original = ("拳套", "大剑") if bow_on_unit else ("弓", "拳套", "大剑")
    worn = ["羊刀", "弓"] if bow_on_unit else ["羊刀"]
    match.update({"components": original}, "player", now - 3)
    match.update_equipment(({"name": "金克丝", "equipment": worn, "equipment_complete": True},),
                           carry_reported=False, now=now - 3)
    match.update_stars(({"name": "金克丝", "stars": 2},), now - 3)
    session.screen_observation = ScreenObservation("old", now - 2)
    tip = analysis_decision("equipment", {"actions": [{"item": "最后的轻语", "champion": "金克丝"}],
                                          "advice": "先合最后的轻语给金克丝。"})
    session.offer_tip(tip, session.screen_observation, now - 2)
    assert session.pending_tip

    def frame(token, stamp, remaining):
        group = {"x": 36, "y": 47, "equipment": ["鬼索的狂暴之刃", "最后的轻语"]}
        values = {"round": "4-1", "item_bar": remaining, "worn_groups": [group]}
        session.screen_observation = ScreenObservation(token, stamp, requested=True, fingerprint=FRAME.fingerprint)
        reader.reading = BoardReading(values, stamp, FRAME.fingerprint, reader._context(), board_icons.icon_set_id(season))
        return asyncio.run(board.coach.coach(
            focus="position", source="screen", observation_id=token,
            screen_context={"view": "own_board", "evidence": "我方", "wearers": [{"name": "金克丝", "x": 36, "y": 47}]},
            snapshot={"board": [{"name": "金克丝", "equipment": ["羊刀", "最后的轻语"], "stars": 1}],
                      "components": remaining},
        ))

    slots = ["拳套", "暴风之剑"] if bow_on_unit else ["反曲之弓", "拳套", "暴风之剑"]
    unchanged = frame("unchanged", now - 1.5, slots)
    assert unchanged["rules"]["priority"] == "equipment_clarify" and match.inventory_disputed
    unclear = frame("wrong-recipe", now - 1, ["拳套"])
    assert unclear["rules"]["priority"] == "equipment_clarify" and match.inventory_disputed
    assert "components" not in unclear["facts"] and match.view(now)[0]["components"] == list(original)
    assert not session.pending_tip and not session.event_narration.view()["pending_count"]
    session.screen_observation = ScreenObservation("blur", now - .5, requested=True)
    blurred = asyncio.run(board.coach.coach(source="screen", focus="equipment", observation_id="blur",
                                           screen_context={"view": "own_board", "evidence": "我方"}, snapshot={"gold": 32}))
    assert "components" not in blurred["facts"] and blurred["rules"]["priority"] == "equipment_clarify"
    with monkeypatch.context() as isolated:
        advice = AsyncMock(return_value={"status": "ok", "topic": "craft"})
        isolated.setattr(board.panel.references, "advice", advice)
        asyncio.run(board.panel.analyze({"topic": "craft"}))
        assert "components" not in advice.await_args.args[0]
    result = frame("new", now, ["暴风之剑"])
    assert not match.inventory_disputed
    assert result["screen"]["gear_change"] == {"champion": "金克丝", "item": "最后的轻语", "field": "components"}
    assert result["facts"]["board"] == [{"name": "金克丝", "stars": 2, "equipment": ["羊刀", "最后的轻语"]}]
    assert result["facts"]["gold"] == 32 and result["facts"]["components"] == ["暴风之剑"]
    assert result["observations"]["components"]["source"] == "screen"
    assert not match.update({"components": original}, "screen", now - 1)
    expired, _ = match.view(now + 7)
    assert "components" not in expired and expired["board"] == [{"name": "金克丝", "stars": 2}]
    session.host.push_message.assert_not_called()


def test_scouting_and_player_corrections_break_a_two_capture_inference(board):
    reader, session = board.reader, board.session
    now = time.monotonic()
    values = {"round": "3-2", "worn_groups": [{"equipment": ["羊刀"], "x": 45, "y": 36}]}

    def observe(token, captured, view="own_board"):
        session.screen_observation = ScreenObservation(token, captured, requested=True, fingerprint=FRAME.fingerprint)
        reader.reading = BoardReading(values, captured, FRAME.fingerprint, reader._context(), "")
        return asyncio.run(board.coach.coach(
            focus="position", source="screen", observation_id=token, screen_context={"view": view, "evidence": "本人标记"},
            snapshot={"round": "3-2", "board": [{"name": "甲", "equipment": ["羊刀"]}]},
        ))

    assert observe("a", now - 4)["facts"]["board"] == [{"name": "甲"}]
    assert observe("b", now - 3)["facts"]["board"][0]["equipment"] == ["羊刀"]
    observe("c", now - 2, "opponent_board")
    assert reader.gear_reading is None
    assert observe("d", now - 1)["facts"]["board"] == [{"name": "甲"}]
    asyncio.run(board.coach.coach(focus="position", snapshot={"equipment_updates": [{"name": "甲", "equipment": ["青龙刀"]}]}))
    assert reader.gear_reading is None
    assert board.panel.state()["roster"]["board"]["members"][0]["confirmed_fields"] == ["equipment"]


def test_same_picture_after_player_correction_does_not_repeat_the_original_gear(board):
    reader, session = board.reader, board.session
    now = time.monotonic()
    session.screen_observation = ScreenObservation("same", now - 2, requested=True, fingerprint=FRAME.fingerprint)
    group = {"equipment": ["羊刀"], "x": 45, "y": 36}
    reader.reading = BoardReading({"worn_groups": [group]}, now - 2, FRAME.fingerprint, reader._context(), "")
    args = {"focus": "position", "source": "screen", "observation_id": "same",
            "screen_context": {"view": "own_board", "evidence": "本人", "wearers": [{"name": "甲", "x": 45, "y": 36}]}}
    first = asyncio.run(board.coach.coach(**args, snapshot={"board": [{"name": "甲", "equipment": ["羊刀"]}]}))
    assert first["screen"]["visible_board"][0]["equipment"] == ["羊刀"]
    asyncio.run(board.coach.coach(focus="position", snapshot={"equipment_updates": [{"name": "甲", "equipment": ["青龙刀"]}]}))
    repeat = asyncio.run(board.coach.coach(**args))
    assert repeat["facts"]["board"][0]["equipment"] == ["青龙刀"]
    assert "羊刀" not in str(repeat["screen"]) and "worn_groups" not in repeat
    assert repeat["screen"]["board_basis"] == "player_confirmed"


def test_recommendations_and_level_steps_are_scoped_to_the_verified_guide_frame(board):
    session, reader = board.session, board.reader
    now = time.monotonic()
    session.match.update({"round": "3-2", "board": ({"name": "安妮"},), "bench": ({"name": "金克丝"},)}, "player", now - 2)
    before = session.match.view(now)[0]
    session.screen_observation = ScreenObservation("options", now, requested=True, fingerprint=FRAME.fingerprint)
    options = [{"row": 1, "members": [{"name": "金克丝", "equipment": ["羊刀"], "carry": True}]},
               {"row": 3, "members": [{"name": "李青"}, {"name": "安妮"}]}]
    reader.reading = BoardReading({"reference": True, "guide_options": options}, now, FRAME.fingerprint, reader._context(), "")
    result = asyncio.run(board.coach.coach(
        focus="position", source="screen", observation_id="options", screen_context={"view": "own_board", "evidence": "误报"},
        snapshot={"round": "4-2", "gold": 0, "health": 0, "board": [{"name": "李青"}]},
    ))
    assert result["status"] == "reference" and result["guide_options"][0]["matching_units"] == ["金克丝"]
    assert result["guide_options"][1]["matching_units"] == ["安妮"] and "matching_units" not in options[0]
    panel = board.panel.state()
    assert [row["row"] for row in panel["guide"]["options"]] == [1, 3]
    assert panel["guide"]["options"][0]["members"][0]["items"][0]["name"] == "羊刀"
    assert session.match.view(now)[0] == before and not panel["roster"]
    assert reader.view(now + 7) == {"status": "waiting"}
    steps = [{"step": 1, "level": 6, "units": ["安妮"]}]
    reader.reading = BoardReading({"reference": True, "guide_units": [{"name": "安妮", "row": 4, "col": 1}],
                                   "guide_steps": steps}, now, FRAME.fingerprint, reader._context(), "")
    assert board.panel.state()["guide"]["steps"] == steps
    assert reader.view(now, for_chat=True)["guide_units"][0]["row"] == 4
    session.watch_revision += 1
    assert reader.view(now) == {"status": "waiting"}


def set_augment_panel(board, monkeypatch, cards):
    reader, session = board.reader, board.session
    now = time.monotonic()
    season = Season("测试", "19", "S20", "19.19.2", "", {"hexurl": "test"})
    rows = {"1": {"name": "利息", "level": "2", "desc": "战斗回合结束时获得2金币。"},
            "2": {"name": "攻击", "level": "2", "desc": "你的弈子们获得攻击速度。"}}
    monkeypatch.setattr(reader.catalogue, "cached_season", lambda: season)
    monkeypatch.setattr(reader.catalogue, "cached_rows", lambda key: rows if key == "hexurl" else {})
    monkeypatch.setattr(reader.catalogue, "tables", AsyncMock(return_value=(season, {"hexurl": rows}, {"status": "ok"})))
    session.match.update({"round": "4-2", "health": 14}, "player", now - 2)
    session.screen_observation = ScreenObservation("choices", now, requested=True, fingerprint=FRAME.fingerprint)
    reader.reading = BoardReading({"round": "4-2", "augment_cards": cards}, now, FRAME.fingerprint,
                                  reader._context(), board_icons.icon_set_id(season))
    return now


CHOICES = [{"slot": 1, "name": "利息", "rarity": "金色"}, {"slot": 3, "name": "攻击", "rarity": "金色"}]
CHOICE_REQUEST = {"source": "screen", "focus": "augment", "observation_id": "choices",
                  "screen_context": {"view": "own_augment_panel"},
                  "snapshot": {"augment_options": [{"name": "错报"}], "health": 0}}


def test_verified_choices_reach_status_coach_and_panel_without_a_phantom_middle(board, monkeypatch):
    now = set_augment_panel(board, monkeypatch, CHOICES)
    session = board.session
    before = session.match.view(now)[0]
    preview = board.panel.state()["augment_panel"]
    assert [card["slot"] for card in preview["cards"]] == [1, 3]
    assert preview["rules"]["option"] == "攻击" and "option_index" not in preview["rules"]
    status = asyncio.run(session.companion(action="status"))
    assert status["augment_panel"]["rules"] == preview["rules"]
    direct = asyncio.run(board.coach.coach(focus="augment"))
    assert direct["rules"] == preview["rules"] and session.match.view(now)[0] == before
    assert session.follow_up("why", now + .1)["status"] == "ok"
    result = asyncio.run(board.coach.coach(**CHOICE_REQUEST))
    assert result["rules"] == preview["rules"] and "错报" not in str(result)
    assert result["facts"]["health"] == 14 and not result["facts"].get("augment_picks")
    assert "augment_options" not in session.match.view(now + 6.1)[0]
    assert session.follow_up("why", now + 6.1)["status"] == "clarify"
    assert board.reader.view(now + 7) == {"status": "waiting"}


def test_unverified_cards_veto_visual_guesses_and_refresh_clears_the_suggestion(board, monkeypatch):
    set_augment_panel(board, monkeypatch, [])
    assert asyncio.run(board.coach.coach(**CHOICE_REQUEST))["status"] == "view_required"
    assert "错报" not in str(board.session.match.view(time.monotonic()))
    set_augment_panel(board, monkeypatch, CHOICES)
    assert asyncio.run(board.coach.coach(**CHOICE_REQUEST))["rules"]["option"] == "攻击"
    cleared = asyncio.run(board.coach.coach(focus="augment_observation", snapshot={"augment_refreshed": True}))
    assert "augment_options" not in cleared["facts"]
    assert not board.panel.state()["augment_panel"] and not board.panel.state()["advice"]
    assert board.session.follow_up("why", time.monotonic())["status"] == "clarify"
    seen = board.session.match.augment_observations("4-2", "4-2")
    assert seen and all(row["panel_state"] == "seen_in_round" for row in seen)


def test_new_panel_interrupts_pending_recommendation(board, monkeypatch):
    set_augment_panel(board, monkeypatch, CHOICES)

    async def check():
        started, release = asyncio.Event(), asyncio.Event()

        async def slow(_):
            started.set()
            await release.wait()
            return {"entries": [{"name": "旧强化", "effect": "提升攻击速度"}, {"name": "利息", "effect": "获得金币"}]}

        monkeypatch.setattr(board.coach.references, "augment_reference", slow)
        task = asyncio.create_task(board.coach.coach(**CHOICE_REQUEST))
        await asyncio.wait_for(started.wait(), 2)
        await board.coach.coach(focus="augment_observation", snapshot={"augment_refreshed": True})
        release.set()
        result = await task
        assert result["status"] == "expired" and "旧强化" not in str(result)
        assert not board.session.last_decision

    asyncio.run(check())


@pytest.mark.parametrize("view", ["opponent_board", "own_combat"])
def test_switching_view_retires_only_gear_from_the_previous_screen(board, view):
    now = time.monotonic()
    reader, session = board.reader, board.session
    session.match.update({"round": "3-2", "board": ({"name": "甲", "equipment": ["羊刀"]}, {"name": "乙"})}, "screen", now - 2)
    session.match.update_equipment(({"name": "乙", "equipment": ["青龙刀"]},), carry_reported=False, now=now - 1)
    session.screen_observation = ScreenObservation("other", now, requested=True, fingerprint=FRAME.fingerprint)
    reader.reading = BoardReading({"round": "3-2", "worn_groups": [{"equipment": ["法爆"], "x": 50, "y": 25}]},
                                  now, FRAME.fingerprint, reader._context(), "")
    result = asyncio.run(board.coach.coach(source="screen", focus="position", observation_id="other",
        screen_context={"view": view, "evidence": "在看棋盘", "own_units": [{"name": "甲"}] if view == "own_combat" else []}))
    assert result["facts"]["board"] == [{"name": "甲"}, {"name": "乙", "equipment": ["青龙刀"]}]
    assert "worn_groups" not in result
    assert board.panel.state()["worn_equipment"] == [{"name": "乙", "equipment": ["青龙刀"]}]


def test_current_local_reroll_vetoes_a_delayed_old_screen_reply(board, monkeypatch):
    now = set_augment_panel(board, monkeypatch, CHOICES)
    board.session.screen_observation.observed_at = now - 1
    stale = asyncio.run(board.coach.coach(**CHOICE_REQUEST))
    assert stale["status"] == "expired" and "augment_options" not in board.session.match.view(now)[0]
    board.reader.status = "reading"
    assert board.reader.view(now, for_chat=True) == {"status": "waiting"}

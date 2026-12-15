import asyncio
import io
import threading
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from PIL import Image, ImageDraw
from plugin.plugins.jcc_yui_companion import board_icons, local_board, observation
from plugin.plugins.jcc_yui_companion.board_ocr import Label, labels, parse_board
from plugin.plugins.jcc_yui_companion.capture import Frame, Window
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession, ScreenObservation
from plugin.plugins.jcc_yui_companion.local_board import BoardReading, LocalBoardReader, supplement
from plugin.plugins.jcc_yui_companion.look_feedback import LookStatus
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel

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
    monkeypatch.setattr(observation, "capture_game", lambda _: FRAME)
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
    monkeypatch.setattr(local_board, "capture_game", lambda _: FRAME)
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


@pytest.mark.parametrize("action", ["quiet", "request", "timeout"])
def test_automatic_lobby_check_yields_to_new_actions_and_slow_ocr(board, monkeypatch, action):
    reader, session = board.reader, board.session
    host = session.host
    host.ctx.images.upload = AsyncMock(return_value={"type": "image", "url": "/mock"})
    host.push_message.return_value = {"submitted": True}
    monkeypatch.setattr(observation, "check_launch_invitation", AsyncMock())
    monkeypatch.setattr(observation, "read_shared_board", AsyncMock(return_value=None))
    monkeypatch.setattr(observation, "capture_game", lambda _: FRAME)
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
    refs = ReferenceQueries(session)
    reader = session.local_board = LocalBoardReader(session, refs.catalogue)
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    monkeypatch.setattr(local_board, "foreground_board", lambda path, pid: BOARD)
    session.start_watching(time.monotonic())
    session.match_board_pid = BOARD.process_id
    return SimpleNamespace(session=session, reader=reader, coach=MatchCoach(session, refs, host.logger),
                           panel=TacticsPanel(session, refs))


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

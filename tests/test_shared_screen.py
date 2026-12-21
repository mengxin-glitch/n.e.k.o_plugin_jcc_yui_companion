import asyncio
import base64
import io
import sys
import threading
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from PIL import Image
from plugin.plugins.jcc_yui_companion import coach, companion, local_board, observation, shared_screen
from plugin.plugins.jcc_yui_companion.capture import CaptureUnavailable, Frame, Window
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.look_feedback import LookStatus
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.screen_context import SCREEN_OBSERVATION_SECONDS
from plugin.plugins.jcc_yui_companion.tool_registration import register_tools
from plugin.sdk.plugin import Ok

BOARD = Window(101, 919)
OWN = {"view": "own_board", "evidence": "自己的棋盘标记"}
CONNECTED = {"is_current": True, "is_active": True, "is_voice_mode": True}


def board_image():
    with Image.new("RGB", (640, 360), "#151827") as image, io.BytesIO() as output:
        image.paste("#c2a669", (90, 75, 540, 265))
        image.paste("#356285", (140, 140, 465, 223))
        image.save(output, "JPEG")
        return base64.b64encode(output.getvalue()).decode("ascii")


@pytest.fixture
def game(monkeypatch):
    host = Mock()
    host.push_message.return_value = {"submitted": True}
    host.ctx.images.upload = AsyncMock(return_value={"type": "image", "url": "/temporary"})
    session = CompanionSession(host)
    refs = ReferenceQueries(session)
    register_tools(host, session, refs, coach.MatchCoach(session, refs, host.logger))
    tools = {call.kwargs["name"]: call.kwargs["handler"] for call in host.register_llm_tool.call_args_list}
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    monkeypatch.setattr(session._installation, "status", AsyncMock(return_value={"status": "checking"}))
    monkeypatch.setattr(session.voice, "refresh", AsyncMock())
    monkeypatch.setattr(session.voice, "allow_automatic_reply", AsyncMock(return_value=True))
    monkeypatch.setattr(observation, "check_launch_invitation", AsyncMock())
    monkeypatch.setattr(observation, "is_current_board_window", lambda *args: True)
    session.start_watching(time.monotonic())
    api = Mock()
    api.foreground.return_value = BOARD
    api.mouse_button_down.return_value = False
    api.title.return_value = "jkchess_hd"
    api.executable.return_value = r"D:\game\jkchess_hd.exe"
    monkeypatch.setattr(shared_screen, "windows_api", lambda: api)
    monkeypatch.setattr(shared_screen, "read_connection", Mock(return_value=CONNECTED))
    record = SimpleNamespace(frame_id="frame-1", source="screen", lanlan_name="YUI", mime="image/jpeg",
                             captured_at=time.time(), image_base64=board_image())
    host.bus.frames.get = AsyncMock(return_value=Ok([record]))
    signature = shared_screen._fingerprint(record.image_base64)
    local = Mock(return_value=Frame(b"", signature, BOARD))
    monkeypatch.setattr(shared_screen, "capture_game", local)
    fallback = Mock(return_value=Frame(b"verified-window", signature, BOARD))
    monkeypatch.setattr(observation, "capture_game", fallback)
    return SimpleNamespace(host=host, session=session, refs=refs, tools=tools, record=record, local=local, fallback=fallback,
                           api=api, observer=observation.BoardObservation(host, session))


@pytest.mark.parametrize("wrapped", [True, False])
def test_sync_frame_facade_runs_off_loop_and_accepts_eager_or_wrapped_records(game, wrapped):
    event_thread = threading.get_ident()
    worker_threads = []

    async def records():
        return Ok([game.record])

    def read(**options):
        worker_threads.append(threading.get_ident())
        return records() if wrapped else Ok([game.record])

    game.host.bus.frames.get = read
    asyncio.run(game.observer.observe_board())
    assert len(worker_threads) == 1 and worker_threads[0] != event_thread
    assert game.session.screen_observation.shared_id == game.record.frame_id
    game.host.ctx.images.upload.assert_not_awaited()


def test_player_question_reads_its_shared_frame_while_speech_is_busy(game, monkeypatch):
    session = game.session
    reader = session.local_board = local_board.LocalBoardReader(session, ReferenceQueries(session).catalogue)
    reader.ocr.read = Mock(return_value={"gold": 41})
    monkeypatch.setattr(local_board, "foreground_board", lambda *args: BOARD)

    async def check():
        await session.companion(action="look", from_panel=True, details="看看装备")
        session.live.last_heard = time.monotonic()
        game.record.captured_at = time.time()
        await game.observer.observe_board()
        assert session.conversation_busy(time.monotonic())
        assert reader.task is not None
        await reader.task
        assert reader.view(time.monotonic())["gold"] == 41
        assert reader.reading.observed_at == session.screen_observation.observed_at
        assert reader.ocr.read.call_args.args[0] == base64.b64decode(game.record.image_base64)
        game.host.ctx.images.upload.assert_not_awaited()
        game.fallback.assert_not_called()
        await reader.close()

    asyncio.run(check())


@pytest.mark.parametrize("view", ["own_board", "opponent_board", "unknown"])
def test_direct_voice_question_uses_local_ocr_only_for_a_confirmed_own_frame(game, monkeypatch, view):
    reader = game.session.local_board = local_board.LocalBoardReader(game.session, ReferenceQueries(game.session).catalogue)
    reader.ocr.read = Mock(return_value={"gold": 15, "health": 63})
    monkeypatch.setattr(local_board, "foreground_board", lambda *args: BOARD)
    args = {"source": "shared", "focus": "position", "screen_context": {"view": view, "evidence": "归属标志"},
            "snapshot": {"gold": 37}}

    async def check():
        answer = await game.tools["jcc_coach"](**args)
        if view == "own_board":
            assert answer["facts"]["health"] == 63 and answer["facts"]["gold"] == 37
            await game.tools["jcc_coach"](**args)
            reader.ocr.read.assert_called_once()
            assert reader.ocr.read.call_args.args[0] == base64.b64decode(game.record.image_base64)
        else:
            reader.ocr.read.assert_not_called()
            assert "health" not in game.session.match.view(time.monotonic())[0]
        game.fallback.assert_not_called()
        game.host.ctx.images.upload.assert_not_awaited()
        await reader.close()

    asyncio.run(check())


@pytest.mark.parametrize("first_view", ["own_board", "opponent_board", "unknown"])
def test_similar_followup_frame_cannot_inherit_an_earlier_scan(game, monkeypatch, first_view):
    session = game.session
    reader = session.local_board = local_board.LocalBoardReader(session, ReferenceQueries(session).catalogue)
    reader.ocr.read = Mock(side_effect=[
        {"gold": 71, "equipment": ["反曲之弓"]},
        {"gold": 24, "equipment": ["锁子甲"]},
    ])
    monkeypatch.setattr(local_board, "foreground_board", lambda *args: BOARD)
    ask = game.tools["jcc_coach"]

    async def check():
        session.vision_since = time.time() - 2
        session.match_board_pid = BOARD.process_id
        game.record.captured_at = time.time() - 1
        await game.observer.observe_board()
        await reader.task
        first = session.screen_observation
        await ask(source="screen", observation_id=first.token, focus="position",
                  screen_context={"view": first_view, "evidence": "归属标志"})
        if first_view != "own_board":
            assert "gold" not in reader.view(time.monotonic())
            # The automatic timer may tick again while the same board is still on screen.
            monkeypatch.setattr(session, "conversation_busy", lambda now: False)
            monkeypatch.setattr(local_board, "capture_game", game.fallback)
            reader.schedule()
            if reader.task:
                await reader.task
            game.fallback.assert_not_called()
            assert "gold" not in reader.view(time.monotonic())

        # The tiny board fingerprint can stay identical across a scout or a purchase.
        game.record.frame_id, game.record.captured_at = "frame-2", time.time()
        answer = await ask(source="shared", focus="position", screen_context=OWN)
        assert answer["facts"]["gold"] == 24
        assert answer["visible_equipment"] == ["锁子甲"]
        assert reader.ocr.read.call_count == 2
        await ask(source="shared", focus="position", screen_context=OWN)
        assert reader.ocr.read.call_count == 2
        game.host.ctx.images.upload.assert_not_awaited()
        await reader.close()

    asyncio.run(check())


def test_opponent_identification_retires_an_unfinished_scan(game, monkeypatch):
    session = game.session
    reader = session.local_board = local_board.LocalBoardReader(session, ReferenceQueries(session).catalogue)
    started, release = threading.Event(), threading.Event()

    def slow(*args):
        started.set()
        release.wait(3)
        return {"gold": 71, "equipment": ["反曲之弓"]}

    reader.ocr.read = Mock(side_effect=slow)
    monkeypatch.setattr(local_board, "foreground_board", lambda *args: BOARD)

    async def check():
        await game.observer.observe_board()
        try:
            assert await asyncio.to_thread(started.wait, 2)
            answer = await game.tools["jcc_coach"](
                source="screen", observation_id=session.screen_observation.token, focus="position",
                screen_context={"view": "opponent_board", "evidence": "对手名字"},
            )
            assert answer["screen"]["view"] == "opponent_board"
        finally:
            release.set()
        await reader.task
        assert reader.reading is None
        assert reader.view(time.monotonic()) == {"status": "waiting"}
        assert not session.match.view(time.monotonic())[0]
        await reader.close()

    asyncio.run(check())


def test_clarifying_an_unknown_board_reenables_local_scans(game, monkeypatch):
    session = game.session
    session.match_board_pid = BOARD.process_id
    reader = session.local_board = local_board.LocalBoardReader(session, ReferenceQueries(session).catalogue)
    reader.ocr.read = Mock(return_value={"gold": 24})
    monkeypatch.setattr(local_board, "foreground_board", lambda *args: BOARD)
    monkeypatch.setattr(local_board, "capture_game", game.fallback)
    monkeypatch.setattr(session, "conversation_busy", lambda now: False)

    async def check():
        ask = game.tools["jcc_coach"]
        unknown = await ask(source="shared", focus="position", screen_context={"view": "unknown"})
        assert unknown["status"] == "view_required"
        reader.schedule()
        assert reader.task is None
        confirmed = await ask(source="shared", focus="position", screen_context=OWN, snapshot={"gold": 27})
        assert confirmed["facts"]["gold"] == 27
        await reader.schedule()
        assert reader.view(time.monotonic())["gold"] == 24
        assert session.match.view(time.monotonic())[0]["gold"] == 27
        await reader.close()

    asyncio.run(check())


def test_shared_question_does_not_wait_for_slow_ocr_or_write_its_late_result(game, monkeypatch):
    reader = game.session.local_board = local_board.LocalBoardReader(game.session, ReferenceQueries(game.session).catalogue)
    release = threading.Event()

    def slow(*args):
        release.wait(3)
        return {"health": 61}

    reader.ocr.read = Mock(side_effect=slow)
    monkeypatch.setattr(local_board, "foreground_board", lambda *args: BOARD)

    async def check():
        try:
            answer = await asyncio.wait_for(game.tools["jcc_coach"](
                source="shared", focus="position", screen_context=OWN, snapshot={"gold": 37},
            ), timeout=1)
            assert answer["facts"]["gold"] == 37 and "health" not in answer["facts"]
            assert reader.task and not reader.task.done()
        finally:
            release.set()
        await reader.task
        assert "health" not in game.session.match.view(time.monotonic())[0]
        await reader.close()

    asyncio.run(check())


def test_voice_gets_item_candidates_while_full_ocr_is_running(game, monkeypatch):
    from plugin.plugins.jcc_yui_companion import board_icons, catalogue

    session = game.session
    reader = session.local_board = local_board.LocalBoardReader(session, game.refs.catalogue)
    season = catalogue.Season("测试", "19", "S20", "19.19.2", "", {})
    rows = {"1": {"name": "反曲之弓", "type": "基础装备", "picture": "https://game.gtimg.cn/images/lol/act/jkzlk/bow.png"}}
    monkeypatch.setattr(reader.catalogue, "cached_season", lambda: season)
    monkeypatch.setattr(reader.catalogue, "cached_rows", lambda key: rows if key == "equipurl" else {})
    monkeypatch.setattr(local_board, "load_icons", AsyncMock(return_value={"反曲之弓": b"a" * 108}))
    started, release = threading.Event(), threading.Event()

    def slow(*_args, **_kwargs):
        started.set()
        release.wait(3)
        return [], None

    reader.ocr.engine = slow
    monkeypatch.setattr(local_board, "foreground_board", lambda *_: BOARD)
    monkeypatch.setattr(board_icons, "item_bar_icons", lambda *_: ["反曲之弓", "反曲之弓"])

    async def check():
        await reader.refresh_icons()
        try:
            answer = await asyncio.wait_for(game.tools["jcc_coach"](
                source="shared", focus="equipment", screen_context=OWN,
                snapshot={"components": ["反曲之弓", "反曲之弓"]},
            ), timeout=1)
            assert started.is_set() and not reader.task.done()
            assert answer["item_bar"] == ["反曲之弓", "反曲之弓"]
            assert answer["rules"]["priority"] == "equipment_clarify"
            assert "components" not in answer["facts"]
            assert "item_bar" not in reader.view(time.monotonic())
            assert not session.match.view(time.monotonic())[0]
        finally:
            release.set()
            await reader.task
        assert reader.view(time.monotonic())["item_bar"] == ["反曲之弓", "反曲之弓"]
        game.host.ctx.images.upload.assert_not_awaited()
        await reader.close()

    asyncio.run(check())


@pytest.mark.parametrize("requested", [True, False])
def test_host_frame_gets_one_number_and_no_second_upload(game, requested):
    async def check():
        if requested:
            await game.session.companion(action="look", from_panel=True, details="看一下装备")
            game.record.captured_at = time.time()
        await game.observer.observe_board()
        current = game.session.screen_observation
        assert current.shared_id == "frame-1" and current.requested == requested
        assert game.host.bus.frames.get.await_args.kwargs["filter"] == {"source": "screen"}
        assert game.host.bus.frames.get.await_args.kwargs["max_count"] == 1
        game.host.ctx.images.upload.assert_not_awaited()
        game.fallback.assert_not_called()
        game.local.assert_called_once_with("", game.session.capture_scope(), fingerprint_only=False)
        parts = game.host.push_message.call_args.kwargs["parts"]
        assert len(parts) == 1 and current.token in parts[0]["text"] and "共享画面" in parts[0]["text"]
        state = await game.session.companion(action="status", from_panel=True)
        assert state["last_board_source"] == "shared" and "frame-1" not in str(state)
        assert game.record.image_base64 not in str(state)

    asyncio.run(check())


@pytest.mark.parametrize("bad", [
    {"source": "camera"}, {"source": "plugin"}, {"source": "user"}, {"source": "unknown"},
    {"lanlan_name": "Other"}, {"frame_id": ""}, {"mime": "image/png"},
    {"captured_at": 1}, {"captured_at": float("nan")}, {"captured_at": time.time() + 600},
    {"image_base64": "broken"}, {"image_base64": "A" * (1024 * 1024 + 1)},
], ids=["camera", "plugin", "user", "unknown", "other-role", "no-id", "png", "expired", "nan", "future",
        "broken", "oversize"])
def test_untrusted_frames_only_allow_normal_authorized_window_fallback(game, bad):
    vars(game.record).update(bad)
    asyncio.run(game.observer.observe_board())
    game.host.ctx.images.upload.assert_awaited_once_with(b"verified-window", mime="image/jpeg", timeout=3.0)
    assert not game.session.screen_observation.shared_id
    assert game.host.push_message.call_count == 1


@pytest.mark.parametrize("early", [True, False])
def test_mismatched_sharing_reuses_only_the_local_frame_from_this_tick(game, early):
    frame = Frame(b"current-window", bytes(336), BOARD)
    game.local.return_value = frame
    session = game.session
    if early:
        session.next_watch = time.monotonic() + 40
        session.last_frame = bytes([130] * 336)
        session.local_board = Mock()
    asyncio.run(game.observer.observe_board())
    game.local.assert_called_once()
    game.fallback.assert_not_called()
    if early:
        session.local_board.schedule.assert_called_once()
        assert session.local_board.schedule.call_args.args == (frame,)
        game.host.ctx.images.upload.assert_not_awaited()
        game.host.push_message.assert_not_called()
    else:
        game.host.ctx.images.upload.assert_awaited_once_with(frame.jpeg, mime="image/jpeg", timeout=3.0)
        assert not session.screen_observation.shared_id


@pytest.mark.parametrize("issue", ["dark", "moved", "paused", "retired"])
def test_failed_shared_check_does_not_start_a_second_capture_or_leak_pixels(game, issue):
    def fail(*args, **kwargs):
        if issue == "dark":
            raise CaptureUnavailable(LookStatus.DARK_FRAME)
        if issue == "moved":
            game.api.foreground.return_value = Window(15, 18)
        if issue == "paused":
            game.session.set_mode("quiet")
        if issue == "retired":
            game.session.retire_capture()
        return Frame(b"do-not-send", bytes(336), BOARD)

    game.local.side_effect = fail
    asyncio.run(game.observer.observe_board())
    game.local.assert_called_once()
    game.fallback.assert_not_called()
    game.host.ctx.images.upload.assert_not_awaited()
    game.host.push_message.assert_not_called()


def test_direct_voice_comparison_keeps_only_fingerprints_and_never_sends_a_second_image(game):
    asyncio.run(game.tools["jcc_coach"](source="shared", screen_context=OWN, snapshot={"gold": 37}))
    game.local.assert_called_once_with("", game.session.capture_scope(), fingerprint_only=True)
    game.fallback.assert_not_called()
    game.host.ctx.images.upload.assert_not_awaited()


@pytest.mark.parametrize("case", ["mouse", "hidden", "other_pid", "launcher", "other_role", "voice_off", "quiet"])
def test_do_not_read_shared_pixels_while_out_of_scope(game, case):
    if case == "mouse":
        game.api.mouse_button_down.return_value = True
    elif case == "hidden":
        game.api.foreground.return_value = None
    elif case == "other_pid":
        game.session.match_board_pid = 777
    elif case == "launcher":
        game.api.title.return_value = "金铲铲之战PC版"
        game.api.executable.return_value = r"D:\金铲铲之战PC版.exe"
    elif case == "other_role":
        shared_screen.read_connection.return_value = {**CONNECTED, "is_current": False}
    elif case == "voice_off":
        shared_screen.read_connection.return_value = {**CONNECTED, "is_voice_mode": False}
    else:
        game.session.set_mode("quiet")
    result = asyncio.run(game.tools["jcc_coach"](source="shared", screen_context=OWN, snapshot={"gold": 90}))
    assert result["status"] == ("waiting_for_window" if case == "other_pid" else "shared_unavailable")
    game.host.bus.frames.get.assert_not_awaited()
    game.host.ctx.images.upload.assert_not_awaited()
    assert game.session.match.view(time.monotonic())[0] == {}


def test_same_role_main_port_change_during_frame_read_discards_the_old_board(game, monkeypatch):
    monkeypatch.setitem(sys.modules, "config", SimpleNamespace(MAIN_SERVER_PORT=48911))
    game.record.lanlan_name = None

    async def change_host(**_):
        sys.modules["config"].MAIN_SERVER_PORT = 49311
        return Ok([game.record])

    game.host.bus.frames.get.side_effect = change_host
    result = asyncio.run(game.tools["jcc_coach"](source="shared", screen_context=OWN, snapshot={"gold": 90}))
    assert result["status"] == "shared_unavailable"
    game.host.bus.frames.get.assert_awaited_once()
    game.local.assert_not_called()
    assert game.session.match.view(time.monotonic())[0] == {}


@pytest.mark.parametrize("case", ["different_window", "switch", "unavailable", "timeout", "paused", "new_match", "before_watch"])
def test_failing_frame_validation_cannot_write_a_voice_snapshot(game, case, monkeypatch):
    if case == "different_window":
        game.local.return_value = Frame(b"", bytes([20] * 336), BOARD)
    elif case == "switch":
        game.api.foreground.side_effect = [BOARD, None]
    elif case == "unavailable":
        game.host.bus.frames = None
    elif case == "timeout":
        monkeypatch.setattr(shared_screen, "READ_TIMEOUT", 0.02)

        async def never(**kwargs):
            await asyncio.Event().wait()

        game.host.bus.frames.get.side_effect = never
    elif case == "before_watch":
        game.record.captured_at = game.session.vision_since - 0.01
    else:
        async def changed(**kwargs):
            await game.session.companion(action="quiet" if case == "paused" else "new_match")
            return [game.record]

        game.host.bus.frames.get.side_effect = changed
    result = asyncio.run(game.tools["jcc_coach"](source="shared", screen_context=OWN, snapshot={"gold": 90}))
    assert result["status"] == "shared_unavailable" and game.session.screen_observation is None
    assert not game.session.match.view(time.monotonic())[0]


def test_shared_voice_turn_without_role_field_reuses_one_frame_and_preserves_enemy_boundary(game):
    game.record.lanlan_name = None
    ask = game.tools["jcc_coach"]

    async def check():
        answer = await ask(source="shared", focus="position", screen_context=OWN,
                           snapshot={"gold": 37, "round": "3-2", "board": [{"name": "金克丝"}]})
        assert answer["status"] == "ok" and answer["facts"]["gold"] == 37
        revision = game.session.match_revision
        second = await ask(source="shared", focus="position", screen_context=OWN, snapshot={"gold": 99})
        assert game.session.match_revision == revision and second["facts"]["gold"] == 37
        game.record.frame_id, game.record.captured_at = "frame-2", time.time()
        enemy = await ask(source="shared", focus="position",
                          screen_context={"view": "opponent_board", "evidence": "对手名字"},
                          snapshot={"gold": 77, "board": [{"name": "安妮"}]})
        assert enemy["screen"]["view"] == "opponent_board"
        assert enemy["facts"]["board"] == [{"name": "金克丝"}] and enemy["facts"]["gold"] == 37
        game.host.ctx.images.upload.assert_not_awaited()
        game.host.push_message.assert_not_called()

    asyncio.run(check())


@pytest.mark.parametrize("first", ["voice", "automatic", "numbered"])
def test_same_frame_equipment_question_replaces_the_previous_topic_without_rewriting_the_board(game, first):
    ask = game.tools["jcc_coach"]
    follow = game.tools["jcc_companion"]

    async def equipment(_facts, request, **_):
        item = request["options"][0]
        reason = "需要攻速。" if item == "羊刀" else "需要暴击。"
        return ({"actions": [{"item": item, "champion": "金克丝"}]},
                {"priority": "equipment_pick", "next": f"{item}给金克丝。", "reason": reason})

    game.refs.equipment_reference = AsyncMock(side_effect=equipment)

    async def check():
        request = {"source": "shared", "screen_context": OWN, "focus": "equipment"}
        if first != "voice":
            if first == "numbered":
                await game.session.companion(action="look", from_panel=True)
                game.record.captured_at = time.time()
            await game.observer.observe_board()
            request.update(source="screen", observation_id=game.session.screen_observation.token)
        await ask(**request, equipment={"options": ["羊刀"]}, snapshot={"round": "3-2", "gold": 37})
        current = game.session.screen_observation
        revision = game.session.match_revision
        if first == "automatic":
            assert not game.session.last_decision and not current.requested
        second = await ask(source="shared", focus="equipment", screen_context=OWN,
                           equipment={"options": ["无尽"]}, snapshot={"gold": 99})
        assert "无尽" in second["rules"]["next"]
        assert game.session.match_revision == revision and second["facts"]["gold"] == 37
        assert game.session.screen_observation is current
        assert "暴击" in (await follow(action="follow_up", follow_up="why"))["next"]
        assert "无尽" in (await follow(action="follow_up", follow_up="recipient"))["next"]
        request, question = game.session.match.equipment_request({"follow_up": "item"}, time.monotonic())
        assert not question and request["options"] == ["无尽"]
        game.host.ctx.images.upload.assert_not_awaited()
        assert game.host.push_message.call_count == (0 if first == "voice" else 1)

    asyncio.run(check())


@pytest.mark.parametrize("already_analyzed", [False, True])
def test_voice_question_on_an_automatic_scout_frame_answers_once_and_remembers_the_threat(game, already_analyzed):
    ask = game.tools["jcc_coach"]
    enemy = {"view": "opponent_board", "evidence": "正在侦察对手", "opponent_units": [{"name": "金克丝"}]}
    game.refs.advice = AsyncMock(return_value={
        "status": "ok", "next": "前排考虑反甲。", "threat_summary": "对面金克丝带了羊刀。",
    })

    async def check():
        await game.observer.observe_board()
        observation = game.session.screen_observation
        if already_analyzed:
            await ask(source="screen", observation_id=observation.token, focus="position", screen_context=enemy)
            assert game.session.pending_tip
        result = await ask(source="shared", focus="position", screen_context=enemy, snapshot={"gold": 99})
        assert "event_response" not in result and not result["events"]
        assert "gold" not in result["facts"]
        assert not game.session.pending_tip and not game.session.event_narration.view()["pending_count"]
        why = await game.tools["jcc_companion"](action="follow_up", follow_up="why")
        assert "羊刀" in why["next"]
        assert not observation.requested
        game.refs.advice.assert_awaited_once()
        game.host.push_message.assert_called_once()
        game.host.ctx.images.upload.assert_not_awaited()

    asyncio.run(check())


def test_new_voice_equipment_answer_supersedes_a_queued_craft_tip_on_the_same_frame(game):
    ask = game.tools["jcc_coach"]

    async def equipment(_facts, request, **_):
        item = request.get("options", ["羊刀"])[0]
        return ({"actions": [{"item": item, "champion": "金克丝", "availability": "craft", "location": "board"}]},
                {"priority": "equipment_pick", "next": f"先合{item}给金克丝。"})

    game.refs.equipment_reference = AsyncMock(side_effect=equipment)

    async def check():
        await game.observer.observe_board()
        current = game.session.screen_observation
        initial = await ask(source="screen", observation_id=current.token, focus="auto", screen_context=OWN,
                            snapshot={"round": "3-2", "health": 65, "gold": 40,
                                      "components": ["弓", "大棒"], "board": [{"name": "金克丝"}]})
        assert game.session.pending_tip and "羊刀" in game.session.pending_tip.decision.action
        second = await ask(source="shared", focus="equipment", screen_context=OWN, equipment={"options": ["无尽"]})
        assert "无尽" in second["rules"]["next"]
        assert not game.session.pending_tip and not game.session.event_narration.view()["pending_count"]
        game.session.settle_tip(tuple(initial["events"]), time.monotonic())
        answer = await game.tools["jcc_companion"](action="follow_up", follow_up="repeat")
        assert "无尽" in answer["next"]

    asyncio.run(check())


def test_early_checks_skip_duplicates_and_only_trigger_for_major_changes(game):
    async def check():
        await game.observer.observe_board()
        assert game.host.push_message.call_count == 1
        game.session.next_shared_check = 0
        await game.observer.observe_board()
        assert game.host.push_message.call_count == 1
        game.session.next_shared_check = 0
        game.record.frame_id, game.record.captured_at = "new", time.time()
        game.session.last_frame = bytes([15] * 336)
        await game.observer.observe_board()
        assert game.host.push_message.call_count == 2
        await game.observer.observe_board()
        assert game.host.push_message.call_count == 2
        game.session.next_shared_check = 0
        game.host.bus.frames.get.return_value = []
        await game.observer.observe_board()
        game.fallback.assert_not_called()
        game.host.ctx.images.upload.assert_not_awaited()

    asyncio.run(check())


def test_large_shop_changes_trigger_early_checks_and_small_animations_do_not():
    board = bytes([60] * 336)
    assert shared_screen.major_change(board[:-48] + bytes([95] * 48), board)
    assert not shared_screen.major_change(board[:-3] + bytes([220] * 3), board)
    assert not shared_screen.matches_board(board[:-48] + bytes([95] * 48), board)


@pytest.mark.parametrize("blocked_at", ["frame", "ocr"])
def test_superseded_voice_read_cannot_ask_for_another_look(game, monkeypatch, blocked_at):
    session = game.session
    session.match_board_pid = BOARD.process_id
    started, release = asyncio.Event(), asyncio.Event()
    finish_ocr = threading.Event()

    async def delayed_frame(**kwargs):
        started.set()
        await release.wait()
        return [game.record]

    async def check():
        loop = asyncio.get_running_loop()

        def delayed_ocr(*args):
            loop.call_soon_threadsafe(started.set)
            finish_ocr.wait(3)
            return {"gold": 71}

        if blocked_at == "frame":
            game.host.bus.frames.get.side_effect = delayed_frame
        else:
            reader = session.local_board = local_board.LocalBoardReader(session, ReferenceQueries(session).catalogue)
            reader.ocr.read = delayed_ocr
            monkeypatch.setattr(local_board, "foreground_board", lambda *args: BOARD)
        ask = game.tools["jcc_coach"]
        first = asyncio.create_task(ask(source="shared", focus="position", screen_context=OWN, snapshot={"gold": 71}))
        try:
            await asyncio.wait_for(started.wait(), 1)
            if blocked_at == "frame":
                newer = SimpleNamespace(**vars(game.record))
                newer.frame_id, newer.captured_at = "frame-2", time.time()
                game.host.bus.frames.get.side_effect = None
                game.host.bus.frames.get.return_value = [newer]
                latest = await ask(source="shared", focus="position", screen_context=OWN, snapshot={"gold": 24})
            else:
                latest = await ask(source="player", focus="position", snapshot={"gold": 24})
            assert latest["facts"]["gold"] == 24
        finally:
            release.set()
            finish_ocr.set()
        old = await first
        if session.local_board:
            await session.local_board.task
            assert session.local_board.reading is None
            await session.local_board.close()
        else:
            assert session.screen_observation.shared_id == "frame-2"
        assert old["status"] == "cancelled"
        assert "jcc_companion" not in old["answer_guide"] and "facts" not in old
        assert session.pending_look is None and session.match.view(time.monotonic())[0]["gold"] == 24
        assert session.live.view(time.monotonic())["in_progress"] == 0
        game.host.ctx.images.upload.assert_not_awaited()
        game.host.push_message.assert_not_called()

    asyncio.run(check())


@pytest.mark.parametrize("followup", ["fresh_frame", "player_update", "explicit_look"])
def test_new_question_resolves_only_implicit_board_retries(game, followup):
    session = game.session
    session.match_board_pid = BOARD.process_id
    ask = game.tools["jcc_coach"]

    async def check():
        if followup == "explicit_look":
            await session.companion(action="look", from_panel=True, details="看一下前排")
        else:
            game.host.bus.frames.get.return_value = []
            first = await ask(source="shared", focus="lineup", screen_context=OWN)
            assert first["status"] == "waiting_for_window"
        pending = session.pending_look
        await game.tools["jcc_companion"](action="status")
        assert session.pending_look is pending
        if followup == "fresh_frame":
            game.record.captured_at = time.time()
            game.host.bus.frames.get.return_value = [game.record]
            latest = await ask(source="shared", focus="position", screen_context=OWN, snapshot={"gold": 24})
        else:
            latest = await ask(source="player", focus="position", snapshot={"gold": 24})
        assert latest["status"] == "ok" and latest["facts"]["gold"] == 24
        if followup == "explicit_look":
            assert session.pending_look is pending and pending.question == "看一下前排"
            return
        assert session.pending_look is None
        await game.observer.observe_board()
        game.fallback.assert_not_called()
        game.host.ctx.images.upload.assert_not_awaited()
        game.host.push_message.assert_not_called()

    asyncio.run(check())


def test_fresh_shared_answer_wins_while_fallback_upload_is_in_flight(game):
    session = game.session
    session.match_board_pid = BOARD.process_id
    ask = game.tools["jcc_coach"]
    started, release = asyncio.Event(), asyncio.Event()

    async def upload(*args, **kwargs):
        started.set()
        await release.wait()
        return {"type": "image", "url": "/temporary"}

    async def check():
        game.host.bus.frames.get.return_value = []
        await ask(source="shared", focus="lineup", screen_context=OWN)
        game.host.ctx.images.upload.side_effect = upload
        fallback = asyncio.create_task(game.observer.observe_board())
        try:
            await asyncio.wait_for(started.wait(), 1)
            game.record.captured_at = time.time()
            game.host.bus.frames.get.return_value = [game.record]
            latest = await ask(source="shared", focus="position", screen_context=OWN, snapshot={"gold": 24})
        finally:
            release.set()
            await fallback
        assert latest["status"] == "ok" and latest["facts"]["gold"] == 24
        assert session.screen_observation.shared_id == game.record.frame_id
        assert session.pending_look is None and not session.capturing
        game.host.push_message.assert_not_called()

    asyncio.run(check())


def test_completed_fallback_does_not_prompt_another_capture_during_shared_recheck(game):
    session = game.session
    session.match_board_pid = BOARD.process_id
    ask = game.tools["jcc_coach"]

    async def deliver_fallback(**kwargs):
        await game.observer.observe_board()
        return [game.record]

    async def check():
        game.host.bus.frames.get.return_value = []
        await ask(source="shared", focus="lineup", screen_context=OWN)
        game.host.bus.frames.get.side_effect = deliver_fallback
        latest = await ask(source="shared", focus="position", screen_context=OWN, snapshot={"gold": 24})
        assert latest["status"] == "waiting_for_window"
        assert "jcc_companion" not in latest["answer_guide"]
        assert session.pending_look is None and session.waiting_for_analysis(time.monotonic())
        assert not session.match.view(time.monotonic())[0]
        game.host.ctx.images.upload.assert_awaited_once()
        game.host.push_message.assert_called_once()
        assert "position" in game.host.push_message.call_args.kwargs["parts"][0]["text"]

    asyncio.run(check())


@pytest.mark.parametrize("issue", ["missing_id", "wrong_id", "expired", "no_frame"])
def test_rejected_frame_reports_reason_without_retaining_ids_or_changing_facts(game, issue):
    async def check():
        await game.observer.observe_board()
        session = game.session
        current = session.screen_observation
        token = current.token
        if issue == "expired":
            current.observed_at -= SCREEN_OBSERVATION_SECONDS + 1
        elif issue == "no_frame":
            session.screen_observation = None
        elif issue == "wrong_id":
            token = "older-frame"
        else:
            token = ""
        answer = await game.tools["jcc_coach"](
            source="screen", observation_id=token, screen_context=OWN, snapshot={"gold": 91},
        )
        assert answer["status"] == "expired" and answer["observation_issue"] == issue
        recent = session.live.view(time.monotonic())["recent"][-1]
        assert recent["observation_issue"] == issue
        assert current.token not in str(recent) and "older-frame" not in str(recent)
        assert not session.match.view(time.monotonic())[0]

    asyncio.run(check())


@pytest.mark.parametrize("manual", [False, True])
def test_unacknowledged_voice_fallback_stops_blocking_watch_after_the_frame_expires(game, manual, monkeypatch):
    session = game.session
    session.match_board_pid = BOARD.process_id
    game.host.bus.frames.get.return_value = []
    ask = game.tools["jcc_coach"]

    async def check():
        if manual:
            await session.companion(action="look", from_panel=True)
        else:
            result = await ask(source="shared", focus="equipment", screen_context=OWN)
            assert result["status"] == "waiting_for_window"
        await game.observer.observe_board()
        first = session.screen_observation
        assert first and first.requested and session.look_result == LookStatus.SENT
        assert session.waiting_for_analysis(session.look_ack_deadline)
        assert session.look_result == LookStatus.ACK_TIMEOUT
        assert session.waiting_for_analysis(first.observed_at + SCREEN_OBSERVATION_SECONDS)
        now = first.observed_at + SCREEN_OBSERVATION_SECONDS + 1
        clock = SimpleNamespace(monotonic=lambda: now)
        monkeypatch.setattr(observation, "time", clock)
        monkeypatch.setattr(companion, "time", clock)
        await game.observer.observe_board()
        game.host.ctx.images.upload.assert_awaited_once()
        if manual:
            assert session.look_result == LookStatus.ACK_TIMEOUT
            assert session.screen_observation is first
            return
        assert not session.waiting_for_analysis(now)
        assert session.look_result is None
        now = session.next_watch
        await game.observer.observe_board()
        game.host.ctx.images.upload.assert_awaited_once()
        now = session.next_watch
        game.fallback.return_value = Frame(b"new-board", bytes([245] * 336), BOARD)
        await game.observer.observe_board()
        assert game.host.ctx.images.upload.await_count == 2
        assert not session.screen_observation.requested
        late = await ask(source="screen", focus="equipment", observation_id=first.token,
                         screen_context=OWN, snapshot={"gold": 91})
        assert late["status"] == "expired"
        assert not session.match.view(time.monotonic())[0]

    asyncio.run(check())


@pytest.mark.parametrize("stop", ["quiet", "new_match", "expiry", "deliver"])
def test_stale_voice_frame_queues_one_bounded_board_retry(game, stop):
    game.session.match_board_pid = BOARD.process_id
    game.host.bus.frames.get.return_value = []

    async def check():
        ask = game.tools["jcc_coach"]
        args = {"source": "shared", "focus": "lineup", "screen_context": OWN, "snapshot": {"gold": 91}}
        assert (await ask(**args))["status"] == "waiting_for_window"
        request = game.session.pending_look
        assert request.shared_retry
        deadline = request.expires_at
        assert (await ask(**{**args, "focus": "position"}))["status"] == "waiting_for_window"
        assert request is game.session.pending_look
        assert request.expires_at == deadline and "position" in request.question
        assert not game.session.match.view(time.monotonic())[0]
        if stop == "expiry":
            game.session.expire_watch(game.session.watch_until)
        elif stop != "deliver":
            await game.session.companion(action=stop)
        await game.observer.observe_board()
        assert game.session.pending_look is None
        if stop == "deliver":
            game.host.ctx.images.upload.assert_awaited_once()
            assert game.host.push_message.call_args.kwargs["coalesce_key"] == "jcc-look"
            assert not game.session.screen_observation.shared_id
        else:
            game.host.ctx.images.upload.assert_not_awaited()

    asyncio.run(check())


def test_augment_voice_question_uses_the_shared_frame_and_preserves_missing_slot(game, monkeypatch):
    from plugin.plugins.jcc_yui_companion.catalogue import Season

    reader = game.session.local_board = local_board.LocalBoardReader(game.session, game.refs.catalogue)
    season = Season("测试", "19", "S20", "19.19.2", "", {"hexurl": "test"})
    rows = {"1": {"name": "护盾", "level": "2", "desc": "获得护盾"},
            "2": {"name": "经济", "level": "2", "desc": "每回合获得金币"}}
    monkeypatch.setattr(reader.catalogue, "cached_season", lambda: season)
    monkeypatch.setattr(reader.catalogue, "cached_rows", lambda key: rows if key == "hexurl" else {})
    monkeypatch.setattr(reader.catalogue, "tables", AsyncMock(return_value=(season, {"hexurl": rows}, {"status": "ok"})))
    monkeypatch.setattr(local_board, "foreground_board", lambda *args: BOARD)
    cards = [{"slot": 1, "name": "护盾", "rarity": "金色"}, {"slot": 3, "name": "经济", "rarity": "金色"}]
    reader.ocr.read = Mock(return_value={"round": "4-2", "augment_cards": cards})

    async def check():
        args = {"source": "shared", "focus": "augment", "screen_context": {"view": "own_augment_panel"}}
        first = await game.tools["jcc_coach"](**args)
        assert first["augment_cards"] == cards and first["rules"]["partial_panel"]
        assert "option_index" not in first["rules"]
        again = await game.tools["jcc_coach"](**args)
        assert again["rules"] == first["rules"]
        reader.ocr.read.assert_called_once()
        game.fallback.assert_not_called()
        game.host.ctx.images.upload.assert_not_awaited()
        await reader.close()

    asyncio.run(check())

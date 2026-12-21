import asyncio
import io
import json
import threading
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import numpy as np
import pytest
from figure_fixtures import board_image, piece
from PIL import Image
from plugin.plugins.jcc_yui_companion import YuiJccCompanion, board_figures, board_ocr, local_board
from plugin.plugins.jcc_yui_companion.board_figures import Body, FigureBook, FigureEncoder, FigureFrame
from plugin.plugins.jcc_yui_companion.board_wearers import health_bars
from plugin.plugins.jcc_yui_companion.capture import Frame, Window
from plugin.plugins.jcc_yui_companion.catalogue import Season
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession, ScreenObservation
from plugin.plugins.jcc_yui_companion.local_board import LocalBoardReader
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel

WINDOW = Window(5, 19)
FINGERPRINT = bytes([80] * 336)
NAMES = ("安妮", "布隆", "金克丝", "扎克", "莉莉娅", "梅尔")
HEROES = {str(101 + i): {"name": name, "showHeroTag": 1, "heroType": 0, "price": 2}
          for i, name in enumerate(NAMES)}
SEASON = Season("测试", "19", "S20", "19.19.2", "", {})


def png(image):
    with io.BytesIO() as out:
        image.save(out, "PNG")
        return out.getvalue()


def detected(value, x, y):
    return ([[x, y], [x + 48, y], [x + 48, y + 22], [x, y + 22]], value, .99)


HUD = [detected("3-2", 604, 15), detected("金币40", 610, 562)]


def frame(*bodies):
    return FigureFrame(time.monotonic(), FINGERPRINT, "3-2", bodies, NAMES)


def body(angle=0, x=20):
    return Body(x, 27, np.array([np.cos(angle), np.sin(angle)]))


def test_real_model_moved_dimmed_rotated_compressed_and_unseen():
    pytest.importorskip("onnxruntime")
    encoder, book = FigureEncoder(), FigureBook()
    assert encoder.self_test() == "ready"

    def read(kinds, **options):
        with board_image(kinds, **options) as image:
            bodies = encoder.scan(image, health_bars(image))
        assert len(bodies) == len(kinds)
        assert all(b.vector.shape == (768,) and np.isclose(np.linalg.norm(b.vector), 1) for b in bodies)
        book.observe(frame(*bodies))

    read(range(6))
    assert not book.frame.matches
    for i, name in enumerate(NAMES):
        assert book.confirm(book.frame.token, i, name)
    kinds = [4, 0, 1, 3, 5, 2, 6, 7]
    for options in ({"angle": 18}, {"jpeg": 80}, {"brightness": .82}, {"scale": .91}):
        read(kinds, shift=58, **options)
        assert book.frame.matches == {i: NAMES[k] for i, k in enumerate(kinds[:6])}
        assert len(book.samples) == 6


def test_untextured_edges_item_rows_overlaps_and_scan_limit():
    encoder = FigureEncoder()
    with board_image([None]) as empty:
        assert not encoder.prepare(empty, health_bars(empty))
        empty.paste("red", (225, 198, 274, 215))
        assert not encoder.prepare(empty, health_bars(empty))
    with board_image([0]) as image:
        assert not encoder.prepare(image, [])
        assert not encoder.prepare(image, [(0, 195, 49), (231, 560, 49)])
        assert not encoder.prepare(image, [(230, 195, 49), (234, 221, 49)])
    with board_image([0] * 18) as image:
        assert len(encoder.prepare(image, health_bars(image))) == 12
    with Image.new("RGB", (800, 800)) as image:
        assert not encoder.prepare(image, [(235, 195, 49)])
    assert encoder.session is None


def test_staggered_rows_keep_visible_centers_and_skip_direct_occlusion():
    encoder = FigureEncoder()
    with board_image([0]) as image:
        tile = piece(3)
        image.paste(tile, (262, 273), tile)
        image.paste("#101426", (270, 242, 319, 250))
        image.paste("#ed8e27", (272, 244, 317, 248))
        bars = health_bars(image)
        assert len(bars) == 2
        crops = encoder.prepare(image, bars)
        assert [(x, y) for x, y, _ in crops] == [(20, 26), (23, 34)]
        assert crops[0][-1].getpixel((207, 90)) == (124, 116, 104)
        for _, _, crop in crops:
            crop.close()
        assert not encoder.prepare(image, [(230, 195, 49), (235, 235, 49)])


def test_darkening_ground_shadow_cannot_become_a_second_bar():
    with board_image([None]) as image:
        for row, gray in enumerate((145, 138, 110, 82, 76, 74, 74, 70, 68, 71)):
            image.paste((gray, gray, gray), (233, 261 + row, 275, 262 + row))
        assert health_bars(image) == [(230, 195, 49)]


@pytest.mark.parametrize("size", [(1280, 720), (1024, 576), (960, 540), (853, 480)])
@pytest.mark.parametrize("ground", ["#172237", "#313351"])
def test_dark_board_bars_recover_figure_centers_without_gear_or_ownership(size, ground):
    with board_image([0, 1, 2], ground=ground) as original:
        image = original.resize(size, Image.Resampling.LANCZOS)
    data = io.BytesIO()
    image.save(data, "JPEG", quality=84)
    with Image.open(io.BytesIO(data.getvalue())) as compressed:
        extras = []
        assert not health_bars(compressed, figure_only=extras)
        assert not health_bars(compressed)
        assert len(extras) == 3
        crops = FigureEncoder().prepare(compressed, extras)
        assert len(crops) == 3
        for (x, y, crop), expected in zip(sorted(crops), (20, 31, 42)):
            assert abs(x - expected) <= 1 and abs(y - 26) <= 1
            crop.close()


@pytest.mark.parametrize("pattern", ["flat", "text", "gray", "long", "outside", "noise", "normal"])
def test_bright_decorations_and_duplicate_rims_do_not_add_positions(pattern):
    with board_image([0] if pattern == "normal" else [], ground="#789481" if pattern == "normal" else "#182338") as image:
        if pattern != "normal":
            y = 52 if pattern == "outside" else 256
            width = 128 if pattern == "long" else 49
            if pattern != "flat":
                image.paste("#101426", (530, y, 530 + width, y + 8))
            image.paste("#dedede" if pattern == "gray" else "#ee9d37", (532, y + 2, 528 + width, y + 6))
            if pattern == "text":
                for x in range(535, 575, 6):
                    image.paste("#172259", (x, y + 2, x + 4, y + 6))
            if pattern == "noise":
                for x in range(532, 576, 2):
                    image.paste("#43e7ff", (x, y + 2, x + 1, y + 6))
        extras = []
        bars = health_bars(image, figure_only=extras)
        assert len(bars) == int(pattern == "normal")
        assert not extras


def test_self_test_verifies_reidentification_and_can_recover(monkeypatch):
    encoder = FigureEncoder()
    encode = Mock(side_effect=[body().vector, body(2).vector, body().vector, body().vector])
    monkeypatch.setattr(encoder, "_encode", encode)
    assert encoder.self_test() == "unavailable"
    assert encoder.self_test() == "ready"
    assert encode.call_count == 4


def test_exact_pixel_reuse_keeps_fresh_positions_but_discards_changed_pixels(monkeypatch):
    encoder = FigureEncoder()
    count = Mock(return_value=body().vector)
    monkeypatch.setattr(encoder, "_encode", count)
    with board_image([0, 0]) as first, board_image([0, 1], shift=15) as second:
        originals = encoder.scan(first, health_bars(first))
        assert count.call_count == 1
        moved = encoder.encode(encoder.prepare(second, health_bars(second)), originals)
        assert count.call_count == 2
        assert moved[0].x != originals[0].x and moved[0] is not originals[0]
        assert moved[0].crop_key == originals[0].crop_key and moved[1].crop_key != originals[1].crop_key
        assert "crop_key" not in repr(moved)


def test_two_close_names_abstain_and_correction_wins():
    book = FigureBook()
    book.observe(frame(body(), body(.35, 60)))
    token = book.frame.token
    assert book.confirm(token, 0, "安妮") and book.confirm(token, 1, "布隆")
    book.observe(frame(body(.175)))
    assert not book.frame.matches and len(book.samples) == 2
    assert not book.confirm(token, 0, "安妮")
    for i, name in [(-1, "布隆"), (True, "布隆"), (1, "布隆"), (0, "非赛季角色")]:
        assert not book.confirm(book.frame.token, i, name)
    book.clear()
    book.observe(frame(body()))
    assert book.confirm(book.frame.token, 0, "布隆")
    assert book.confirm(book.frame.token, 0, "安妮")
    assert book.frame.positions() == [{"x": 20, "y": 27, "confirmed": "安妮"}]
    book.observe(frame(body(.04, 60)))
    assert book.frame.matches == {0: "安妮"} and len(book.samples) == 1
    assert "array" not in repr(book.frame)


def test_color_can_support_shape_but_never_identifies_a_unit_alone():
    book = FigureBook()
    red, blue = np.eye(2)
    book.observe(frame(Body(20, 25, body().vector, red)))
    assert book.confirm(book.frame.token, 0, "安妮")
    book.observe(frame(Body(25, 40, body(.52).vector, red), Body(30, 40, body(.52).vector, blue),
                       Body(35, 40, body(.52).vector), Body(40, 40, body(1.2).vector, red),
                       Body(45, 40, body(.1).vector, blue)))
    assert book.frame.matches == {0: "安妮"}
    book._remember(0, "布隆", manual=False)
    assert [s.name for s in book.samples] == ["安妮"]


def test_thin_downscaled_bar_can_locate_body_but_cannot_supply_gear():
    with Image.new("RGB", (1600, 900), "#718599") as image:
        image.paste("#101426", (450, 260, 510, 270))
        image.paste("#e9b72b", (452, 263, 508, 269))
        image.paste("#273048", (450, 270, 492, 271))
        extras = []
        assert not health_bars(image, figure_only=extras)
        assert extras == [(450, 271, 60)]
        assert not health_bars(image)


@pytest.mark.parametrize("issue", ["missing", "corrupt", "runtime"])
def test_model_failure_does_not_block_ocr(monkeypatch, tmp_path, issue):
    model = tmp_path / "test.onnx"
    if issue == "runtime":
        monkeypatch.setitem(__import__("sys").modules, "onnxruntime", None)
    else:
        monkeypatch.setattr(board_figures, "MODEL", model)
        if issue == "corrupt":
            with model.open("wb") as file:
                file.truncate(24451943)
    reader, encoder = board_ocr.BoardOCR(), FigureEncoder()
    reader.engine = Mock(return_value=(HUD, None), text_rec=None)
    values = reader.read(png(board_image([0])), HEROES, {}, {}, on_figures=encoder.scan)
    assert values == {"round": "3-2", "gold": 40}
    assert encoder.status == "unavailable" and encoder.session is None
    assert not encoder.scan(None, [])


@pytest.mark.parametrize("mode", ["reference", "lobby", "augments", "no_catalogue", "no_hud", "round_only"])
def test_non_board_frames_skip_inference(mode):
    reader, capture = board_ocr.BoardOCR(), Mock()
    data = list(HUD)
    if mode == "lobby":
        data += [detected("大厅", 85, 18), detected("商城", 369, 18), detected("藏品", 543, 18),
                 detected("开始游戏", 1124, 667)]
    elif mode == "reference":
        data += [detected("阵容详情", 41, 40)]
    elif mode in ("augments", "no_catalogue"):
        data += [detected("选择强化符文", 616, 78)]
    else:
        data = HUD[:1] if mode == "round_only" else []
    reader.engine = Mock(return_value=(data, None), text_rec=None)
    augments = {"a": {"name": "经济强化"}} if mode == "augments" else None
    result = reader.read(png(board_image([0])), HEROES, {}, {}, on_figures=capture, augments=augments)
    if mode in ("augments", "no_catalogue"):
        assert result == {"augment_cards": [], "round": "3-2"}
    capture.assert_not_called()


@pytest.fixture
def game(monkeypatch):
    host = Mock()
    session = CompanionSession(host)
    refs = ReferenceQueries(session)
    reader = session.local_board = LocalBoardReader(session, refs.catalogue)
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    monkeypatch.setattr(local_board, "foreground_board", lambda *_: WINDOW)
    monkeypatch.setattr(reader.catalogue, "cached_season", lambda: SEASON)
    monkeypatch.setattr(reader.catalogue, "cached_rows", lambda key: HEROES if key == "herourl" else {})
    session.start_watching(time.monotonic())
    session.match_board_pid = WINDOW.process_id
    reader.ocr.engine = Mock(return_value=(HUD, None), text_rec=None)
    # Keep timing/authorization tests independent of optional inference packages.
    monkeypatch.setattr(reader.encoder, "_encode", lambda crop: body().vector)
    return SimpleNamespace(session=session, reader=reader, coach=MatchCoach(session, refs, host.logger),
                           panel=TacticsPanel(session, refs), host=host)


async def scan(game, *, shift=0, finish=True):
    reader, session = game.reader, game.session
    captured = Frame(png(board_image([0], shift=shift)), FINGERPRINT, WINDOW)
    now = time.monotonic()
    session.screen_observation = ScreenObservation("sample", now, requested=True, fingerprint=FINGERPRINT)
    await reader.schedule(captured, captured_at=now, requested=True)
    if finish:
        await reader.finish_timer_scan()
        assert reader.figures.frame is not None
    return now


def report(game, *, view="own_board", markers=None, board=None, stage="3-2"):
    marker = {"x": 20, "y": 27, "name": "安妮"}
    return game.coach.coach(
        source="screen", observation_id="sample", focus="position",
        screen_context={"view": view, "evidence": "本人棋盘", "wearers": markers if markers is not None else [marker]},
        snapshot={"round": stage, "board": board or [{"name": "安妮"}], "board_complete": True},
    )


def test_ocr_finishes_before_slow_encoding_and_pairs_first_vision_reply(game, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(game.reader.encoder, "_encode", lambda _: release.wait(4) and body().vector)

    async def check():
        session, reader = game.session, game.reader
        try:
            await asyncio.wait_for(scan(game, finish=False), timeout=2)
            assert reader.reading.values["gold"] == 40 and reader.figures.frame is None
            assert reader.wearer_positions(session.screen_observation, time.monotonic()) == [(20, 26)]
            assert await reader.self_test() == "busy"
            assert (await report(game))["status"] == "ok"
            assert not reader.figures.samples
        finally:
            release.set()
        await reader.finish_timer_scan()
        assert [s.name for s in reader.figures.samples] == ["安妮"]

    asyncio.run(check())


def test_late_vision_reply_teaches_only_its_own_capture_across_two_local_passes(game):
    async def check():
        reader, session = game.reader, game.session
        await scan(game)
        original = reader.figures.frame
        for shift in (128, 256):
            reader.next_scan = 0
            await reader.schedule(Frame(png(board_image([1], shift=shift)), b"x" * 336, WINDOW))
            await reader.finish_timer_scan()
        current = reader.figures.frame
        assert current is not original and current.bodies[0].x == 40
        assert reader._figure_for_reply == (session.screen_observation, original)
        reply = await report(game)
        assert not reply.get("unit_candidates")
        assert len(reader.figures.samples) == 1 and reader.figures.samples[0].body is original.bodies[0]
        assert reader.figures.frame is current and not current.matches and not current.labels
        assert reader._figure_for_reply is None
        assert game.panel.state()["figures"]["positions"] == [{"x": 40, "y": 26}]
        assert game.panel.state()["scan"]["figures"] == {"frames": 3, "positions": 3, "candidates": 0, "delayed_pair": 1}
        assert not reader.confirm_figure(original.token, 0, "布隆", time.monotonic())
        assert not reader.matching(FINGERPRINT, time.monotonic())
        session.host.ctx.images.upload.assert_not_called()
        session.host.push_message.assert_not_called()

    asyncio.run(check())


@pytest.mark.parametrize("change", ["different", "round", "lobby", "choices", "reference", "quiet",
                                    "other_board", "expired", "missing", "another_request", "forgotten"])
def test_late_vision_reply_cannot_cross_a_board_boundary(game, change):
    async def check():
        reader, session = game.reader, game.session
        await scan(game)
        original = reader.figures.frame
        observation = session.screen_observation
        if change == "forgotten":
            assert reader.confirm_figure(original.token, 0, "安妮", time.monotonic())
            assert reader.figures.forget("安妮")
        boundary = {"round": {"round": "3-3"}, "choices": {"round": "3-2", "augment_cards": []},
                    "lobby": {"lobby": True}, "reference": {"reference": True}, "missing": {}}
        if change in boundary:
            reader.ocr.read = Mock(return_value=boundary[change])
        reader.next_scan = 0
        await reader.schedule(Frame(png(board_image([1], shift=150)), b"x" * 336, WINDOW))
        await reader.finish_timer_scan()
        now = time.monotonic()
        observation.screen = {"view": "own_board"}
        if change == "different":
            observation.fingerprint = b"y" * 336
        elif change == "another_request":
            session.screen_observation = ScreenObservation("other", observation.observed_at, fingerprint=FINGERPRINT)
        elif change == "other_board":
            observation.screen["view"] = "opponent_board"
        elif change == "quiet":
            session.set_mode("quiet")
        elif change == "expired":
            now += local_board.READING_TTL + .1
        reader.locate_figures(observation, [{"name": "安妮", "x": 20, "y": 26}], [{"name": "安妮"}], "3-2", now)
        assert not reader.figures.samples
        reader.clear()
        assert not reader._figure_for_reply

    asyncio.run(check())


def test_manual_confirm_correction_and_transfer_to_moved_unit_without_fact_write(game):
    async def check():
        session, reader = game.session, game.reader
        now = await scan(game)
        panel = game.panel.state()["figures"]
        assert panel["known"] == 0 and panel["positions"] == [{"x": 20, "y": 26}]
        assert "vector" not in json.dumps(panel)
        assert not reader.view(now, for_chat=True).get("unit_candidates")
        for name in ("布隆", "安妮"):
            result = await YuiJccCompanion.tactics_identify(game, panel["token"], 0, name)
            assert result.is_ok()
        assert game.panel.state()["figures"]["known"] == 1
        assert "board" not in session.match.view(now)[0]
        await game.coach.coach(source="player", focus="position", snapshot={"gold": 37})
        assert reader.figures.frame is None and len(reader.figures.samples) == 1
        now = await scan(game, shift=256)
        assert not reader.confirm_figure(panel["token"], 0, "布隆", now)
        assert game.panel.state()["figures"]["positions"][0]["name"] == "安妮"
        assert not reader.view(now, for_chat=True).get("unit_candidates")
        result = await game.coach.coach(
            source="screen", observation_id="sample", focus="position",
            screen_context={"view": "own_board", "evidence": "本人棋盘"}, snapshot={"round": "3-2"},
        )
        assert result["unit_candidates"] == [{"x": 40, "y": 26, "name": "安妮"}]
        assert "board" not in result["facts"] and len(reader.figures.samples) == 1
        assert not reader.view(now + 7, for_chat=True).get("unit_candidates")
        assert reader.figure_panel(now + 7, 100)["live_until_ms"] < 100000
        assert not reader.figure_panel(now + 25, 100)

    asyncio.run(check())


def test_opening_dock_during_ocr_preserves_only_explicitly_held_positions(game, monkeypatch):
    async def check():
        reader = game.reader
        now = await scan(game)
        token = reader.figures.frame.token
        started, finish = threading.Event(), threading.Event()

        def slow(*args, **kwargs):
            started.set()
            finish.wait(3)
            return {"round": "3-2", "gold": 56}

        reader.ocr.read = slow
        reader.next_scan = 0
        job = reader.schedule(Frame(b"other", b"r" * 336, WINDOW))
        try:
            assert await asyncio.to_thread(started.wait, 2)
            assert reader.edit_figures(token, "hold", "", time.monotonic())
            monkeypatch.setattr(local_board, "foreground_board", lambda *_: None)
        finally:
            finish.set()
        await job
        panel = game.panel.state()
        assert panel["scan"]["reason"] == "window"
        assert panel["figures"]["token"] == token and panel["figures"]["held"]
        assert "gold" not in panel["local_board"] and not reader.figures.frame
        assert reader.confirm_figure(token, 0, "安妮", time.monotonic())
        assert not reader.figure_panel(now + 25, 100)
        assert not reader.view(time.monotonic(), for_chat=True).get("unit_candidates")

    asyncio.run(check())


def test_pin_binds_original_body_across_newer_scan_until_explicit_release(game):
    async def check():
        reader = game.reader
        await scan(game)
        first = reader.figures.frame
        assert (await YuiJccCompanion.tactics_figure_edit(game, first.token, "hold")).is_ok()
        now = await scan(game, shift=256)
        latest = reader.figures.frame
        assert first is not latest and reader.figures.held is first
        assert reader.figure_panel(now, 123)["token"] == first.token
        assert reader.figure_panel(now, 123)["held"]
        assert reader.figure_panel(now, 123)["positions"] == [{"x": 20, "y": 26}]
        assert not reader.confirm_figure(latest.token, 0, "布隆", now)
        assert reader.confirm_figure(first.token, 0, "安妮", now)
        assert not latest.labels and not latest.matches
        assert reader.figures.samples[0].body is first.bodies[0]
        assert reader.view(now, for_chat=True).get("unit_candidates") is None
        assert not reader.edit_figures(latest.token, "release", "", now)
        assert reader.edit_figures(first.token, "release", "", now)
        assert reader.figure_panel(now, 123)["token"] == latest.token
        assert not reader.confirm_figure(first.token, 0, "布隆", now)
        assert reader.figure_panel(now, 123)["positions"] == [{"x": 40, "y": 26}]
        assert "crop_key" not in json.dumps(game.panel.state()["figures"])

    asyncio.run(check())


@pytest.mark.parametrize("case", ["enemy", "quiet", "new_round", "new_match", "age", "player_update",
                                  "season", "roster", "lobby", "reference", "augment"])
def test_pin_is_scoped_and_never_extends_label_deadline(game, case, monkeypatch):
    async def check():
        session, reader = game.session, game.reader
        now = await scan(game)
        token = reader.figures.frame.token
        assert reader.edit_figures(token, "hold", "", now)
        if case == "enemy":
            session.screen_observation.screen = {"view": "opponent_board"}
        elif case == "quiet":
            session.set_mode("quiet")
        elif case == "new_match":
            session.reset_match()
        elif case == "age":
            assert reader.edit_figures(token, "hold", "", now + 23)
            now += 24.1
        elif case == "season":
            monkeypatch.setattr(reader.catalogue, "cached_season", lambda: None)
        elif case == "player_update":
            await game.coach.coach(source="player", focus="position", snapshot={"gold": 37})
        elif case == "roster":
            session.screen_observation.match_round = "4-1"
        else:
            values = {"new_round": {"round": "3-3"}, "lobby": {"lobby": True}, "reference": {"reference": True},
                      "augment": {"round": "3-2", "augment_cards": []}}[case]
            reader.ocr.read = Mock(return_value=values)
            await scan(game, finish=False)
            now = time.monotonic()
        assert not reader.confirm_figure(token, 0, "布隆", now)
        assert reader.figures.held is None and not reader.figures.samples

    asyncio.run(check())


def test_forget_is_scoped_and_blocks_relearning_until_manual_confirmation(game):
    async def check():
        reader = game.reader
        now = await scan(game)
        frame = reader.figures.frame
        assert reader.confirm_figure(frame.token, 0, "安妮", now)
        assert not reader.edit_figures(frame.token, "forget", "安妮", now)
        assert reader.edit_figures(frame.token, "hold", "", now)
        assert not reader.edit_figures("x"*24, "forget", "安妮", now)
        assert not reader.edit_figures(frame.token, "forget", "布隆", now)
        assert not reader.edit_figures(frame.token, "reset", "", now)
        assert not reader.edit_figures(frame.token, "release", "布隆", now)
        assert (await YuiJccCompanion.tactics_figure_edit(game, frame.token, "forget", name="安妮")).is_ok()
        assert not frame.labels and not frame.matches and not reader.figures.samples
        assert reader.edit_figures(frame.token, "release", "", now)
        await scan(game, shift=1)
        assert (await report(game))["status"] == "ok"
        assert not reader.figures.samples and "安妮" in reader.figures.forgotten
        assert reader.confirm_figure(reader.figures.frame.token, 0, "安妮", time.monotonic())
        assert not reader.figures.forgotten
        assert reader.figure_panel(time.monotonic(), 100)["learned"] == ["安妮"]
        assert not (await YuiJccCompanion.tactics_figure_edit(game, frame.token, "forget", name="安妮")).is_ok()
        game.session.reset_match()
        assert not reader.figures.forgotten and not reader.figures.samples

    asyncio.run(check())


def test_forget_preserves_unrelated_units_and_both_frame_positions():
    book = FigureBook()
    first = frame(body(), body(1.5, 60))
    book.observe(first)
    assert book.confirm(first.token, 0, "安妮")
    assert book.confirm(first.token, 1, "布隆")
    book.held = first
    second = frame(body(1.5, 20), body(0, 60))
    book.observe(second)
    assert second.matches == {0: "布隆", 1: "安妮"}
    assert book.forget("安妮")
    assert first.labels == {1: "布隆"} and second.matches == {0: "布隆"}
    assert book.known() == ["布隆"]
    assert len(first.positions()) == len(second.positions()) == 2


@pytest.mark.parametrize("mode", ["catalogue", "bars", "obscured"])
def test_unavailable_body_diagnostic_only_on_active_recent_boards(game, monkeypatch, mode):
    async def check():
        reader = game.reader
        if mode == "catalogue":
            monkeypatch.setattr(reader.catalogue, "cached_rows", lambda _: {})
        image = board_image([None] if mode == "obscured" else [])
        now = time.monotonic()
        await reader.schedule(Frame(png(image), FINGERPRINT, WINDOW), captured_at=now, requested=True)
        panel = reader.figure_panel(now, 100)
        assert panel["status"] == mode and panel.keys() == {"status", "until_ms"}
        assert reader.figure_panel(now + 14, 100) is None
        assert "figures" not in reader.view(now, for_chat=True)
        game.session.set_mode("quiet")
        assert reader.figure_panel(now, 100) is None

    asyncio.run(check())


@pytest.mark.parametrize("issue", ["ok", "pixels", "timestamp", "position", "duplicate", "board", "round",
                                   "unknown", "opponent_board", "own_combat", "reference", "own_augment_panel"])
def test_only_verified_unique_current_board_markers_can_teach(game, issue):
    async def check():
        await scan(game)
        reader, observation = game.reader, game.session.screen_observation
        kwargs = {}
        if issue == "pixels":
            observation.fingerprint = b"x" * 336
        elif issue == "timestamp":
            observation.observed_at -= .1
        elif issue in ("position", "duplicate"):
            marker = {"x": 80 if issue == "position" else 20, "y": 26, "name": "安妮"}
            kwargs["markers"] = [marker] * (2 if issue == "duplicate" else 1)
        elif issue == "board":
            kwargs["board"] = [{"name": "布隆"}]
        elif issue == "round":
            kwargs["stage"] = "3-3"
        elif issue != "ok":
            kwargs["view"] = issue
        result = await report(game, **kwargs)
        if issue == "ok":
            assert result["status"] == "ok" and not result.get("unit_candidates")
            assert [(s.name, s.manual) for s in reader.figures.samples] == [("安妮", False)]
        else:
            assert not reader.figures.samples

    asyncio.run(check())


@pytest.mark.parametrize("issue", ["quiet", "new_match", "outcome", "expire", "change_role", "season", "newer", "timestamp",
                                   "fingerprint", "wrong_round", "blocked", "enemy", "combat", "expired", "pending", "closed"])
def test_bad_context_cannot_relabel_old_image(game, monkeypatch, issue):
    async def check():
        session, reader = game.session, game.reader
        now = await scan(game)
        token = reader.figures.frame.token
        assert reader.confirm_figure(token, 0, "安妮", now)
        if issue in ("quiet", "new_match"):
            await session.companion(action=issue)
        elif issue == "outcome":
            session.record_events([{"type": "match_loss"}], now)
        elif issue == "expire":
            session.expire_watch(session.watch_until)
        elif issue == "change_role":
            game.host.config.dump = AsyncMock(return_value={"companion": {"role_name": "Alice"}})
            assert await session.load_settings()
        elif issue == "season":
            monkeypatch.setattr(reader.catalogue, "cached_season", lambda: Season("换季", "19", "S21", "20.1", "", {}))
        elif issue == "newer":
            session.screen_observation.observed_at += .01
        elif issue == "timestamp":
            now -= .01
        elif issue == "fingerprint":
            session.screen_observation.fingerprint = b"x" * 336
        elif issue == "wrong_round":
            session.screen_observation.match_round = "3-1"
        elif issue == "blocked":
            session.screen_observation.local_read_blocked = True
        elif issue in ("enemy", "combat"):
            session.screen_observation.screen = {"view": "own_combat" if issue == "combat" else "opponent_board"}
        elif issue == "expired":
            now += 25
        elif issue == "pending":
            session.pending_look = Mock()
        elif issue == "closed":
            await reader.close()
        assert not reader.confirm_figure(token, 0, "布隆", now)
        if issue in ("quiet", "new_match", "outcome", "expire", "change_role", "closed"):
            assert not reader.figures.samples

    asyncio.run(check())

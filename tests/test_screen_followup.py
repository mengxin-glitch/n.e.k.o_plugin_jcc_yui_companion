import asyncio
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from plugin.plugins.jcc_yui_companion import coach, companion
from plugin.plugins.jcc_yui_companion.companion import CompanionSession, ScreenObservation
from plugin.plugins.jcc_yui_companion.look_feedback import LookStatus
from plugin.plugins.jcc_yui_companion.screen_context import SCREEN_OBSERVATION_SECONDS
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel

OWN_BOARD = {"view": "own_board", "evidence": "玩家确认自己的棋盘"}
OPPONENT_BOARD = {
    "view": "opponent_board",
    "evidence": "玩家确认正在侦察",
    "opponent_units": [{"name": "金克丝", "stars": 2}],
}
WIN_SCREEN = {
    "view": "own_result", "evidence": "结算页标为本人的一行显示最终名次",
    "result_owner": "marked_self_row", "placement_text": "第１名",
}


def setup_screen(monkeypatch):
    clock = SimpleNamespace(now=100.0)
    monkeypatch.setattr(coach, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(companion, "time", SimpleNamespace(monotonic=lambda: clock.now))
    session = CompanionSession(Mock())
    refs = Mock()
    refs.catalogue.cached_season.return_value = None
    reviewer = coach.MatchCoach(session, refs, Mock())
    session.screen_observation = ScreenObservation("current", clock.now, requested=True)
    session.mark_look_sent(clock.now)
    return clock, session, reviewer


def test_lobby_look_does_not_ask_for_ownership_or_record_a_board(monkeypatch):
    clock, session, reviewer = setup_screen(monkeypatch)
    result = asyncio.run(reviewer.coach(
        source="screen", observation_id="current", screen_context={"view": "lobby"},
        snapshot={"round": "3-2", "gold": 55, "health": 0},
    ))
    assert result["status"] == "lobby" and "question" not in result["rules"]
    assert session.look_result == LookStatus.READ
    assert session.match.view(clock.now)[0] == {}
    assert not session.recent_events and not session.match_outcome


@pytest.mark.parametrize("changed", [
    {"placement_text": "胜利"}, {"placement_text": "第11名"}, {"placement_text": "第二名"},
    {"placement_text": 1}, {"result_owner": "opponent"}, {"evidence": ""},
    {"result_owner": None}, {"opponent_units": [{"name": "金克丝"}]},
])
def test_unclear_result_never_announces_a_win(monkeypatch, changed):
    _, session, reviewer = setup_screen(monkeypatch)
    result = asyncio.run(reviewer.coach(
        source="screen", observation_id="current", screen_context=WIN_SCREEN | changed,
    ))
    assert result["status"] == "view_required"
    assert not session.reaction and not session.recent_events
    assert session.event_narration.view()["pending_count"] == 0


def test_requested_win_uses_the_current_reply_and_discards_tactical_fields(monkeypatch):
    clock, session, reviewer = setup_screen(monkeypatch)
    result = asyncio.run(reviewer.coach(
        source="screen", observation_id="current", screen_context=WIN_SCREEN,
        snapshot={"health": 0, "gold": 42, "round": "5-1"},
    ))
    assert result["atmosphere"]["tone"] == "cheer"
    assert session.match.view(clock.now)[0] == {}
    assert session.event_narration.view()["pending_count"] == 0
    assert session.reaction.outcome == "match_win"


def test_stale_or_conflicting_results_cannot_replace_a_player_report(monkeypatch):
    clock, session, reviewer = setup_screen(monkeypatch)
    args = dict(source="screen", observation_id="current", screen_context=WIN_SCREEN)

    async def check():
        clock.now += 1
        await reviewer.coach(snapshot={"round": "4-1"})
        assert (await reviewer.coach(**args))["status"] == "expired"
        session.screen_observation = ScreenObservation("current", clock.now)
        await session.companion(action="reaction", outcome="match_loss")
        assert (await reviewer.coach(**args))["status"] == "view_required"
        await reviewer.coach(snapshot={"health": 12})
        assert session.match_outcome == "match_loss" and not session.recent_events
        clock.now += SCREEN_OBSERVATION_SECONDS + 1
        assert (await reviewer.coach(**args))["status"] == "expired"

    asyncio.run(check())


def test_player_correction_retires_a_pending_elimination_and_restores_upgrades(monkeypatch):
    clock, session, reviewer = setup_screen(monkeypatch)
    session.mode = "watching"
    session.watch_until = clock.now + 500

    async def check():
        session.match.update({"health": 20}, "screen", clock.now - 1)
        session.screen_observation = ScreenObservation("zero", clock.now)
        await reviewer.coach(source="screen", observation_id="zero", screen_context=OWN_BOARD, snapshot={"health": 0})
        assert session.event_narration.view()["pending_count"] == 1
        clock.now += 1
        corrected = await reviewer.coach(snapshot={"health": 18, "level": 7})
        assert not corrected["events"] and session.match_outcome is None
        assert session.event_narration.view()["pending_count"] == 0
        clock.now += 36
        session.screen_observation = ScreenObservation("next", clock.now)
        await reviewer.coach(source="screen", observation_id="next", screen_context=OWN_BOARD, snapshot={"level": 8})
        assert session.recent_events[0]["type"] == "level_up"

    asyncio.run(check())


def test_same_screen_can_follow_up_without_writing_again_and_expires_next_round(monkeypatch):
    clock, session, reviewer = setup_screen(monkeypatch)
    args = {"source": "screen", "observation_id": "current"}

    async def check():
        first = await reviewer.coach(focus="position", screen_context=OWN_BOARD, snapshot={
            "round": "4-2", "gold": 26, "board": [{"name": "金克丝"}],
        }, **args)
        assert first["status"] == "ok" and first["screen"]["visible_board"] == [{"name": "金克丝"}]
        assert session.look_result == LookStatus.READ

        clock.now += 3
        await reviewer.coach(snapshot={"gold": 22})
        revision = session.match_revision
        again = await reviewer.coach(focus="position", snapshot={"gold": 99}, **args)
        assert again["status"] == "ok" and again["facts"]["gold"] == 22
        assert session.match_revision == revision and again["screen"] == first["screen"]

        clock.now += 1
        await reviewer.coach(snapshot={"round": "4-3"})
        later = await reviewer.coach(focus="position", screen_context=OWN_BOARD, **args)
        assert later["status"] == "expired"

    asyncio.run(check())


@pytest.mark.parametrize("view", ["own_board", "own_combat"])
def test_confirmed_screen_streak_reaches_coach_and_panel_but_scouting_cannot_replace_it(monkeypatch, view):
    clock, session, reviewer = setup_screen(monkeypatch)
    panel = TacticsPanel(session, reviewer.references)
    monkeypatch.setattr("plugin.plugins.jcc_yui_companion.tactics.time", coach.time)

    async def read(token, screen, snapshot):
        clock.now += 1
        session.screen_observation = ScreenObservation(token, clock.now, requested=True)
        return await reviewer.coach(
            focus="position", observation_id=token, source="screen", screen_context=screen, snapshot=snapshot,
        )

    async def check():
        context = {"view": view, "evidence": "玩家确认自己的画面", "own_units": [{"name": "娑娜"}]}
        first = await read("win", context, {"round": "3-2", "win_streak": 5})
        assert first["facts"]["win_streak"] == panel.state()["facts"]["win_streak"] == 5
        second = await read("loss", context, {"round": "3-3", "loss_streak": 1})
        assert second["facts"]["loss_streak"] == 1 and second["facts"]["win_streak"] == 0
        await read("enemy", OPPONENT_BOARD, {"win_streak": 7})
        assert panel.state()["facts"] == {"round": "3-3", "loss_streak": 1, "win_streak": 0}

    asyncio.run(check())


def test_enemy_board_cannot_replace_the_players_lineup_when_asked_again(monkeypatch):
    clock, session, reviewer = setup_screen(monkeypatch)
    assert session.match.update({"round": "4-2", "board": ({"name": "娑娜"},)}, "player", clock.now - 1)

    async def check():
        args = {"source": "screen", "observation_id": "current", "focus": "position"}
        first = await reviewer.coach(screen_context=OPPONENT_BOARD, **args)
        again = await reviewer.coach(screen_context=OWN_BOARD, snapshot={"board": [{"name": "金克丝"}]}, **args)
        assert first["rules"]["priority"] == "scouting"
        assert again["status"] == "view_required"
        assert again["screen"] == {"view": "unknown"}
        assert session.match.view(clock.now)[0]["board"] == [{"name": "娑娜"}]
        clock.now += SCREEN_OBSERVATION_SECONDS + 1
        assert (await reviewer.coach(screen_context=OPPONENT_BOARD, **args))["status"] == "expired"

    asyncio.run(check())


@pytest.mark.parametrize("requested", [True, False])
def test_only_automatic_screens_schedule_separate_event_narration(monkeypatch, requested):
    clock, session, reviewer = setup_screen(monkeypatch)
    session.mode = "watching"
    session.watch_until = clock.now + 30
    session.screen_observation = ScreenObservation("current", clock.now, requested=requested)
    assert session.match.update({"round": "4-2", "health": 28}, "player", clock.now - 1)

    result = asyncio.run(reviewer.coach(
        source="screen", observation_id="current", focus="position", screen_context=OWN_BOARD,
        snapshot={"round": "4-3", "health": 16},
    ))

    assert result["status"] == "ok"
    if requested:
        assert result["atmosphere"]["tone"] == "alert"
        assert "event_response" not in result
    else:
        assert "按玩家的设置处理" in result["event_response"]
        assert "本轮不要复述" in result["event_response"]
        assert "atmosphere" not in result
    assert result["events"] == list(session.recent_events)
    assert session.event_narration.view()["pending_count"] == (0 if requested else 2)


def test_scouting_view_requires_clarification_if_it_also_reports_own_units(monkeypatch):
    _, session, reviewer = setup_screen(monkeypatch)

    async def check():
        result = await reviewer.coach(
            focus="position", source="screen", observation_id="current",
            screen_context={**OPPONENT_BOARD, "own_units": [{"name": "娑娜"}]},
        )
        assert result["status"] == "view_required" and result["screen"] == {"view": "unknown"}
        assert session.screen_observation.screen is None

    asyncio.run(check())


@pytest.mark.parametrize("change", ["round_reset", "long_gap", "new_match", "watch_paused"])
def test_expired_advice_cannot_generate_events_across_a_match_boundary(monkeypatch, change):
    clock, session, reviewer = setup_screen(monkeypatch)
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    session.mode = "watching"
    session.watch_until = clock.now + 5400

    async def read(round_, stars):
        session.screen_observation = ScreenObservation("next", clock.now)
        return await reviewer.coach(
            focus="position", source="screen", observation_id="next", screen_context=OWN_BOARD,
            snapshot={"round": round_, "health": 40 if stars == 2 else 4, "board": [{"name": "金克丝", "stars": stars}]},
        )

    async def check():
        await read("4-2", 2)
        clock.now += 600 if change == "long_gap" else session.watch_interval
        assert session.match.view(clock.now)[0] == {}
        if change == "new_match":
            assert (await session.companion(action="new_match"))["mode"] == "watching"
        if change == "watch_paused":
            assert (await session.companion(action="quiet"))["mode"] == "quiet"
            assert (await session.companion(action="watch", from_panel=True))["mode"] == "watching"
        result = await read("2-1" if change == "round_reset" else "4-3", 3)
        if change == "round_reset":
            assert result["status"] == "round_confirmation" and session.match_needs_confirmation
        else:
            assert result["status"] == "ok" and not result["events"]
        assert session.event_narration.view()["pending_count"] == 0

    asyncio.run(check())


def test_unknown_view_can_be_resolved_and_early_round_prompts_for_a_new_match(monkeypatch):
    clock, session, reviewer = setup_screen(monkeypatch)
    session.match.update({"round": "4-7", "health": 10, "opening_encounter": "黄金终章"}, "player", clock.now - 1)
    tactics = TacticsPanel(session, reviewer.references)
    args = {"source": "screen", "observation_id": "current", "focus": "position"}

    async def check():
        assert (await reviewer.coach(**args))["status"] == "view_required"
        clock.now += 3
        assert session.match.update({"gold": 8}, "player", clock.now)
        new_board = await reviewer.coach(screen_context=OWN_BOARD, snapshot={"round": "2-1", "health": 100}, **args)
        assert new_board["status"] == "round_confirmation"
        assert "新一局" in new_board["rules"]["question"]
        status = await session.companion(action="status")
        assert status["match_needs_confirmation"] and status["match_confirmation_round"] == "2-1"
        assert session.screen_observation is None
        assert session.match.view(clock.now)[0] == {
            "round": "4-7", "health": 10, "gold": 8, "opening_encounter": "黄金终章",
        }
        assert (await reviewer.coach(focus="tempo"))["status"] == "match_confirmation"
        assert (await reviewer.augment_pool(round="2-1"))["status"] == "match_confirmation"
        assert tactics.state()["match_needs_confirmation"] and tactics.state()["facts"] == {}
        assert (await reviewer.coach(focus="tempo", source="example", snapshot={"health": 100}))["status"] == "ok"
        assert (await session.companion(action="start"))["mode"] == "idle"
        assert session.match_needs_confirmation

        await session.companion(action="new_match")
        assert (await reviewer.coach(snapshot={"round": "2-1"}))["facts"] == {"round": "2-1"}
        assert not (await session.companion(action="status"))["match_needs_confirmation"]

    asyncio.run(check())


def test_a_delayed_screenshot_from_an_older_round_expires_without_a_match_prompt(monkeypatch):
    clock, session, reviewer = setup_screen(monkeypatch)
    clock.now += 8
    assert session.match.update({"round": "4-3", "gold": 25}, "player", clock.now - 1)

    async def check():
        result = await reviewer.coach(
            focus="position", source="screen", observation_id="current",
            screen_context=OWN_BOARD, snapshot={"round": "4-2", "gold": 35},
        )
        assert result["status"] == "expired"
        assert not session.match_needs_confirmation
        assert session.match.view(clock.now)[0] == {"round": "4-3", "gold": 25}

    asyncio.run(check())


def test_continuing_after_a_round_misread_keeps_the_watch_interval_and_match_records(monkeypatch):
    clock, session, reviewer = setup_screen(monkeypatch)
    session.next_watch = clock.now + 80
    session.last_frame = b"last frame"
    session.match_board_pid = 10
    assert session.match.update({"round": "5-1", "gold": 25}, "player", clock.now - 1)

    async def check():
        await reviewer.coach(
            focus="position", source="screen", observation_id="current",
            screen_context=OWN_BOARD, snapshot={"round": "4-7"},
        )
        assert session.match_needs_confirmation
        await session.companion(action="resume_match")
        assert not session.match_needs_confirmation
        assert session.match_board_pid == 10
        assert session.next_watch == clock.now + 80 and session.last_frame == b"last frame"
        assert (await reviewer.coach(focus="tempo"))["facts"] == {"round": "5-1", "gold": 25}

    asyncio.run(check())


def test_combat_followup_adds_each_side_separately_without_changing_match_facts(monkeypatch):
    clock, session, reviewer = setup_screen(monkeypatch)
    session.match.update({"round": "4-2", "gold": 22}, "player", clock.now - 1)
    args = {"source": "screen", "observation_id": "current", "focus": "position"}
    combat = {"view": "own_combat", "evidence": "确认双方参与交战"}

    async def check():
        first = await reviewer.coach(screen_context={**combat, "own_units": [{"name": "金克丝"}]}, **args)
        assert first["screen"]["opponent_units"] == []
        revision = session.match_revision
        extra = {
            **combat,
            "own_units": [{"name": "金克丝", "stars": 1}],
            "opponent_units": [{"name": "金克丝", "stars": 2}, {"name": "娑娜"}],
        }
        second = await reviewer.coach(screen_context=extra, snapshot={"gold": 99}, **args)
        assert second["screen"]["own_units"] == [{"name": "金克丝", "stars": 1}]
        assert second["screen"]["opponent_units"] == [{"name": "金克丝", "stars": 2}, {"name": "娑娜"}]
        again = await reviewer.coach(screen_context=extra, **args)
        assert again["screen"] == second["screen"]
        assert again["facts"] == {"round": "4-2", "gold": 22}
        assert session.match_revision == revision
        assert first["screen"]["own_units"] == [{"name": "金克丝"}]

    asyncio.run(check())

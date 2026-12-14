import asyncio
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion import game_chat, invitation
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.reactions import MatchReaction
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel


def test_game_chat_pushes_guide_notice_and_shutdown_with_lock_free(monkeypatch):
    monkeypatch.setattr(game_chat, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(game_chat, "running_game", lambda _: ("jcc", True))
    chat = game_chat.GameChat(Mock())
    sent = []

    def push(**message):
        sent.append((message["ai_behavior"], chat._lock.locked()))
        return {"submitted": True}

    chat.host.push_message.side_effect = push
    asyncio.run(chat.refresh("YUI"))
    chat.close("YUI")
    assert sent == [("read", False), ("blind", False), ("read", False)]


@pytest.mark.parametrize("close", [False, True])
def test_reentrant_mode_change_finishes_with_the_latest_guide(close):
    chat = game_chat.GameChat(Mock())
    sent = []

    def push(**message):
        sent.append(message["parts"][0]["text"])
        if len(sent) == 1 and not chat._lock.locked():
            if close:
                chat.close("YUI")
            else:
                chat.select("daily", "YUI")
        return {"submitted": True}

    chat.host.push_message.side_effect = push
    chat.select("game", "YUI")
    chat.select("daily", "YUI")
    assert sent == [game_chat.game_guide(game_chat.ANY_GAME), game_chat.DAILY_CHAT_GUIDE]


def test_invitation_hud_can_reenter_after_card_is_attached(monkeypatch):
    monkeypatch.setattr(invitation, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(invitation, "windows_api", Mock())
    session = CompanionSession(Mock())
    session.launch.number = 1
    session.launch.poll = Mock(return_value=True)
    session.host.ctx.create_card = AsyncMock()
    seen = []

    def push(**message):
        seen.append((session.lock.locked(), session.invitation.card, session.invitation.card_pending))

    session.host.push_message.side_effect = push
    asyncio.run(invitation.check_launch_invitation(session.host, session, 2.0))
    assert seen == [(False, session.host.ctx.create_card.return_value, False)]


@pytest.mark.parametrize("action", ["lineup_question", "reaction_delivery"])
@pytest.mark.parametrize("change", ["newer", "new_match", "exit"])
def test_tactics_only_records_the_latest_delivery_in_this_match(action, change):
    session = CompanionSession(Mock())
    session.mode = "quiet"
    panel = TacticsPanel(session, Mock())
    panel.references.catalogue.cached_season.return_value = None
    panel.lineups = {"mode": "browse", "entries": [{"name": "test", "lineup_id": "1"}]}
    session.reaction = MatchReaction("battle_loss", session.persona_id)
    locked = []

    def ask(question):
        if action == "lineup_question":
            panel.ask_about_lineup("1", question)
        else:
            panel.ask_for_reaction()

    def push(**message):
        locked.append(session.lock.locked())
        if len(locked) == 1 and not locked[0]:
            if change == "exit":
                session.pause_for_game_exit()
                return {"submitted": True}
            if change == "new_match":
                with session.lock:
                    session.reset_match()
                    session.reaction = MatchReaction("battle_loss", session.persona_id)
                return {"submitted": True}
            ask("newer")
            return {"submitted": False}
        return {"submitted": True}

    session.host.push_message.side_effect = push
    ask("older")
    assert locked == ([False, False] if change == "newer" else [False])
    delivery = panel.state()[action]
    if change != "newer":
        assert delivery is None
        assert session.voice.view({}, time.monotonic())["activity"] == "idle"
    else:
        assert session.voice.view({}, time.monotonic())["activity"] == "waiting"
        assert delivery["submitted"] is True
        if action == "lineup_question":
            assert delivery["question"] == "newer"

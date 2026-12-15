import asyncio
import ntpath
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion import YuiJccCompanion, game_chat, game_process, game_profiles
from plugin.plugins.jcc_yui_companion.capture import RENDERER_EXECUTABLE, normalize_executable
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.live_dialogue import REPLY_GRACE_SECONDS, STILL_WORKING, LiveDialogue
from plugin.plugins.jcc_yui_companion.observation import BoardObservation
from plugin.plugins.jcc_yui_companion.prompts import DAILY_CHAT_GUIDE
from plugin.plugins.jcc_yui_companion.tactical_dialogue import Decision


def test_profiles_accept_names_paths_and_legacy_settings():
    custom = r"D:\Games\Elden Ring\eldenring.exe"
    profiles = game_profiles.configured_profiles({
        "game_profiles": [
            {"name": "艾尔登法环", "executables": ["EldenRing.exe", custom, "notes.txt", r"..\x.exe", 3]},
            {"name": "空的", "executables": ["readme.md"]},
            {"name": "", "executables": ["Portal2.exe"]},
            "not a profile",
        ],
        "game_chat_executables": [r"E:\Other\Play.exe", "play.exe"],
    })
    by_name = {profile.name: profile for profile in profiles}
    assert profiles[0] == game_profiles.JCC_PROFILE
    assert by_name["艾尔登法环"].executables == {"eldenring.exe"}
    assert by_name["艾尔登法环"].paths == {normalize_executable(custom)}
    assert "空的" not in by_name
    assert by_name["portal2"].executables == {"portal2.exe"}
    assert by_name["play"].paths == {normalize_executable(r"E:\Other\Play.exe")} and not by_name["play"].executables
    assert "英雄联盟" in by_name
    without_common = game_profiles.configured_profiles({"auto_detect_common_games": False})
    assert without_common == (game_profiles.JCC_PROFILE,)

    assert game_profiles.find_profile(profiles, "金铲铲") == game_profiles.JCC_PROFILE
    assert game_profiles.find_profile(profiles, "《英雄联盟》").id == "lol"
    assert game_profiles.find_profile(profiles, "lol").name == "英雄联盟"
    custom_game = game_profiles.find_profile(profiles, "  空洞骑士 ")
    assert custom_game.id == "custom:空洞骑士" and not custom_game.coached
    assert game_profiles.find_profile(profiles, "custom:空洞骑士") == custom_game
    assert game_profiles.find_profile(profiles, "") is None


def test_running_game_follows_profile_order_and_checks_full_paths(monkeypatch):
    profiles = game_profiles.configured_profiles({
        "game_profiles": [{"name": "测试游戏", "executables": [r"D:\Games\Play.exe"]}],
    })
    processes = {7: "league of legends.exe", 9: "play.exe"}
    snapshot = Mock(matching=lambda names: {pid: name for pid, name in processes.items() if name in names})
    image = Mock(return_value=r"C:\Elsewhere\Play.exe")
    monkeypatch.setattr(game_process, "windows_processes", lambda: snapshot)
    monkeypatch.setattr(game_process, "windows_api", lambda: SimpleNamespace(process_executable=image))

    assert game_process.running_game(profiles) == ("lol", True)
    image.return_value = r"d:\games\play.exe"
    assert game_process.running_game(profiles) == ("user1", True)
    processes[3] = RENDERER_EXECUTABLE
    assert game_process.running_game(profiles) == ("jcc", True)
    del processes[3], processes[7]
    image.return_value = ""
    assert game_process.running_game(profiles) == (None, False)
    processes.clear()
    assert game_process.running_game(profiles) == (None, True)


@pytest.mark.parametrize("launcher_configured", [False, True])
def test_configured_jcc_process_matches_only_the_board_path(monkeypatch, launcher_configured):
    launcher = r"D:\Games\金铲铲之战PC版（Beta测试）.exe"
    board = (
        ntpath.join(r"D:\Games\game\x64\package", RENDERER_EXECUTABLE)
        if launcher_configured else r"D:\Games\renamed-board.exe"
    )
    settings = {"game_executable": launcher if launcher_configured else board}
    profiles = game_profiles.configured_profiles(settings)
    processes = {1: normalize_executable(launcher), 2: "/elsewhere/" + ntpath.basename(board)}
    snapshot = Mock(matching=lambda names: {
        pid: ntpath.basename(path).casefold()
        for pid, path in processes.items() if ntpath.basename(path).casefold() in names
    })
    monkeypatch.setattr(game_process, "windows_processes", lambda: snapshot)
    monkeypatch.setattr(
        game_process, "windows_api",
        lambda: SimpleNamespace(process_executable=processes.__getitem__),
    )

    assert game_process.running_game(profiles) == (None, True)
    processes[3] = board.upper()
    assert game_process.running_game(profiles) == ("jcc", True)
    assert game_profiles.find_profile(profiles, "金铲铲") == profiles[0]


def test_configured_real_pc_launcher_accepts_current_renderer_layout(monkeypatch):
    launcher = r"E:\Program Files\jkchess\1.0.1.24\金铲铲之战PC版（BETA测试）.exe"
    board = r"E:\Program Files\jkchess\game\x64\package\jkchess_hd.exe"
    profiles = game_profiles.configured_profiles({"game_executable": launcher})
    processes = {1: normalize_executable(launcher), 2: normalize_executable(board)}
    snapshot = Mock(matching=lambda names: {
        pid: ntpath.basename(path).casefold()
        for pid, path in processes.items()
        if ntpath.basename(path).casefold() in names
    })
    monkeypatch.setattr(game_process, "windows_processes", lambda: snapshot)
    monkeypatch.setattr(
        game_process,
        "windows_api",
        lambda: SimpleNamespace(process_executable=processes.__getitem__),
    )

    assert game_process.running_game(profiles) == ("jcc", True)
    assert normalize_executable(board) in profiles[0].paths


@pytest.mark.parametrize("board_ready", [False, True])
def test_installation_status_distinguishes_launcher_and_board_resources(monkeypatch, board_ready):
    launcher = r"E:\Program Files\jkchess\1.0.1.24\金铲铲之战PC版（BETA测试）.exe"
    board = r"E:\Program Files\jkchess\1.0.1.24\x64\package\jkchess_hd.exe"
    existing = {normalize_executable(launcher)}
    if board_ready:
        existing.add(normalize_executable(board))
    monkeypatch.setattr(game_process, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(game_process, "registry_jcc_paths", lambda: (normalize_executable(launcher),))
    monkeypatch.setattr(game_process.os.path, "isfile", lambda path: normalize_executable(path) in existing)

    status = game_process.jcc_installation_status()

    assert status["status"] == ("board_available" if board_ready else "launcher_only")
    assert status["launcher_path"] == normalize_executable(launcher)
    assert status["board_path"] == (normalize_executable(board) if board_ready else "")


def test_installation_status_ignores_uninstaller_registry_entry(monkeypatch):
    launcher = r"E:\Program Files\jkchess\1.0.1.24\金铲铲之战PC版（BETA测试）.exe"
    uninstaller = r"E:\Program Files\jkchess\game\金铲铲之战 PC版（BETA测试）卸载.exe"
    board = r"E:\Program Files\jkchess\game\x64\package\jkchess_hd.exe"
    existing = {
        normalize_executable(launcher),
        normalize_executable(uninstaller),
        normalize_executable(board),
    }
    monkeypatch.setattr(game_process, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(
        game_process,
        "registry_jcc_paths",
        lambda: (normalize_executable(uninstaller), normalize_executable(launcher)),
    )
    monkeypatch.setattr(game_process.os.path, "isfile", lambda path: normalize_executable(path) in existing)

    status = game_process.jcc_installation_status()

    assert status == {
        "status": "board_available",
        "launcher_path": normalize_executable(launcher),
        "board_path": normalize_executable(board),
    }


def test_installation_status_finds_board_after_an_old_launcher_entry(monkeypatch):
    old_launcher = normalize_executable(r"D:\Old install\金铲铲之战PC版（BETA测试）.exe")
    launcher = normalize_executable(r"E:\Program Files\jkchess\1.0.1.24\金铲铲之战PC版（BETA测试）.exe")
    board = normalize_executable(r"E:\Program Files\jkchess\game\x64\package\jkchess_hd.exe")
    existing = {old_launcher, launcher, board}
    monkeypatch.setattr(game_process, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(game_process, "registry_jcc_paths", lambda: (old_launcher, launcher))
    monkeypatch.setattr(game_process.os.path, "isfile", existing.__contains__)

    assert game_process.jcc_installation_status() == {
        "status": "board_available",
        "launcher_path": launcher,
        "board_path": board,
    }


@pytest.mark.parametrize("icon_value", ['"{}",0', '{},-3'])
def test_registry_executable_accepts_display_icon_resource_index(icon_value):
    launcher = r"E:\Program Files\jkchess\1.0.1.24\金铲铲之战PC版（BETA测试）.exe"

    assert game_process._extract_executable(icon_value.format(launcher)) == normalize_executable(launcher)


def test_configured_board_status_matches_the_process_filter(monkeypatch):
    registry_board = normalize_executable(r"E:\Game\jkchess_hd.exe")
    custom_board = normalize_executable(r"D:\Games\my-board.exe")
    existing = {registry_board, custom_board}
    monkeypatch.setattr(game_process, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(game_process, "registry_jcc_paths", lambda: (registry_board,))
    monkeypatch.setattr(game_process.os.path, "isfile", existing.__contains__)
    assert game_process.jcc_installation_status(custom_board)["board_path"] == custom_board
    existing.remove(custom_board)
    assert game_process.jcc_installation_status(custom_board)["status"] == "configured_missing"
    assert game_process.jcc_installation_status()["board_path"] == registry_board


def test_configured_launcher_survives_version_folder_change_with_a_shared_board(monkeypatch):
    old_launcher = normalize_executable(r"D:\jkchess\1.0.1.23\金铲铲之战PC版.exe")
    board = normalize_executable(r"D:\jkchess\Game\x64\package\jkchess_hd.exe")
    monkeypatch.setattr(game_process, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(game_process, "registry_jcc_paths", lambda: ())
    monkeypatch.setattr(game_process.os.path, "isfile", lambda path: path == board)
    assert game_process.jcc_installation_status(old_launcher)["board_path"] == board


def session_with_clock(monkeypatch, settings=None):
    clock = SimpleNamespace(now=0.0, game=None, certain=True)
    host = Mock()
    host.push_message.return_value = {"submitted": True}
    host.config.set = AsyncMock()
    host.config.dump = AsyncMock(return_value={"companion": settings or {}})
    monkeypatch.setattr(game_chat, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(game_chat, "time", SimpleNamespace(monotonic=lambda: clock.now))
    monkeypatch.setattr(game_chat, "running_game", lambda _: (clock.game, clock.certain))
    session = CompanionSession(host)
    asyncio.run(session.load_settings())
    return clock, session


def pushed(session, key):
    return [
        call.kwargs["parts"][0]["text"] for call in session.host.push_message.call_args_list
        if call.kwargs["coalesce_key"] == key
    ]


def test_auto_mode_switches_between_games_and_names_the_game(monkeypatch):
    clock, session = session_with_clock(monkeypatch)

    async def poll(now, game, certain=True):
        clock.now, clock.game, clock.certain = now, game, certain
        return await session.game_chat.refresh(session.role)

    async def check():
        assert await poll(0, None) is None
        entered = await poll(2, "lol")
        assert entered.after == "lol" and entered.entered("lol")
        assert session.game_chat.view()["game"]["name"] == "英雄联盟"
        assert "《英雄联盟》" in session.reply_guide() and "jcc_ 开头" in session.reply_guide()
        switched = await poll(4, "jcc")
        assert switched.left("lol") and switched.entered("jcc")
        # Unreadable process lists keep the mode for a while, then let go.
        assert await poll(6, None, certain=False) is None
        assert await poll(60, None, certain=False) is None
        left = await poll(66, None, certain=False)
        assert left.left("jcc") and left.after is None

    asyncio.run(check())
    guides = pushed(session, "jcc-game-chat")
    assert guides[0] == DAILY_CHAT_GUIDE and guides[-1] == DAILY_CHAT_GUIDE
    assert "《英雄联盟》" in guides[1] and "金铲铲之战" in guides[2]
    assert pushed(session, "jcc-game-chat-notice") == [
        "已切到游戏聊天（英雄联盟）。", "已切到游戏聊天（金铲铲之战）。", "游戏已关闭，回到日常聊天。",
    ]


def test_jcc_reappearance_resets_exit_grace_with_another_game_open(monkeypatch):
    clock, session = session_with_clock(monkeypatch)

    async def poll(now, game):
        clock.now, clock.game = now, game
        return await session.game_chat.refresh(session.role)

    async def check():
        entered = await poll(0, "jcc")
        assert entered.entered("jcc")
        assert await poll(2, "lol") is None
        assert await poll(4, "jcc") is None
        assert await poll(6, "lol") is None
        assert await poll(11, "lol") is None
        assert session.game_chat.view()["detected_game"]["id"] == "jcc"
        switched = await poll(12, "lol")
        assert switched.left("jcc") and switched.entered("lol")

    asyncio.run(check())
    assert pushed(session, "jcc-game-chat-notice") == [
        "已切到游戏聊天（金铲铲之战）。", "已切到游戏聊天（英雄联盟）。",
    ]


def test_notices_can_be_turned_off_and_common_games_ignored(monkeypatch):
    clock, session = session_with_clock(monkeypatch, {"game_chat_notice": False, "auto_detect_common_games": False})
    assert [game["id"] for game in session.game_chat.view()["games"]] == ["jcc"]
    clock.game = "jcc"
    asyncio.run(session.game_chat.refresh(session.role))
    assert session.game_chat.active
    assert pushed(session, "jcc-game-chat-notice") == []


def test_player_can_name_the_game_for_manual_game_chat(monkeypatch):
    clock, session = session_with_clock(monkeypatch)

    async def check():
        result = await session.companion(action="game_mode", game_mode="game", game="原神")
        assert result["status"] == "ok" and "原神" in result["message"]
        assert result["game_chat"]["game"]["id"] == "genshin"
        assert "《原神》" in session.reply_guide()
        custom = await session.companion(action="game_mode", game_mode="game", game="空洞骑士")
        assert custom["game_chat"]["game"]["name"] == "空洞骑士"
        # The game name is ignored when the player switches back to daily or automatic chat.
        daily = await session.companion(action="game_mode", game_mode="daily", game="原神")
        assert not daily["game_chat"]["active"]
        panel = await YuiJccCompanion.set_game_chat_mode(SimpleNamespace(session=session), "game")
        assert panel.unwrap()["game_chat"]["game"]["name"] == "空洞骑士"

    asyncio.run(check())
    saved = [call.args[:2] for call in session.host.config.set.await_args_list]
    assert saved == [
        ("companion.game_chat_mode", "game"), ("companion.game_chat_game", "原神"),
        ("companion.game_chat_game", "空洞骑士"), ("companion.game_chat_mode", "daily"),
        ("companion.game_chat_mode", "game"),
    ]

    _, reloaded = session_with_clock(monkeypatch, {"game_chat_mode": "game", "game_chat_game": "空洞骑士"})
    assert reloaded.game_chat.view()["game"]["name"] == "空洞骑士"


@pytest.mark.parametrize("preference", ["auto", "daily", "game"])
@pytest.mark.parametrize("fallback_game", [None, "lol"])
def test_closing_jcc_pauses_watching_and_keeps_the_match(monkeypatch, preference, fallback_game):
    clock, session = session_with_clock(
        monkeypatch, {"game_chat_mode": preference, "game_chat_game": "金铲铲"},
    )
    monkeypatch.setattr(session, "_capture_problem", lambda: "")
    plugin = SimpleNamespace(
        session=session, references=SimpleNamespace(warm=AsyncMock()), push_message=Mock(),
        plugin_id="jcc_yui_companion", logger=Mock(),
    )

    async def check():
        clock.game = "jcc"
        await YuiJccCompanion.detect_game_chat(plugin)
        await plugin._warmup
        plugin.references.warm.assert_awaited_once()
        await session.companion(action="watch", from_panel=True)
        session.match.update({"round": "3-2", "gold": 30}, "player", clock.now)
        clock.game, clock.now = fallback_game, 2
        await YuiJccCompanion.detect_game_chat(plugin)
        assert session.mode == "watching"
        assert session.game_chat.view()["detected_game"]["id"] == "jcc"
        plugin.push_message.assert_not_called()
        clock.now += game_chat.EXIT_GRACE_SECONDS
        await YuiJccCompanion.detect_game_chat(plugin)

    asyncio.run(check())
    assert session.mode == "quiet"
    assert session.match.view(clock.now)[0]["gold"] == 30
    plugin.push_message.assert_called_once()
    notice = plugin.push_message.call_args.kwargs
    assert notice["ai_behavior"] == "blind" and "继续本局" in notice["parts"][0]["text"]
    assert session.game_chat.view()["active"] is (preference == "game" or (preference == "auto" and bool(fallback_game)))
    # A quiet companion is left alone when the game closes.
    assert session.pause_for_game_exit() == ""


def test_game_exit_clears_transient_mouse_and_position_state_but_keeps_preference(monkeypatch):
    clock, session = session_with_clock(monkeypatch)
    session.mode = "quiet"
    session.input_enabled = True
    session.input_always_pass = True
    session.position_until = 55
    session.position_active = True
    session.input_game_pid = 123
    session.input_notice_pids = {123}
    session.input_notice_retry_at = 50
    session.match_board_pid = 123
    session.waiting_for_board = True
    session.remember_decision(
        Decision("equipment", "羊刀给金克丝。"), 0,
    )

    assert session.pause_for_game_exit() == ""
    assert session.input_enabled and session.input_always_pass
    assert not session.position_until and not session.position_active
    assert session.input_game_pid is None
    assert not session.input_notice_pids and session.input_notice_retry_at == 0
    assert session.match_board_pid is None and not session.waiting_for_board
    assert session.last_decision is None


def test_read_only_queries_answer_within_budget_and_finish_in_background():
    async def check():
        live = LiveDialogue()
        release = asyncio.Event()
        calls = []

        async def lookup(*, names=None, **_):
            calls.append(names)
            await release.wait()
            return {"status": "ok", "names": names}

        parameters = {"properties": {"names": {}}}
        tool = live.wrap("jcc_knowledge", lookup, budget=0.01, parameters=parameters)
        first = await tool(names=["无尽之刃"], _call_id="a")
        assert first == STILL_WORKING
        # The same question asked again joins the lookup that is already running.
        assert await tool(names=["无尽之刃"], _call_id="b") == STILL_WORKING
        release.set()
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        assert await tool(names=["无尽之刃"], _call_id="c") == {"status": "ok", "names": ["无尽之刃"]}
        assert calls == [["无尽之刃"]]
        fast = await tool(names=["羊刀"])
        assert fast["status"] == "ok"
        view = live.view(live.clock())
        assert view["turns"] == 4 and view["in_progress"] == 0 and view["slow_turns"] == 2
        assert [turn["status"] for turn in view["recent"]] == ["still_working", "ok", "ok"]
        assert live.player_recently_spoke(live.clock())

    asyncio.run(check())


def test_contextual_read_only_cache_is_scoped_to_match_and_confirmation_state():
    async def check():
        live = LiveDialogue()
        release_old = asyncio.Event()
        context = {"generation": 1, "revision": 2, "confirmation": False}
        calls = []

        async def lookup(*, query, **_):
            observed = (context["generation"], context["revision"])
            calls.append(observed)
            if observed == (1, 2):
                await release_old.wait()
            if context["confirmation"]:
                return {"status": "match_confirmation"}
            return {"status": "ok", "observed": observed}

        def cache_context(_arguments):
            if context["confirmation"]:
                return None
            return {
                "generation": context["generation"],
                "revision": context["revision"],
                "season": "19.19.1",
            }

        tool = live.wrap(
            "jcc_advisor", lookup, budget=0.01,
            parameters={"properties": {"query": {}}},
            cache_context=cache_context,
        )
        assert await tool(query="看阵容") == STILL_WORKING
        assert await tool(query="看阵容") == STILL_WORKING
        assert calls == [(1, 2)]

        context["revision"] = 3
        release_old.set()
        await asyncio.sleep(0)
        await asyncio.sleep(0)

        assert await tool(query="看阵容") == {"status": "ok", "observed": (1, 3)}
        assert calls == [(1, 2), (1, 3)]

        context["confirmation"] = True
        assert await tool(query="看阵容") == {"status": "match_confirmation"}
        assert calls == [(1, 2), (1, 3), (1, 3)]

    asyncio.run(check())


def test_a_timed_out_lookup_never_answers_for_the_next_match():
    async def check():
        live = LiveDialogue()
        releases = {1: asyncio.Event(), 2: asyncio.Event()}
        context = {"generation": 1, "revision": 1}
        calls = []

        async def lookup(*, query, **_):
            generation = context["generation"]
            calls.append(generation)
            await releases[generation].wait()
            return {"status": "ok", "generation": generation}

        def cache_context(_arguments):
            return {
                "match_generation": context["generation"],
                "match_revision": context["revision"],
                "season_version": "19.19.1",
            }

        tool = live.wrap(
            "jcc_advisor", lookup, budget=0.01,
            parameters={"properties": {"query": {}}},
            cache_context=cache_context,
        )
        # The first match's slow lookup is still running when the player starts a new match.
        assert await tool(query="现在该合什么") == STILL_WORKING
        assert calls == [1]
        context.update(generation=2, revision=1)
        assert await tool(query="现在该合什么") == STILL_WORKING
        # A new match must not join the previous match's lookup.
        assert calls == [1, 2]

        releases[1].set()
        releases[2].set()
        for _ in range(3):
            await asyncio.sleep(0)

        # Only the current match's answer is retained, and reading it consumes the result.
        assert len(live._finished) == 1
        assert await tool(query="现在该合什么") == {"status": "ok", "generation": 2}
        assert calls == [1, 2]
        assert live._finished == {}

    asyncio.run(check())


def test_failed_calls_are_recorded_and_raised():
    async def check():
        live = LiveDialogue()

        async def broken(**_):
            raise RuntimeError("boom")

        tool = live.wrap("jcc_coach", broken)
        try:
            await tool(focus="economy")
        except RuntimeError:
            pass
        else:
            raise AssertionError("expected the handler error")
        assert live.view(live.clock())["recent"][-1]["status"] == "error"

    asyncio.run(check())


def test_running_tool_outlives_display_history_and_cancellation_releases_it():
    clock = SimpleNamespace(now=0.0)
    live = LiveDialogue(clock=lambda: clock.now)

    async def check():
        waiting = asyncio.Event()
        slow = live.wrap("jcc_coach", waiting.wait)
        fast = live.wrap("jcc_pool", AsyncMock(return_value={"status": "ok"}))
        running = asyncio.create_task(slow())
        await asyncio.sleep(0)
        for _ in range(7):
            await fast()
        clock.now = 15.0
        assert live.view(clock.now)["in_progress"] == 1
        assert live.player_recently_spoke(clock.now)
        running.cancel()
        with pytest.raises(asyncio.CancelledError):
            await running
        assert live.view(clock.now)["in_progress"] == 0
        assert not live.player_recently_spoke(clock.now)

    asyncio.run(check())


def test_voice_followup_retries_an_unavailable_background_lookup():
    async def check():
        live = LiveDialogue()
        release = asyncio.Event()
        calls = []

        async def lookup():
            calls.append(1)
            if len(calls) == 1:
                await release.wait()
                return {"status": "unavailable"}
            return {"status": "ok", "answer": "fresh"}

        tool = live.wrap("jcc_knowledge", lookup, budget=0.02)
        assert await tool() == STILL_WORKING
        assert live.view(live.clock())["background_queries"] == 1
        release.set()
        await asyncio.gather(*live._pending.values())
        assert await tool() == {"status": "ok", "answer": "fresh"}
        assert live.view(live.clock())["background_queries"] == 0
        assert len(calls) == 2

    asyncio.run(check())


def test_shutdown_retires_inflight_and_completed_background_lookups():
    async def check():
        live = LiveDialogue()
        release = asyncio.Event()

        async def lookup(*, query):
            if query == "slow":
                await release.wait()
            else:
                await asyncio.sleep(0.03)
            return {"status": "ok"}

        tool = live.wrap("jcc_knowledge", lookup, budget=0.01, parameters={"properties": {"query": {}}})
        assert await tool(query="finished") == STILL_WORKING
        await asyncio.gather(*live._pending.values())
        assert live._finished
        assert await tool(query="slow") == STILL_WORKING
        pending, = live._pending.values()
        await live.close()
        assert pending.cancelled()
        assert not live._pending and not live._finished
        assert live.view(live.clock())["background_queries"] == 0

    asyncio.run(check())


def test_long_voice_answer_holds_the_floor_after_completion():
    clock = SimpleNamespace(now=1.0)
    live = LiveDialogue(clock=lambda: clock.now)

    async def lookup():
        clock.now += 13
        return {"status": "ok"}

    asyncio.run(live.wrap("jcc_coach", lookup)())
    assert live.player_recently_spoke(clock.now + 1)
    assert not live.player_recently_spoke(clock.now + REPLY_GRACE_SECONDS)
    assert live.view(clock.now)["last_tool_call_seconds_ago"] == 13


def test_voice_tool_cancel_is_visible_in_recent_turns():
    live = LiveDialogue()
    tool = live.wrap("jcc_coach", AsyncMock(side_effect=asyncio.CancelledError))
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(tool())
    assert live.view(live.clock())["recent"][-1]["status"] == "cancelled"


def test_automatic_watch_comment_waits_while_the_player_is_talking(monkeypatch):
    host = Mock()
    session = CompanionSession(host)
    monkeypatch.setattr(session.voice, "allow_automatic_reply", AsyncMock(return_value=True))
    session.mode = "watching"
    session.watch_until = float("inf")
    capture = Mock()
    monkeypatch.setattr("plugin.plugins.jcc_yui_companion.observation.check_launch_invitation", AsyncMock())
    monkeypatch.setattr("plugin.plugins.jcc_yui_companion.observation.capture_game", capture)
    session.live.last_heard = session.live.clock()

    asyncio.run(BoardObservation(host, session).observe_board())
    capture.assert_not_called()
    assert session.live.deferred == 1 and session.next_watch > 0
    assert session.companion is not None
    status = asyncio.run(session.companion(action="status"))
    assert status["live"]["deferred_watch_cues"] == 1


def test_screen_streak_readings_replace_each_other():
    from plugin.plugins.jcc_yui_companion.match_input import TOOL_PARAMETERS, clean_snapshot

    snapshot_schema = TOOL_PARAMETERS["properties"]["snapshot"]["properties"]
    assert "win_streak" in snapshot_schema and "连胜火焰" in snapshot_schema["win_streak"]["description"]
    assert clean_snapshot({"win_streak": 3}) == {"win_streak": 3, "loss_streak": 0}
    assert clean_snapshot({"loss_streak": 2}) == {"loss_streak": 2, "win_streak": 0}
    assert clean_snapshot({"win_streak": 2, "loss_streak": 2}) == {}
    assert clean_snapshot({"win_streak": 0}) == {"win_streak": 0}

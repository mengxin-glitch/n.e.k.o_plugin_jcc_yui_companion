"""Exercise the plugin lifecycle with a persistent host store and simulated official responses."""

import asyncio
import copy
import hashlib
import json
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, Mock

import pytest
from plugin.plugins.jcc_yui_companion import YuiJccCompanion, catalogue, local_board
from plugin.plugins.jcc_yui_companion.board_icons import ICON_KEY
from plugin.plugins.jcc_yui_companion.catalogue_store import STORE_KEY
from plugin.plugins.jcc_yui_companion.coach import MatchCoach
from plugin.plugins.jcc_yui_companion.companion import CompanionSession
from plugin.plugins.jcc_yui_companion.local_board import LocalBoardReader
from plugin.plugins.jcc_yui_companion.reference_queries import ReferenceQueries
from plugin.plugins.jcc_yui_companion.tactics import TacticsPanel
from plugin.sdk.plugin import Ok


class Store:
    enabled = True

    def __init__(self):
        self.values = {}

    async def get(self, key, default=None):
        return Ok(copy.deepcopy(self.values.get(key, default)))

    async def set(self, key, value):
        self.values[key] = json.loads(json.dumps(value))
        return Ok(None)


def plugin(store):
    host = Mock(store=store)
    host._warmup = None
    host.config.dump = AsyncMock(return_value={"companion": {}})
    host.session = CompanionSession(host)
    host.references = ReferenceQueries(host.session)
    host.session.local_board = LocalBoardReader(host.session, host.references.catalogue)
    host.match_coach = MatchCoach(host.session, host.references, host.logger)
    host.tactics = TacticsPanel(host.session, host.references)
    assert asyncio.run(YuiJccCompanion.startup(host)).is_ok()
    return host


@pytest.fixture
def site(monkeypatch):
    data = {
        "season": "S20", "mode": "19", "version": "19.19.2", "name": "测试赛季",
        "lang": "CN", "is_newest_version": 1,
    }
    items = {
        "1": {"name": "反曲之弓", "type": "基础装备", "picture": "https://game.gtimg.cn/images/lol/act/jkzlk/a.png"},
        "2": {"name": "无用大棒", "type": "基础装备", "picture": "https://game.gtimg.cn/images/lol/act/jkzlk/b.png"},
        "3": {"name": "鬼索的狂暴之刃", "type": "成型装备", "synthesis1": 1, "synthesis2": 2},
    }
    calls = []

    def get(url):
        calls.append(url)
        if url == catalogue.SITE_CONFIG:
            return f"const id = 'Mode{data['mode']}_{data['season']}';"
        if url == catalogue.VERSIONS:
            root = f"/{data['mode']}/{data['version']}-{data['season']}/"
            return json.dumps([{**data, "equipurl": root + "item.js", "herourl": root + "heroes.js"}])
        if url.endswith("heroes.js"):
            rows = {"100": {"name": "弈子甲"}}
        else:
            assert url.endswith("item.js")
            rows = items
        return json.dumps({"setId": data["mode"], "season": data["season"], "version": data["version"], "data": rows})

    monkeypatch.setattr(catalogue, "download", get)
    monkeypatch.setattr(local_board, "load_icons", AsyncMock(return_value={}))
    return data, items, calls


def test_offline_restart_recovers_same_patch_recipes_without_match_or_network(site, monkeypatch):
    store = Store()
    first = plugin(store)
    first.session.match.update({"gold": 42, "targets": ("私有对局内容",)}, "player", 100)
    asyncio.run(first.references.warm())
    assert store.values and "私有对局内容" not in str(store.values)
    network = Mock(side_effect=OSError("offline"))
    monkeypatch.setattr(catalogue, "download", network)
    second = plugin(store)
    assert not second.session.match.view(100)[0]
    result = asyncio.run(second.references.knowledge(category="equipment", names=["羊刀"]))
    assert result["matches"][0]["entries"][0]["recipe"] == ["反曲之弓", "无用大棒"]
    assert result["stale"] is False
    network.assert_not_called()
    assert second.tactics.state()["catalogue"]["local"]["saved"] == 2
    asyncio.run(second.references.warm())
    assert second.references.catalogue.cached_rows("equipurl")
    assert {call.args[0] for call in network.call_args_list} <= {catalogue.SITE_CONFIG, catalogue.VERSIONS}


def test_patch_change_never_combines_new_season_and_old_rows(site, monkeypatch):
    index, _, calls = site
    store = Store()
    asyncio.run(plugin(store).references.warm())
    previous = plugin(store)
    index["season"] = "S21"
    original = catalogue.download

    def download(url):
        if url.endswith("item.js"):
            raise OSError("new equipment unavailable")
        return original(url)

    calls.clear()
    monkeypatch.setattr(catalogue, "download", download)
    asyncio.run(previous.references.warm())
    current = plugin(store).references.catalogue
    assert current.cached_season().season_id == "S21"
    assert current.cached_rows("herourl") and not current.cached_rows("equipurl")
    assert current.season_status()["local"]["saved"] == 1


def test_icon_retries_and_restart_use_only_missing_or_replaced_images(site, monkeypatch):
    _, items, _ = site
    store = Store()
    bow, rod = b"a" * 108, b"b" * 108
    load = AsyncMock(side_effect=[{"反曲之弓": bow}, {"无用大棒": rod}, {"无用大棒": b"c" * 108}])
    monkeypatch.setattr(local_board, "load_icons", load)
    first = plugin(store)
    asyncio.run(first.references.warm())
    assert first.session.mode == "idle"
    assert first.session.local_board.icons == {"反曲之弓": bow}
    second = plugin(store)
    assert second.session.local_board.icons == {"反曲之弓": bow}
    asyncio.run(second.references.warm())
    assert list(load.await_args.args[0]) == ["2"]
    third = plugin(store)
    asyncio.run(third.references.warm())
    assert load.await_count == 2
    assert third.session.local_board.icons == {"反曲之弓": bow, "无用大棒": rod}
    items["2"]["picture"] = "https://game.gtimg.cn/images/lol/act/jkzlk/rod2.png"
    assert (asyncio.run(third.tactics.refresh_catalogue()))["status"] == "current"
    asyncio.run(YuiJccCompanion.refresh_equipment_catalogue(third))
    assert load.await_count == 3 and list(load.await_args.args[0]) == ["2"]
    assert third.session.local_board.icons["无用大棒"] == b"c" * 108
    assert third.session.screen_observation is None
    third.push_message.assert_not_called()


def rewrite(store, update):
    record = store.values[STORE_KEY]
    document = json.loads(record["json"])
    update(document)
    record["json"] = json.dumps(document)
    record["sha256"] = hashlib.sha256(record["json"].encode()).hexdigest()


@pytest.mark.parametrize("case", ["damaged", "outside_origin", "future", "too_old", "wrong_resource"])
def test_invalid_snapshot_is_never_used_as_a_download_source(site, monkeypatch, case):
    store = Store()
    asyncio.run(plugin(store).references.warm())

    def change(data):
        if case == "outside_origin":
            data["season"]["urls"]["herourl"] = "https://example.invalid/hero.js"
        elif case == "wrong_resource":
            data["season"]["urls"]["unknown"] = data["season"]["urls"]["herourl"]
        else:
            days = 1 if case == "future" else -8
            data["checked"] = (datetime.now(catalogue.CHINA_TIME) + timedelta(days=days)).isoformat()

    if case == "damaged":
        store.values[STORE_KEY]["json"] += " "
    else:
        rewrite(store, change)
    restored = plugin(store)
    assert restored.references.catalogue.cached_season() is None
    asyncio.run(restored.references.warm())
    assert restored.references.catalogue.cached_rows("equipurl")
    assert all("example.invalid" not in url for url in site[2])


def test_expired_copy_is_for_lookup_only_and_does_not_retry_every_table_offline(site, monkeypatch):
    store = Store()
    asyncio.run(plugin(store).references.warm())

    def age(data):
        data["checked"] = (datetime.now(catalogue.CHINA_TIME) - timedelta(hours=2)).isoformat()
        for entry in data["tables"].values():
            entry["checked"] = data["checked"]

    rewrite(store, age)
    network = Mock(side_effect=OSError("offline"))
    monkeypatch.setattr(catalogue, "download", network)
    second = plugin(store)
    asyncio.run(second.references.warm())
    result = asyncio.run(second.references.knowledge(category="equipment", names=["羊刀"]))
    assert result["stale"] and result["matches"][0]["entries"][0]["recipe"] == ["反曲之弓", "无用大棒"]
    assert not second.references.catalogue.cached_rows("equipurl")
    assert second.tactics.state()["catalogue"]["stale"]
    assert {call.args[0] for call in network.call_args_list} <= {catalogue.SITE_CONFIG, catalogue.VERSIONS}


@pytest.mark.parametrize("bad_rgb", ["ab", "cd" * 108])
def test_invalid_table_and_signature_are_repaired_individually(site, monkeypatch, bad_rgb):
    store = Store()
    monkeypatch.setattr(local_board, "load_icons", AsyncMock(return_value={"反曲之弓": b"a" * 108, "无用大棒": b"b" * 108}))
    asyncio.run(plugin(store).references.warm())
    rewrite(store, lambda data: data["tables"]["herourl"]["table"].update(version="1.0"))
    store.values[ICON_KEY]["items"]["无用大棒"]["rgb"] = bad_rgb
    new = plugin(store)
    assert new.session.local_board.icons == {"反曲之弓": b"a" * 108}
    assert new.references.catalogue.cached_rows("equipurl") and not new.references.catalogue.cached_rows("herourl")
    site[2].clear()
    asyncio.run(new.references.warm())
    assert new.references.catalogue.cached_rows("herourl")
    assert not any(url.endswith("/item.js") for url in site[2])
    assert list(local_board.load_icons.await_args.args[0]) == ["2"]


def test_write_failure_leaves_current_session_usable_and_retries(site, monkeypatch):
    store = Store()
    host = plugin(store)
    with monkeypatch.context() as patch:
        patch.setattr(store, "set", AsyncMock(side_effect=OSError("disk full")))
        asyncio.run(YuiJccCompanion.refresh_equipment_catalogue(host))
    assert host.tactics.state()["catalogue"]["local"]["failed"]
    assert host.references.catalogue.cached_rows("equipurl")
    asyncio.run(YuiJccCompanion.refresh_equipment_catalogue(host))
    assert not host.tactics.state()["catalogue"]["local"]["failed"]
    assert plugin(store).references.catalogue.cached_rows("equipurl")


def test_disabled_host_store_keeps_memory_only_mode(site):
    store = Store()
    store.enabled = False
    host = plugin(store)
    asyncio.run(host.references.warm())
    assert host.references.catalogue.cached_rows("equipurl")
    assert "local" not in host.tactics.state()["catalogue"] and not store.values


def test_idle_timer_repairs_missing_tables_after_backoff_and_keeps_the_good_ones(site, monkeypatch):
    host = plugin(Store())
    original = catalogue.download
    client = host.references.catalogue
    calls = site[2]

    def without_heroes(url):
        if url.endswith("heroes.js"):
            raise TimeoutError()
        return original(url)

    with monkeypatch.context() as patch:
        patch.setattr(catalogue, "download", without_heroes)
        asyncio.run(YuiJccCompanion.refresh_equipment_catalogue(host))
    assert host._warmup.done() and not host._warmup.cancelled()
    assert client.season_status()["local"]["saved"] == 1
    assert not client.missing_tables_due()
    answer = asyncio.run(host.references.advise(topic="matchup", opponent=[{"name": "弈子甲"}], use_match=False))
    assert answer["status"] == "unavailable" and "弈子图鉴" in answer["message"]
    assert "likely_carry" not in answer
    assert asyncio.run(host.references.knowledge(category="equipment", names=["羊刀"]))["status"] == "ok"
    calls.clear()
    client._retry_after.clear()
    assert client.missing_tables_due() and not host.session.game_chat.playing_jcc()
    asyncio.run(YuiJccCompanion.refresh_equipment_catalogue(host))
    assert len(calls) == 1 and calls[0].endswith("heroes.js")
    assert client.season_status()["local"]["saved"] == 2


def test_expired_table_is_refreshed_independently_of_recent_index(site):
    store = Store()
    asyncio.run(plugin(store).references.warm())
    old = (datetime.now(catalogue.CHINA_TIME) - timedelta(hours=2)).isoformat()
    rewrite(store, lambda data: data["tables"]["herourl"].update(checked=old))
    host = plugin(store)
    client = host.references.catalogue
    assert client.missing_tables_due()
    site[2].clear()
    asyncio.run(host.references.warm())
    assert client.cached_rows("herourl") and not client.missing_tables_due()
    assert not any(url.endswith("item.js") for url in site[2])


def test_season_change_during_first_save_commits_newest_snapshot_last(site, monkeypatch):
    store = Store()
    client = plugin(store).references.catalogue
    write = store.set

    async def overlap():
        saving = asyncio.Event()
        release = asyncio.Event()

        async def slow_write(key, record):
            saving.set()
            await release.wait()
            return await write(key, record)

        monkeypatch.setattr(store, "set", slow_write)
        await client.tables(("equipurl",))
        first = asyncio.create_task(client.save_library())
        await asyncio.wait_for(saving.wait(), 2)
        try:
            site[0]["season"] = "S21"
            client.expire_all()
            await client.tables(("herourl",))
            await client.save_library()
            await client.tables(("equipurl",))
            await client.save_library()
        finally:
            release.set()
            await first

    asyncio.run(overlap())
    restored = plugin(store).references.catalogue
    assert restored.cached_season().season_id == "S21"
    assert restored.cached_rows("herourl") and restored.cached_rows("equipurl")

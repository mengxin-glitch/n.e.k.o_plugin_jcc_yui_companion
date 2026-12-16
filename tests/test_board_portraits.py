"""Local vision uses generated patterns only. No gameplay images are kept here."""

import io
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw
from plugin.plugins.jcc_yui_companion.board_ocr import BoardOCR
from plugin.plugins.jcc_yui_companion.board_portraits import Templates, tile_signature
from plugin.plugins.jcc_yui_companion.board_wearers import worn_groups
from plugin.plugins.jcc_yui_companion.catalogue_entries import normalize
from plugin.plugins.jcc_yui_companion.screen_context import clean_screen_context
from plugin.plugins.jcc_yui_companion.screen_gear import check_wearers


def encoded(image):
    with io.BytesIO() as buf:
        image.save(buf, "PNG")
        return buf.getvalue()


def pattern(a, b):
    image = Image.new("RGB", (64, 64), a)
    image.paste(b, (0, 0, 32, 32))
    image.paste(b, (32, 32, 64, 64))
    return image


@pytest.fixture
def atlas():
    tiles = {
        "甲": pattern("#802632", "#f57a16"), "乙": pattern("#007156", "#58a3e6"),
        "丙": pattern("#550a92", "#c582eb"), "弓": pattern("#271676", "#53ef55"),
        "剑": pattern("#ff3592", "#ffd86c"),
    }
    rows = {name: {"name": name, "picture": name} for name in tiles}
    signatures = {name: tile_signature(encoded(tile)) for name, tile in tiles.items()}
    return tiles, rows, signatures


def test_ambiguous_damaged_and_partial_tiles_abstain(atlas):
    tiles, rows, signatures = atlas
    assert not tile_signature(b"broken")
    assert not tile_signature(encoded(Image.new("RGB", (20, 30))))
    signatures["剑"] = signatures["弓"]
    templates = Templates.select(rows, signatures)
    assert templates.match(tiles["弓"], 0, 0, 64) is None
    assert templates.match(tiles["甲"], -1, 0, 64, portrait=True) is None
    assert templates.match(tiles["甲"], 0, 0, 64, portrait=True) == "甲"
    assert Templates.select({"1": {"name": "旧", "picture": "已更换"}}, signatures) is None


def test_guide_units_and_duplicate_items_never_reach_board_counters(atlas):
    tiles, rows, signatures = atlas
    reader = BoardOCR()
    reader.engine = Mock(return_value=([], None))
    heroes = {k: rows[k] for k in "甲乙丙"}
    equipment = {k: rows[k] for k in "弓剑"}
    image = Image.new("RGB", (1280, 720), "#202031")
    draw = ImageDraw.Draw(image)
    for name, center in zip("甲乙丙", (53, 111, 161)):
        image.paste(tiles[name].resize((41, 41)), (center - 20, 152))
        for dx in (-8, 0, 8):
            draw.rectangle((center + dx - 2, 149, center + dx + 1, 154), fill="#ffcc35")
    for x in (32, 46):
        image.paste(tiles["弓"].resize((14, 14)), (x, 186))
    result = reader.read(encoded(image), heroes, equipment, {}, atlas=signatures)
    assert result == {"reference": True, "guide_units": [
        {"name": "甲", "stars": 3, "equipment": ["弓", "弓"]},
        {"name": "乙", "stars": 3}, {"name": "丙", "stars": 3},
    ]}
    reader.engine.assert_not_called()
    image.paste("#202031", (0, 140, 320, 157))
    assert reader.read(encoded(image), heroes, equipment, {}, atlas=signatures) == {}


def test_multiple_bars_keep_their_own_slots_and_ignore_rail_and_unanchored_icons(atlas):
    tiles, rows, signatures = atlas
    items = Templates.select(rows, signatures)
    image = Image.new("RGB", (1280, 720), "#aad4bc")
    draw = ImageDraw.Draw(image)
    for x, y, names in [(20, 205, "弓"), (300, 280, "弓弓"), (880, 360, "剑")]:
        draw.rectangle((x, y, x + 48, y + 7), fill="#101426")
        draw.rectangle((x + 1, y + 1, x + 47, y + 4), fill="#ed8e27")
        for i, name in enumerate(names):
            image.paste(tiles[name].resize((17, 17)), (x - 5 + round(18.375 * i), y + 11))
    image.paste(tiles["剑"].resize((17, 17)), (400, 400))
    groups = worn_groups(image, items)
    assert [group["equipment"] for group in groups] == [["弓", "弓"], ["剑"]]
    assert groups[0]["x"] < groups[1]["x"]
    assert not worn_groups(image, None)


MARKER = {"name": "甲", "x": 36, "y": 47}
GROUP = {"equipment": ["弓"], "x": 35, "y": 48}
CONTEXT = (1, 2, "3-2", "S20")


def check(*, marker=True, group=GROUP, previous=None, now=100, context=CONTEXT, extra=(), equipment=True):
    member = {"name": "甲", "stars": 2}
    if equipment:
        member["equipment"] = ["弓"]
    snapshot = {"round": "3-2", "board": (member, *extra), "board_complete": True, "carry_items": ("弓",)}
    screen = {"wearers": [MARKER] if marker else []}
    reading = check_wearers(snapshot, screen, {"worn_groups": [group]}, {"1": {"name": "甲"}, "2": {"name": "乙"}},
                            normalize, previous, context, now)
    assert "carry_items" not in snapshot
    return snapshot, screen, reading


def test_a_single_located_wearer_accepts_matching_equipment_and_excludes_out_of_season_names():
    snapshot, screen, _ = check(extra=({"name": "旧赛季"},))
    assert snapshot["board"] == ({"name": "甲", "stars": 2, "equipment": ["弓"]},)
    assert not snapshot["board_complete"] and "unverified_wearers" not in screen


@pytest.mark.parametrize("change", [
    {"group": {**GROUP, "x": 65}}, {"group": {**GROUP, "equipment": ["弓", "弓"]}},
    {"group": {**GROUP, "equipment": ["剑"]}}, {"extra": ({"name": "甲"},)},
])
def test_inconsistent_gear_stays_unknown(change):
    snapshot, screen, _ = check(**change)
    assert snapshot["board"][0] == {"name": "甲", "stars": 2}
    assert screen["unverified_wearers"] == ["甲"]


@pytest.mark.parametrize("missing", ["position", "gear"])
def test_two_captures_can_complete_missing_evidence_but_not_after_a_switch_or_move(missing):
    options = {"marker": missing != "position", "equipment": missing != "gear"}
    snapshot, _, previous = check(**options)
    assert "equipment" not in snapshot["board"][0]
    for change in ({"now": 100}, {"now": 116}, {"context": (2, 2, "3-2", "S20")}, {"group": {**GROUP, "x": 68}}):
        other, _, _ = check(previous=previous, **options, **({"now": 105} | change))
        assert "equipment" not in other["board"][0]
    accepted, _, _ = check(previous=previous, now=105, **options)
    assert accepted["board"][0]["equipment"] == ["弓"]


def test_one_loadout_cannot_supply_two_wearers_and_invalid_coordinates_are_rejected():
    extra = ({"name": "乙", "equipment": ["弓"]},)
    _, _, previous = check(marker=False, extra=extra)
    snapshot, _, _ = check(marker=False, extra=extra, previous=previous, now=105)
    assert all("equipment" not in member for member in snapshot["board"])
    markers = [MARKER, {**MARKER, "x": 110}, {**MARKER, "y": True}, None]
    assert clean_screen_context({"view": "own_board", "evidence": "本人", "wearers": markers})["wearers"] == [MARKER]
    assert "wearers" not in clean_screen_context({"view": "opponent_board", "evidence": "对手", "wearers": markers})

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


def test_partial_positions_pair_each_wearer_without_borrowing_another_units_bar():
    other = {"name": "乙", "x": 61, "y": 35}
    groups = [GROUP, {"equipment": ["剑"], "x": 60, "y": 36}]

    def read(stamp, markers, previous=None):
        snapshot = {"round": "3-2", "board": ({"name": "甲", "equipment": ["弓"]},
                                              {"name": "乙", "equipment": ["剑"]})}
        reading = check_wearers(snapshot, {"wearers": markers}, {"worn_groups": groups},
                                {}, normalize, previous, CONTEXT, stamp)
        return [unit.get("equipment") for unit in snapshot["board"]], reading

    initial, partial = read(100, [other])
    assert initial == [None, ["剑"]]
    assert read(105, [other], partial)[0] == [["弓"], ["剑"]]
    _, complete = read(100, [MARKER, other])
    assert read(105, [other], complete)[0] == [["弓"], ["剑"]]
    assert read(105, [{**MARKER, "name": "乙"}], complete)[0] == [None, None]
    assert read(105, [{**MARKER, "x": 90}, other], complete)[0] == [None, ["剑"]]


def test_grid_binds_only_one_matching_hex_per_summary_portrait(atlas):
    from plugin.plugins.jcc_yui_companion.board_guides import _positions, _steps

    tiles, rows, signatures = atlas
    portraits = Templates.select(rows, signatures)
    image = Image.new("RGB", (2048, 1144), "#101526")
    for name, x, y in [("甲", 641, 591), ("乙", 1124, 671), ("丙", 674, 819), ("剑", 715, 591), ("剑", 940, 591)]:
        image.paste(tiles[name].resize((62, 62)), (x - 31, y - 31))
    for index, name in enumerate("乙丙甲"):
        image.paste(tiles[name].resize((34, 34)), (102 + 47 * index, 612))
    cards = [{"name": name} for name in "甲乙丙剑弓"]
    _positions(image, portraits, cards, 1)
    assert [(card.get("row"), card.get("col")) for card in cards] == [
        (1, 1), (2, 7), (4, 1), (None, None), (None, None),
    ]
    assert _steps(image, portraits, 1) == [{"step": 1, "units": ["乙", "丙", "甲"]}]


def test_level_reader_requires_two_agreeing_crops_and_increasing_labels():
    from plugin.plugins.jcc_yui_companion.board_guides import read_levels

    image = Image.new("RGB", (1280, 720), "#101526")
    steps = [{"step": i + 1, "units": ["甲"] * 10} for i in range(3)]
    for response in ([('8', .98)] * 6, [("6", .81)] * 6, [("9", .99)] * 2, None):
        read_levels(image, steps, Mock(return_value=(response, None)))
        assert not any("level" in row for row in steps)
    pairs = [("6", .96), ("6", .96), ("7", .98), ("8", .99), ("9", .96), ("9", .97)]
    read_levels(image, steps, Mock(return_value=(pairs, None)))
    assert [step.get("level") for step in steps] == [6, None, 9]


def test_recommendation_rows_require_two_starred_strips_and_keep_physical_order(atlas):
    tiles, rows, signatures = atlas
    heroes = {k: rows[k] for k in "甲乙丙"}
    image = Image.new("RGB", (1600, 883), "#141734")
    reader = BoardOCR()
    reader.engine = Mock(return_value=([], None))
    for row, names in [(0, "甲乙丙"), (2, "丙乙甲")]:
        top = round((259.9 + 215.37 * row) * 883 / 1130)
        draw = ImageDraw.Draw(image)
        for i, name in enumerate(names):
            x = round((69.8 + 79.8 * i) * 883 / 1130)
            image.paste(tiles[name].resize((52, 52)), (x - 26, top))
            for delta in (-10, 0, 10):
                draw.rectangle((x + delta - 3, top - 3, x + delta + 2, top + 3), fill="#ffcc35")
        result = reader.read(encoded(image), heroes, {}, {}, atlas=signatures)
        if row == 0:
            assert result == {}
    assert result["reference"] and set(result) == {"reference", "guide_options"}
    assert [row["row"] for row in result["guide_options"]] == [1, 3]
    assert [row["members"][0]["name"] for row in result["guide_options"]] == ["甲", "丙"]


def test_an_unarmed_neighbour_can_make_a_wearer_ambiguous_on_both_captures(atlas):
    tiles, rows, signatures = atlas
    image = Image.new("RGB", (1280, 720), "#aad4bc")
    draw = ImageDraw.Draw(image)
    for x, y in ((430, 336), (454, 374)):
        draw.rectangle((x, y, x + 48, y + 7), fill="#101426")
        draw.rectangle((x + 1, y + 1, x + 47, y + 4), fill="#ed8e27")
    image.paste(tiles["弓"].resize((17, 17)), (425, 347))
    group, = worn_groups(image, Templates.select(rows, signatures))
    assert group["crowded"] and group["equipment"] == ["弓"]
    for marker in (True, False):
        first, _, prior = check(group=group, marker=marker)
        later, screen, _ = check(group=group, marker=marker, previous=prior, now=105)
        assert "equipment" not in first["board"][0] and "equipment" not in later["board"][0]
        assert screen["unverified_wearers"] == ["甲"]

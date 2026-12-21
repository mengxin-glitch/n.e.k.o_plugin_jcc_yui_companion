"""Generated art only. Exercise the OCR boundary and physical card order."""

import io
from unittest.mock import Mock

import pytest
from PIL import Image, ImageDraw
from plugin.plugins.jcc_yui_companion.board_augments import augment_tile
from plugin.plugins.jcc_yui_companion.board_ocr import BoardOCR


def png(image):
    with io.BytesIO() as buf:
        image.save(buf, "PNG")
        return buf.getvalue()


def label(name, x, y=310, score=.98):
    return ([(x - 45, y), (x + 45, y), (x + 45, y + 20), (x - 45, y + 20)], name, score)


@pytest.fixture
def choice_panel():
    image = Image.new("RGB", (1024, 576), "#192431")
    boxes = [label("选择强化符文", 512, 72), label("3-2", 512, 10)]
    names = ["经济强化", "成长强化+", "战斗强化"]
    icons, rows = {}, {}
    for i, name in enumerate(names):
        tile = Image.new("RGBA", (70, 70))
        draw = ImageDraw.Draw(tile)
        if i == 0:
            draw.ellipse((7, 7, 62, 62), outline="#efb721", width=11)
        elif i == 1:
            draw.polygon([(35, 2), (67, 65), (4, 65)], fill="#efb721")
        else:
            draw.line([(6, 4), (62, 62), (62, 8), (6, 62)], fill="#efb721", width=10)
        x = 256 + 256 * i
        image.paste(tile, (x - 35, 198), tile)
        boxes.append(label(name, x))
        rows[name] = {"name": name, "level": "2", "icon": name}
        icons[name] = augment_tile(png(tile))
    reader = BoardOCR()
    reader.engine = Mock(return_value=(list(reversed(boxes)), None))

    def read(recognize=None):
        reader.engine.return_value = (list(reversed(boxes)), None)
        reader.engine.text_rec = recognize
        return reader.read(png(image), {}, {}, {}, augments=rows, augment_tiles=icons)

    return image, boxes, rows, icons, read


def test_correct_order_despite_reversed_labels_and_hidden_middle(choice_panel):
    image, boxes, _, _, read = choice_panel
    assert read() == {"round": "3-2", "augment_cards": [
        {"name": "经济强化", "slot": 1, "rarity": "金色"}, {"name": "成长强化+", "slot": 2, "rarity": "金色"},
        {"name": "战斗强化", "slot": 3, "rarity": "金色"},
    ]}
    image.paste("#192431", (470, 190, 556, 275))
    assert [row["slot"] for row in read()["augment_cards"]] == [1, 3]
    boxes.pop(0)
    assert "augment_cards" not in read()


@pytest.mark.parametrize("case", ["wrong_icon", "unknown_tier", "same_icon", "ambiguous", "reference", "no_label"])
def test_rejects_mismatched_icon_rare_variants_and_guide_pages(choice_panel, case):
    image, boxes, rows, icons, read = choice_panel
    if case == "wrong_icon":
        icons["经济强化"], icons["成长强化+"] = icons["成长强化+"], icons["经济强化"]
    elif case == "unknown_tier":
        rows["经济强化"]["level"] = "invalid"
    elif case == "same_icon":
        rows["duplicate"] = {**rows["经济强化"], "level": "3"}
    elif case == "ambiguous":
        boxes.append(label("经济强化", 256))
    elif case == "reference":
        boxes.append(label("阵容推荐", 140, 16))
    elif case == "no_label":
        boxes[2] = label("经济强化", 256, score=.87)
    result = read()
    assert not any(card["slot"] == 1 for card in result.get("augment_cards", []))
    if case in ("wrong_icon", "ambiguous"):
        assert result["augment_cards"] == []
    if case == "reference":
        assert result == {"reference": True}


def test_untrusted_art_is_ignored():
    assert not augment_tile(b"invalid")
    assert not augment_tile(png(Image.new("RGB", (96, 60))))


def test_heading_and_one_confirmed_choice_keeps_the_physical_slot(choice_panel):
    _, boxes, _, _, read = choice_panel
    del boxes[2:4]
    assert read()["augment_cards"] == [{"name": "战斗强化", "slot": 3, "rarity": "金色"}]
    boxes.pop(0)
    assert "augment_cards" not in read()


def test_split_text_and_one_ocr_substitution_still_require_an_icon(choice_panel):
    _, boxes, _, icons, read = choice_panel
    boxes[2] = label("经齐强化", 256)
    boxes[3] = label("成长", 465)
    boxes.append(label("强化+", 559))
    assert [card["slot"] for card in read()["augment_cards"]] == [1, 2, 3]
    icons.pop("经济强化")
    assert [card["slot"] for card in read()["augment_cards"]] == [2, 3]


def test_tier_correction_needs_a_distinct_effect_and_matching_art(choice_panel):
    _, boxes, rows, icons, read = choice_panel
    rows["经济强化"].update(name="知识下载 II", desc="获得30点经验。")
    rows["base"] = {"name": "知识下载 I", "level": "1", "icon": "other", "desc": "获得20点经验。"}
    boxes[2] = label("知识下载1", 256, score=.81)
    assert [card["slot"] for card in read()["augment_cards"]] == [2, 3]
    boxes.append(label("获得30点经验。", 256, 366))
    assert read()["augment_cards"][0] == {"slot": 1, "name": "知识下载 II", "rarity": "金色", "effect": "获得30点经验。"}
    icons.pop("经济强化")
    assert [card["slot"] for card in read()["augment_cards"]] == [2, 3]


def test_unique_effect_and_exact_title_survive_missing_art_only_on_own_choice_screen(choice_panel):
    _, boxes, rows, icons, read = choice_panel
    icons.clear()
    rows["经济强化"]["desc"] = "每回合获得二十点经验。"
    rows["战斗强化"]["desc"] = "获得二十点额外攻击力。"
    boxes.extend([label("每回合获得二十点经验", 256, 381), label("获得二十点额外攻击力", 768, 381)])
    assert [card["slot"] for card in read()["augment_cards"]] == [1, 3]
    boxes.pop(0)
    assert "augment_cards" not in read()


def test_small_client_alignment_survives_rounding_of_the_ocr_box():
    from plugin.plugins.jcc_yui_companion.board_augments import _locate
    from plugin.plugins.jcc_yui_companion.board_ocr import Label

    tile = Image.new("RGBA", (200, 200))
    draw = ImageDraw.Draw(tile)
    for x in (20, 60, 100, 140, 180):
        draw.line((x, 24, 200 - x, 176), fill="#efb721", width=13)
    image = Image.new("RGB", (960, 540), "#16263c")
    icon = tile.resize((65, 65), Image.Resampling.LANCZOS)
    image.paste(icon, (448, 170), icon)
    for top in range(263, 270):
        box = Label("战斗强化", .98, 428, top, 532, top + 18)
        score, _, _ = _locate(image, box, augment_tile(png(tile)))
        assert score >= .87


@pytest.mark.parametrize("title", ["获得21金币", "获得28金币"])
def test_effect_repeating_the_title_does_not_erase_the_row(choice_panel, title):
    _, boxes, rows, icons, read = choice_panel
    rows["经济强化"].update(name=title, desc=title + "。")
    boxes[2] = label(title, 256)
    boxes.insert(2, label(title + "。", 258, 348))
    assert [c["name"] for c in read()["augment_cards"]] == [title, "成长强化+", "战斗强化"]
    icons.pop("经济强化")
    assert [c["slot"] for c in read()["augment_cards"]] == [2, 3]


def test_duplicate_title_needs_matching_catalogue_effect_and_vertical_gap(choice_panel):
    _, boxes, rows, _, read = choice_panel
    rows["经济强化"]["desc"] = "每回合获得两金币"
    boxes.append(label("经济强化", 256, 350))
    assert read()["augment_cards"] == []
    rows["经济强化"]["desc"] = "经济强化。"
    boxes[-1] = label("经济强化", 256, 313)
    assert read()["augment_cards"] == []


def test_reroll_with_two_verified_titles_in_one_slot_vetoes_the_row(choice_panel):
    _, boxes, rows, _, read = choice_panel
    rows["new"] = {**rows["经济强化"], "name": "新经济强化"}
    boxes.append(label("新经济强化", 256, 313))
    assert read()["augment_cards"] == []


@pytest.mark.parametrize("wrong", ["纵深!", "纵深I", "纵深1I", "纵深川I"])
def test_short_roman_suffix_needs_both_correct_effect_and_icon(choice_panel, wrong):
    _, boxes, rows, icons, read = choice_panel
    rows["经济强化"].update(name="纵深 II", desc="获得额外的十点魔法抗性。")
    rows["silver"] = {"name": "纵深 I", "level": "1", "icon": "other", "desc": "获得额外的五点魔法抗性。"}
    boxes[2] = label(wrong, 256, score=.84)
    assert [c["slot"] for c in read()["augment_cards"]] == [2, 3]
    boxes.append(label("获得额外的十点魔法抗性。", 256, 371))
    assert read()["augment_cards"][0]["name"] == "纵深 II"
    icons.pop("经济强化")
    assert [c["slot"] for c in read()["augment_cards"]] == [2, 3]


def test_one_recheck_batch_for_two_unclear_titles_needs_art_and_own_row(choice_panel):
    _, boxes, _, icons, read = choice_panel
    boxes[2] = label("经济强化", 256, score=.70)
    boxes[3] = label("成长强化+", 512, score=.85)
    recognize = Mock(return_value=([("经济强化", .92)] * 2 + [("成长强化+", .96)] * 2, 0))
    assert [c["slot"] for c in read(recognize)["augment_cards"]] == [1, 2, 3]
    recognize.assert_called_once()
    assert len(recognize.call_args.args[0]) == 4
    assert all(patch.shape[0] < 64 and patch.shape[1] < 160 for patch in recognize.call_args.args[0])
    icons.pop("经济强化")
    assert [c["slot"] for c in read(recognize)["augment_cards"]] == [2, 3]
    recognize.reset_mock()
    boxes.pop(0)
    assert "augment_cards" not in read(recognize)
    recognize.assert_not_called()


@pytest.mark.parametrize("case", ["raises", "backend", "conflict", "empty", "invalid", "wrong", "shared_icon",
                                  "misaligned", "low", "missing_icon"])
def test_reread_does_not_guess_or_erase_sound_neighbors(choice_panel, case):
    _, boxes, rows, _, read = choice_panel
    boxes[3] = label("成长强化+", 512, score=.75)
    recognize = Mock(return_value=([("成长强化+", .92)] * 2, 0))
    if case == "raises":
        recognize.side_effect = RuntimeError("backend unavailable")
    elif case == "backend":
        recognize.side_effect = Exception("native recognition failure")
    elif case == "conflict":
        boxes.append(label("战斗强化", 512, 313, score=.73))
    elif case == "empty":
        recognize.return_value = ([], 0)
    elif case == "invalid":
        recognize.return_value = ([("成长强化+", None), None], 0)
    elif case == "wrong":
        recognize.return_value = ([("经济强化", .99)] * 2, 0)
    elif case in ("shared_icon", "missing_icon"):
        rows["other"] = {"name": "成长强化++", "level": "2", "icon": "成长强化+" if case == "shared_icon" else "none"}
    elif case == "misaligned":
        boxes[3] = label("成长强化+", 512, 370, score=.75)
    elif case == "low":
        recognize.return_value = ([("成长强化+", .52)] * 2, 0)
    assert [c["slot"] for c in read(recognize)["augment_cards"]] == [1, 3]
    if case == "conflict":
        recognize.assert_not_called()


def test_clear_panels_never_run_an_extra_recognition_pass(choice_panel):
    *_, read = choice_panel
    recognize = Mock()
    assert len(read(recognize)["augment_cards"]) == 3
    recognize.assert_not_called()

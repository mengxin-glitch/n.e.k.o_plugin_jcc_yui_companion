"""Locate item groups under separate unit health bars, without inferring the team."""

from __future__ import annotations

from .board_portraits import Templates, items_at


def _bars(image):
    import numpy as np

    # The dark lower edge runs across a much brighter, segmented fill. Hue is
    # deliberately ignored: team and ownership require independent evidence.
    rgb = np.asarray(image)
    dark = (rgb[:, :, 0] < 85) & (rgb[:, :, 1] < 90) & (rgb[:, :, 2] < 108)
    edges = np.diff(np.pad(dark.view(np.int8), ((0, 0), (1, 1))), axis=1)
    rows, lefts = np.where(edges == 1)
    rights = np.where(edges == -1)[1]
    widths = rights - lefts
    eligible = np.flatnonzero((widths >= image.height * .052) & (widths <= image.height * .081)
                             & (rows > image.height * .09) & (rows < image.height * .81))
    bars = []
    for i in eligible[::-1][:512]:
        y, x, width = int(rows[i]), int(lefts[i]), int(widths[i])
        if any(abs(y - bottom) < width * .19 and abs(x - left) < width * .26 for left, bottom, _ in bars):
            continue
        sample = slice(x + round(width * .1), x + round(width * .94))
        # At 960px only one row may survive JPEG scaling along either edge.
        rim = y - round(width * .15)
        fill = y - round(width * .095)
        if width >= 42 and dark[y - 1, sample].mean() < .80:
            continue
        if dark[fill - 1:fill + 2, sample].mean(axis=1).min() > .35:
            continue
        stripe = rgb[rim - 1:y + 1, sample].mean(axis=(1, 2))
        if stripe[:3].min() > 100 or stripe.max() - stripe[:3].min() < 28:
            continue
        bars.append((x, y + 1, width))
        if len(bars) >= 32:
            break
    return bars


def worn_groups(image, items: Templates | None) -> list[dict]:
    if items is None or image.height < 480:
        return []
    groups = []
    bars = _bars(image)
    centers = [(round(100 * (left + width / 2) / image.width), round(100 * (bottom - width * .09) / image.height))
               for left, bottom, width in bars]
    for index, (left, bottom, width) in enumerate(bars):
        # The three item slots start slightly left of the bar; never search
        # outward into a neighbouring unit or use icons from the loose rail.
        x = left - .11 * width
        y = bottom + .065 * width
        if image.width > image.height and x < .078 * image.height:
            continue
        gear = items_at(image, items, x, y, width * .375, width * .345)
        if gear:
            cx, cy = centers[index]
            group = {"x": cx, "y": cy, "equipment": gear}
            # Even a bar without items can share the marker's uncertainty area.
            if any(i != index and abs(cx - ox) <= 4 and abs(cy - oy) <= 6 for i, (ox, oy) in enumerate(centers)):
                group["crowded"] = True
            groups.append(group)
    return sorted(groups, key=lambda group: (group["y"], group["x"]))[:16]

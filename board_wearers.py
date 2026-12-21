"""Locate item groups under separate unit health bars, without inferring the team."""

from __future__ import annotations

from .board_portraits import Templates, items_at


def _dark_board_bars(image, rgb, known, extras):
    """A dark arena can merge both ends of a black rim into the terrain.

    Find the bright stripe inside it instead. These coordinates are only
    for locating figures, never for assigning equipment or a team.
    """
    import numpy as np

    w, h = image.size
    if not 1.35 <= w / h <= 2.15 or len(extras) >= 16:
        return
    offset, top = round(.09 * w), round(.12 * h)
    with image.convert("L") as gray:
        light = np.asarray(gray)
    region = light[top:round(.74 * h), offset:round(.90 * w)]
    if np.count_nonzero(region < 82) < .018 * region.size:
        return
    bright = region >= 105
    # Join one- and two-pixel dividers inside the fill, keeping both end points.
    bright[:, 1:-1] |= bright[:, :-2] & bright[:, 2:]
    gaps = bright[:, :-3] & bright[:, 3:]
    bright[:, 1:-2] |= gaps
    bright[:, 2:-1] |= gaps
    delta = np.diff(np.pad(bright.view(np.int8), ((0, 0), (1, 1))), axis=1)
    ys, xs = np.where(delta == 1)
    lengths = np.where(delta == -1)[1] - xs
    candidates = np.flatnonzero((lengths >= .048 * h) & (lengths <= .074 * h))
    for index in candidates[::-1][:384]:
        y, x, length = int(ys[index]) + top, int(xs[index]) + offset, int(lengths[index])
        pad = max(1, round(length * .045))
        width = length + 2 * pad
        left = x - pad
        if any(abs(y - b) < .24 * width and abs(left - a) < .26 * width for a, b, _ in (*known, *extras)):
            continue
        mid = slice(x + pad, x + length - pad)
        if np.mean(light[y, mid] >= 105) < .77 or np.mean(light[y - 1, mid] >= 105) < .76:
            continue
        # Anchor at the bottom bright row and require dim surroundings, two
        # distinct rims, consistent hue, and a narrow band of the expected height.
        if np.mean(light[y + 1, mid] >= 105) > .30:
            continue
        if max(light[y, x - 3 * pad:x].mean(), light[y, x + length:x + length + 3 * pad].mean()) > 88:
            continue
        stripe = light[y - round(width * .15):y + pad + 2, mid].mean(axis=1)
        if stripe[:max(2, round(.09 * width))].min() > 55 or stripe[-(pad + 1):].min() > 55:
            continue
        if not 2 <= (stripe >= 103).sum() <= round(width * .12):
            continue
        # Vertical antialiasing changes brightness between adjacent rows. Reject
        # inconsistent paint *along* the stripe instead of penalizing that gradient.
        paint = rgb[y - 1:y + 1, mid].astype(np.float32)
        fill = paint[paint.mean(axis=2) > 95]
        if len(fill) < length or np.ptp(fill.mean(axis=0)) < 32:
            continue
        rows = [row[row.mean(axis=1) > 95] for row in paint]
        if any(len(row) < length * .55 or row.std(axis=0).mean() > 25 for row in rows):
            continue
        outside = light[y - round(.21 * width):y - round(.15 * width), mid]
        if outside.mean() - stripe[:max(2, round(.09 * width))].min() < 4 and (
                light[y + pad + 2:y + pad + 4, mid].mean() - stripe[-(pad + 1):].min() < 4):
            continue
        # At small sizes a partially blended pixel on each end falls below the
        # brightness mask. Estimate that horizontal margin separately from height.
        blend = int(width < 36)
        extras.append((left - blend, y + 1 + pad, width + 2 * blend))
        if len(extras) >= 16:
            return


def health_bars(image, *, figure_only=None):
    if image.height < 480:
        return []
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
        thin = width >= 42 and dark[y - 1, sample].mean() < .80
        if thin:
            # Downscaling a large capture may leave a one-pixel bottom edge.
            # Only use it to locate a body, never to assign an item to a unit.
            if (figure_only is None or len(figure_only) >= 16 or width < 50
                    or dark[y + 1, sample].mean() < .50 or rgb[y, sample].mean() > 50):
                continue
        if dark[fill - 1:fill + 2, sample].mean(axis=1).min() > .35:
            continue
        stripe = rgb[rim - 1:y + 1, sample].mean(axis=(1, 2))
        # The bright fill must be between the rims. A shadow that only gets
        # darker from top to bottom otherwise looks like a second health bar.
        peak = stripe[2:-1].max()
        if stripe[:3].min() > 100 or peak - stripe[:3].min() < 28 or peak - stripe[-1] < 28:
            continue
        if thin:
            if stripe[:3].min() < 60 and peak - stripe[:3].min() >= 65:
                figure_only.append((x, y + 2, width))
            continue
        bars.append((x, y + 1, width))
        if len(bars) >= 32:
            break
    if figure_only:
        figure_only[:] = [(x, y, width) for x, y, width in figure_only
                          if not any(abs(y - b) < width * .19 and abs(x - a) < width * .26 for a, b, _ in bars)]
    if figure_only is not None:
        _dark_board_bars(image, rgb, bars, figure_only)
    return bars


def worn_groups(image, items: Templates | None, *, bars=None) -> list[dict]:
    if items is None or image.height < 480:
        return []
    groups = []
    if bars is None:
        bars = health_bars(image)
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

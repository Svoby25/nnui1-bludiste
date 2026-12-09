from collections import deque
from dataclasses import dataclass

import numpy as np
from PIL import Image

STEPS = [(-1, 0), (0, 1), (1, 0), (0, -1)]


@dataclass
class Maze:
    rows: int
    cols: int
    free: np.ndarray
    open_e: np.ndarray
    open_s: np.ndarray
    image: Image.Image
    bbox: tuple
    xs: np.ndarray
    ys: np.ndarray
    agent_size: float
    path_color: tuple
    tolerance: float
    thin: bool
    wall_width: float
    path_width: float

    def inside(self, r, c):
        return 0 <= r < self.rows and 0 <= c < self.cols

    def can_move(self, r, c, d):
        dr, dc = STEPS[d]
        nr, nc = r + dr, c + dc
        if not self.inside(nr, nc) or not self.free[nr, nc]:
            return False
        if dr == 0:
            return bool(self.open_e[r, min(c, nc)])
        return bool(self.open_s[min(r, nr), c])

    def describe(self):
        r, g, b = self.path_color
        kind = "tenkostěnné" if self.thin else "blokové"
        return (f"Cesta: barva RGB({r}, {g}, {b}) ± tolerance {self.tolerance:.0f} (euklid. vzdálenost v RGB)\n"
                f"Stěna: vše, co se od barvy cesty liší víc než o toleranci\n"
                f"Typ: {kind}, mřížka {self.cols}×{self.rows} polí, "
                f"šířka cesty ≈ {self.path_width:.1f} px, stěny ≈ {self.wall_width:.1f} px")


def load_rgb(path):
    img = Image.open(path)
    if img.mode in ("RGBA", "LA", "P"):
        img = img.convert("RGBA")
        img = Image.alpha_composite(Image.new("RGBA", img.size, "white"), img)
    return img.convert("RGB")


def estimate_path_color(rgb):
    sub = rgb[:: max(1, rgb.shape[0] // 400), :: max(1, rgb.shape[1] // 400)].reshape(-1, 3).astype(np.int32)
    lum = sub @ np.array([299, 587, 114]) // 1000
    light = sub[lum >= (int(lum.min()) + int(lum.max())) / 2]
    q = light // 8
    keys = q[:, 0] * 1024 + q[:, 1] * 32 + q[:, 2]
    vals, cnt = np.unique(keys, return_counts=True)
    color = light[keys == vals[np.argmax(cnt)]].mean(axis=0)
    return tuple(int(round(v)) for v in color)


def color_distance(rgb, color):
    d = rgb.astype(np.float32) - np.array(color, dtype=np.float32)
    return np.sqrt((d * d).sum(axis=-1))


def otsu_threshold(dist):
    sample = dist[:: max(1, dist.shape[0] // 500), :: max(1, dist.shape[1] // 500)].ravel()
    hist, edges = np.histogram(sample, bins=256, range=(0, 442))
    p = hist / hist.sum()
    centers = (edges[:-1] + edges[1:]) / 2
    w0 = np.cumsum(p)
    m0 = np.cumsum(p * centers)
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (m0[-1] * w0 - m0) ** 2 / (w0 * (1 - w0))
    between[~np.isfinite(between)] = 0
    return float(np.clip(centers[np.argmax(between)], 30, 150))


def downsample_any(mask, max_side=500):
    h, w = mask.shape
    f = max(1, int(np.ceil(max(h, w) / max_side)))
    H, W = int(np.ceil(h / f)), int(np.ceil(w / f))
    pad = np.zeros((H * f, W * f), dtype=bool)
    pad[:h, :w] = mask
    return pad.reshape(H, f, W, f).any(axis=(1, 3)), f


def component_boxes(mask):
    H, W = mask.shape
    seen = np.zeros_like(mask)
    boxes = []
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        seen[y0, x0] = True
        q = deque([(y0, x0)])
        box = [x0, y0, x0, y0]
        while q:
            y, x = q.popleft()
            box = [min(box[0], x), min(box[1], y), max(box[2], x), max(box[3], y)]
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < H and 0 <= nx < W and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = True
                    q.append((ny, nx))
        boxes.append(box)
    return boxes


def find_maze_bbox(wall):
    small, f = downsample_any(wall)
    d = small.copy()
    d[1:, :] |= small[:-1, :]
    d[:-1, :] |= small[1:, :]
    d[:, 1:] |= small[:, :-1]
    d[:, :-1] |= small[:, 1:]
    boxes = component_boxes(d)
    if not boxes:
        raise ValueError("V obrázku nebyla nalezena žádná stěna.")
    box = max(boxes, key=lambda b: (b[2] - b[0] + 1) * (b[3] - b[1] + 1))
    changed = True
    while changed:
        changed = False
        for b in boxes:
            touches = not (b[2] < box[0] or b[0] > box[2] or b[3] < box[1] or b[1] > box[3])
            union = [min(box[0], b[0]), min(box[1], b[1]), max(box[2], b[2]), max(box[3], b[3])]
            if touches and union != box:
                box, changed = union, True
    h, w = wall.shape
    x0, y0 = max(0, (box[0] - 1) * f), max(0, (box[1] - 1) * f)
    x1, y1 = min(w, (box[2] + 2) * f), min(h, (box[3] + 2) * f)
    sub = wall[y0:y1, x0:x1]
    cols = np.nonzero(sub.mean(axis=0) > 0.02)[0]
    rows = np.nonzero(sub.mean(axis=1) > 0.02)[0]
    return x0 + cols[0], y0 + rows[0], x0 + cols[-1] + 1, y0 + rows[-1] + 1


def runs(line):
    line = line.astype(np.int8)
    change = np.nonzero(np.diff(line))[0] + 1
    starts = np.concatenate(([0], change))
    lengths = np.diff(np.concatenate((starts, [len(line)])))[1:-1]
    vals = line[starts][1:-1]
    return lengths[vals == 1], lengths[vals == 0]


def mode_length(lengths, min_len):
    lengths = lengths[lengths >= min_len]
    if len(lengths) == 0:
        return None
    return float(np.argmax(np.convolve(np.bincount(lengths), [1, 2, 1], mode="same")))


def estimate_widths(wall):
    h, w = wall.shape
    min_len = max(1, int(min(h, w) / 300))
    lines = [wall[y] for y in np.linspace(0, h - 1, min(h, 300)).astype(int)]
    lines += [wall[:, x] for x in np.linspace(0, w - 1, min(w, 300)).astype(int)]
    walls, paths = zip(*map(runs, lines))
    ww = mode_length(np.concatenate(walls), min_len)
    pw = mode_length(np.concatenate(paths), min_len)
    if ww is None or pw is None:
        raise ValueError("Nepodařilo se určit šířku cest a stěn.")
    return ww, pw


def axis_lattice(wall, axis, s):
    hist = (np.diff(wall.astype(np.int8), axis=axis) != 0).sum(axis=1 - axis)
    length = wall.shape[axis]
    xs = np.nonzero(hist >= max(1.0, 0.5 * s, 2.5 * float(np.median(hist))))[0]
    lines = []
    i = 0
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and xs[j + 1] - xs[j] <= 0.35 * s:
            j += 1
        weights = hist[xs[i:j + 1]]
        lines.append(float(((xs[i:j + 1] + 1.0) * weights).sum() / weights.sum()))
        i = j + 1
    bounds = [0.0] + [p for p in lines if 0 < p < length] + [float(length)]
    while len(bounds) > 2:
        lens = np.diff(bounds)
        k = int(np.argmin(lens))
        if lens[k] >= 0.5 * s:
            break
        if k == 0:
            del bounds[1]
        elif k == len(lens) - 1:
            del bounds[-2]
        else:
            del bounds[k if lens[k - 1] < lens[k + 1] else k + 1]
    out = [bounds[0]]
    for a, b in zip(bounds[:-1], bounds[1:]):
        n = max(1, int(round((b - a) / s)))
        out.extend(a + (b - a) * (i + 1) / n for i in range(n))
    out = np.array(out)
    return len(out) - 1, (out[:-1] + out[1:]) / 2


def recognize(path, tolerance=None):
    img = load_rgb(path)
    rgb = np.asarray(img)
    dist = color_distance(rgb, estimate_path_color(rgb))
    if tolerance is None:
        tolerance = otsu_threshold(dist)

    x0, y0, x1, y1 = find_maze_bbox(dist > tolerance)
    color = estimate_path_color(rgb[y0:y1, x0:x1])
    sub = color_distance(rgb, color)[y0:y1, x0:x1] > tolerance
    H, W = sub.shape

    ww, pw = estimate_widths(sub)
    thin = ww < 0.5 * pw
    s = (ww + pw) if thin else (ww + pw) / 2
    cols, xs = axis_lattice(sub, 1, s)
    rows, ys = axis_lattice(sub, 0, s)

    ii = np.zeros((H + 1, W + 1), dtype=np.int64)
    ii[1:, 1:] = sub.cumsum(0).cumsum(1)

    def span(a, b, n):
        i0 = min(n - 1, max(0, int(np.ceil(a - 0.5))))
        i1 = min(n - 1, int(np.floor(b - 0.5)))
        return i0, max(i0, i1) + 1

    def wall_frac(xa, ya, xb, yb):
        xa, xb = span(xa, xb, W)
        ya, yb = span(ya, yb, H)
        return (ii[yb, xb] - ii[ya, xb] - ii[yb, xa] + ii[ya, xa]) / ((xb - xa) * (yb - ya))

    def blocked(ya, yb, xa, xb, axis):
        prof = sub[slice(*span(ya, yb, H)), slice(*span(xa, xb, W))].mean(axis=axis)
        return prof.size == 0 or prof.max() > 0.5

    cell = float(np.median(np.concatenate((np.diff(xs), np.diff(ys))))) if rows > 1 else s
    agent = pw if thin else cell
    half = max(0.5, 0.3 * agent)

    free = np.array([[wall_frac(xs[c] - half, ys[r] - half, xs[c] + half, ys[r] + half) < 0.5
                      for c in range(cols)] for r in range(rows)], dtype=bool).reshape(rows, cols)
    open_e = np.zeros((rows, cols), dtype=bool)
    open_s = np.zeros((rows, cols), dtype=bool)
    for r, c in zip(*np.nonzero(free)):
        if c + 1 < cols and free[r, c + 1]:
            open_e[r, c] = not blocked(ys[r] - half, ys[r] + half, xs[c], xs[c + 1], 0)
        if r + 1 < rows and free[r + 1, c]:
            open_s[r, c] = not blocked(ys[r], ys[r + 1], xs[c] - half, xs[c] + half, 1)

    return Maze(rows=rows, cols=cols, free=free, open_e=open_e, open_s=open_s, image=img,
                bbox=(x0, y0, x1, y1), xs=xs + x0, ys=ys + y0, agent_size=agent,
                path_color=color, tolerance=tolerance, thin=bool(thin), wall_width=ww, path_width=pw)

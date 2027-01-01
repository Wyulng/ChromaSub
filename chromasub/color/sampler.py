from __future__ import annotations

from collections import Counter
from typing import Optional

import numpy as np
from PIL import Image

from chromasub.models import SampleResult

# Bottom-left speaker bust, then upper-center portrait head.
BUST_BOX = (0.00, 0.56, 0.28, 0.96)
HEAD_BOX = (0.32, 0.06, 0.70, 0.44)


def _as_rgb_array(image: Image.Image | np.ndarray) -> np.ndarray:
    if isinstance(image, np.ndarray):
        arr = image
        if arr.ndim == 2:
            arr = np.stack([arr, arr, arr], axis=-1)
        if arr.shape[-1] == 4:
            arr = arr[..., :3]
        return arr.astype(np.float32)
    rgb = image.convert("RGB")
    return np.asarray(rgb).astype(np.float32)


def _crop_ratio(arr: np.ndarray, box: tuple[float, float, float, float]) -> np.ndarray:
    h, w = arr.shape[:2]
    x0 = int(max(0, min(w - 1, round(box[0] * w))))
    y0 = int(max(0, min(h - 1, round(box[1] * h))))
    x1 = int(max(x0 + 1, min(w, round(box[2] * w))))
    y1 = int(max(y0 + 1, min(h, round(box[3] * h))))
    return arr[y0:y1, x0:x1]


def _rgb_to_hsv_arr(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    r = rgb[..., 0] / 255.0
    g = rgb[..., 1] / 255.0
    b = rgb[..., 2] / 255.0
    mx = np.maximum(np.maximum(r, g), b)
    mn = np.minimum(np.minimum(r, g), b)
    df = mx - mn
    h = np.zeros_like(mx)
    mask = df > 1e-6
    rmax = mask & (mx == r)
    gmax = mask & (mx == g) & ~rmax
    bmax = mask & (mx == b) & ~rmax & ~gmax
    h[rmax] = np.mod((g[rmax] - b[rmax]) / df[rmax], 6.0)
    h[gmax] = ((b[gmax] - r[gmax]) / df[gmax]) + 2.0
    h[bmax] = ((r[bmax] - g[bmax]) / df[bmax]) + 4.0
    h *= 60.0
    s = np.zeros_like(mx)
    nz = mx > 1e-6
    s[nz] = df[nz] / mx[nz]
    return h, s, mx


def _skin_mask(rgb: np.ndarray, h: np.ndarray, s: np.ndarray, v: np.ndarray) -> np.ndarray:
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    return (
        (h >= 8.0)
        & (h <= 45.0)
        & (s >= 0.10)
        & (s <= 0.58)
        & (v >= 0.50)
        & (r > g)
        & (g >= b - 2)
        & ((r - g) < 55)
        & ((g - b) > 4)
    )


def _background_mask(rgb: np.ndarray) -> np.ndarray:
    h, w = rgb.shape[:2]
    edge_w = max(2, min(6, w // 18))
    edge_h = max(2, min(6, h // 18))
    edges = np.concatenate(
        [
            rgb[:edge_h].reshape(-1, 3),
            rgb[-edge_h:].reshape(-1, 3),
            rgb[:, :edge_w].reshape(-1, 3),
            rgb[:, -edge_w:].reshape(-1, 3),
        ],
        axis=0,
    )
    quantized = (edges // 16).astype(np.int16)
    keys = [tuple(int(v) for v in row) for row in quantized]
    common = [np.array(k, dtype=np.float32) * 16.0 + 8.0 for k, _ in Counter(keys).most_common(8)]
    mask = np.zeros(rgb.shape[:2], dtype=bool)
    for color in common:
        dist = np.sqrt(((rgb - color) ** 2).sum(axis=2))
        mask |= dist < 28.0
    return mask


def _region_stats(crop: np.ndarray) -> dict:
    h, s, v = _rgb_to_hsv_arr(crop)
    r, g, b = crop[..., 0], crop[..., 1], crop[..., 2]
    lum = 0.2126 * r + 0.7152 * g + 0.0722 * b
    near_black = (v < 0.14) | (lum < 28)
    near_white = (v > 0.93) & (s < 0.18)
    low_sat = s < 0.18
    skin = _skin_mask(crop, h, s, v)
    background = _background_mask(crop)
    hair = ~(near_black | near_white | low_sat | skin | background)
    return {
        "h": h,
        "s": s,
        "v": v,
        "lum": lum,
        "skin": skin,
        "hair": hair,
        "near_black": near_black,
        "near_white": near_white,
        "low_sat": low_sat,
        "skin_ratio": float(skin.mean()) if skin.size else 0.0,
        "hair_pixels": int(hair.sum()),
        "black_ratio": float(near_black.mean()) if near_black.size else 0.0,
        "white_ratio": float(((near_white | ((v > 0.82) & (s < 0.16))).mean()) if v.size else 0.0),
        "median_lum": float(np.median(lum)) if lum.size else 0.0,
        "median_sat": float(np.median(s)) if s.size else 0.0,
    }


def _looks_like_portrait(stats: dict) -> bool:
    # A speaker bust / portrait has facial skin plus a usable hair cluster.
    # Static logos and empty classroom backgrounds fail this check.
    return stats["skin_ratio"] >= 0.035 and stats["hair_pixels"] >= 80


def _cluster_hair(crop: np.ndarray, stats: dict) -> Optional[tuple[int, int, int]]:
    hair = stats["hair"]
    if int(hair.sum()) < 60:
        return None
    h = stats["h"][hair]
    s = stats["s"][hair]
    rgb = crop[hair]
    bins = (h // 15.0).astype(np.int16)
    best_score = -1.0
    best_sel = None
    for bn, count in Counter(bins.tolist()).items():
        sel = bins == bn
        if int(sel.sum()) < 40:
            continue
        score = float(count) * float(s[sel].mean())
        # Prefer mid/high value hair over muddy background leftovers.
        score *= 0.55 + 0.45 * float(stats["v"][hair][sel].mean())
        if score > best_score:
            best_score = score
            best_sel = sel
    if best_sel is None:
        return None
    chosen = rgb[best_sel]
    median = np.median(chosen, axis=0)
    return int(round(median[0])), int(round(median[1])), int(round(median[2]))


def _achromatic_reason(crop: np.ndarray, stats: dict) -> Optional[str]:
    if stats["hair_pixels"] >= 80:
        return None
    if stats["skin_ratio"] < 0.03:
        return None
    # Use non-skin pixels. Beige walls alone should not trigger this path
    # unless a large dark or light hair mass is also present.
    leftover = ~stats["skin"]
    if int(leftover.sum()) < 80:
        return None
    lum = stats["lum"][leftover]
    sat = stats["s"][leftover]
    dark_ratio = float(((lum < 55) & (sat < 0.25)).mean())
    light_ratio = float(((lum > 185) & (sat < 0.16)).mean())
    if dark_ratio >= 0.22:
        return "black_hair"
    if light_ratio >= 0.55 and dark_ratio < 0.08:
        return "silver_hair"
    return None


def _sample_region(arr: np.ndarray, box: tuple[float, float, float, float], name: str) -> Optional[SampleResult]:
    crop = _crop_ratio(arr, box)
    if crop.size == 0:
        return None
    stats = _region_stats(crop)
    if not _looks_like_portrait(stats):
        reason = _achromatic_reason(crop, stats)
        if reason:
            return SampleResult(
                hair=(0, 0, 0),
                region=name,
                fallback=True,
                reason=reason,
                hair_pixels=stats["hair_pixels"],
                skin_ratio=stats["skin_ratio"],
            )
        return None
    hair = _cluster_hair(crop, stats)
    if hair is None:
        reason = _achromatic_reason(crop, stats) or "no_cluster"
        return SampleResult(
            hair=(0, 0, 0),
            region=name,
            fallback=True,
            reason=reason,
            hair_pixels=stats["hair_pixels"],
            skin_ratio=stats["skin_ratio"],
        )
    return SampleResult(
        hair=hair,
        region=name,
        fallback=False,
        reason="ok",
        hair_pixels=stats["hair_pixels"],
        skin_ratio=stats["skin_ratio"],
    )


def sample_hair_color(image: Image.Image | np.ndarray) -> SampleResult:
    """Sample character hair color from a game client capture.

    Checks the bottom-left speaker bust first, then the upper-center portrait head.
    """
    arr = _as_rgb_array(image)
    if arr.size == 0:
        return SampleResult(hair=(200, 208, 220), region="none", fallback=True, reason="empty")

    bust = _sample_region(arr, BUST_BOX, "bust")
    if bust and not bust.fallback:
        return bust
    if bust and bust.fallback and bust.reason in {"black_hair", "silver_hair"}:
        # Confirm with the head region when possible, but keep the achromatic fallback.
        head = _sample_region(arr, HEAD_BOX, "head")
        if head and not head.fallback:
            return head
        return bust

    head = _sample_region(arr, HEAD_BOX, "head")
    if head and not head.fallback:
        return head
    if head and head.fallback:
        return head
    if bust and bust.fallback:
        return bust

    return SampleResult(
        hair=(200, 208, 220),
        region="none",
        fallback=True,
        reason="cg_or_empty",
        hair_pixels=0,
        skin_ratio=0.0,
    )

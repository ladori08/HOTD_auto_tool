from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from playwright.sync_api import Page

from .config import Region


@dataclass
class Match:
    center: tuple[int, int]
    score: float
    box: tuple[int, int, int, int]
    template: Path


def page_screenshot_bgr(page: Page) -> np.ndarray:
    data = page.screenshot(type="png", full_page=False)
    arr = np.frombuffer(data, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise RuntimeError("Failed to decode page screenshot.")
    return img


def crop(img: np.ndarray, region: Region) -> np.ndarray:
    x, y, w, h = region.tuple()
    return img[y : y + h, x : x + w]


def read_template(path: Path) -> np.ndarray:
    img = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if img is None:
        raise FileNotFoundError(f"Template not readable: {path}")
    return img


def match_template(
    screen: np.ndarray,
    template_path: Path,
    *,
    region: Region | None = None,
    threshold: float = 0.82,
    scales: list[float] | None = None,
    mask_white_lock: bool = False,
) -> Match | None:
    search = crop(screen, region) if region else screen
    offset_x = region.x if region else 0
    offset_y = region.y if region else 0
    template = read_template(template_path)
    scales = scales or [1.0]

    best: Match | None = None
    for scale in scales:
        if scale != 1.0:
            tpl = cv2.resize(template, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        else:
            tpl = template
        th, tw = tpl.shape[:2]
        sh, sw = search.shape[:2]
        if th > sh or tw > sw or th < 5 or tw < 5:
            continue

        mask = None
        if mask_white_lock:
            hsv = cv2.cvtColor(tpl, cv2.COLOR_BGR2HSV)
            white = cv2.inRange(hsv, np.array([0, 0, 180]), np.array([179, 80, 255]))
            mask = cv2.bitwise_not(white)
            if cv2.countNonZero(mask) < int(mask.size * 0.25):
                mask = None

        method = cv2.TM_CCORR_NORMED if mask is not None else cv2.TM_CCOEFF_NORMED
        result = cv2.matchTemplate(search, tpl, method, mask=mask)
        _, max_val, _, max_loc = cv2.minMaxLoc(result)
        if best is None or max_val > best.score:
            x, y = max_loc
            best = Match(
                center=(offset_x + x + tw // 2, offset_y + y + th // 2),
                score=float(max_val),
                box=(offset_x + x, offset_y + y, tw, th),
                template=template_path,
            )
    if best and best.score >= threshold:
        return best
    return None


def save_png(path: Path, img: np.ndarray) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), img):
        raise RuntimeError(f"Failed to write image: {path}")

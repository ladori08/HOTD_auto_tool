from __future__ import annotations

import re
import time
from pathlib import Path

import cv2
import numpy as np
from playwright.sync_api import Page

from .config import KeyReaderConfig
from .image_utils import crop, page_screenshot_bgr, save_png
from .logger import BotLogger


class KeyReader:
    def __init__(self, cfg: KeyReaderConfig, digit_templates_dir: Path, logger: BotLogger) -> None:
        self.cfg = cfg
        self.digit_templates_dir = digit_templates_dir
        self.logger = logger
        self.templates = self._load_digit_templates()

    def _load_digit_templates(self) -> dict[str, list[np.ndarray]]:
        templates: dict[str, list[np.ndarray]] = {str(i): [] for i in range(10)}
        for path in sorted(self.digit_templates_dir.glob("*.png")):
            digit = path.stem[0]
            if digit not in templates:
                continue
            img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
            if img is not None:
                templates[digit].append(self._prepare_digit(img))
        return templates

    def read(self, page: Page) -> int:
        for selector in self.cfg.dom_selectors:
            value = self._read_dom(page, selector)
            if value is not None:
                self.logger.info("Read key_count=%s from DOM selector=%s", value, selector)
                return value

        last_error = "unknown"
        for attempt in range(1, self.cfg.retries + 1):
            try:
                value = self._read_screenshot(page)
                self.logger.info("Read key_count=%s from screenshot attempt=%s", value, attempt)
                return value
            except Exception as exc:
                last_error = str(exc)
                self.logger.warning("Key OCR attempt %s failed: %s", attempt, exc)
                time.sleep(self.cfg.retry_delay_sec)
        raise RuntimeError(f"Cannot read key count after retries: {last_error}")

    def _read_dom(self, page: Page, selector: str) -> int | None:
        try:
            texts = page.locator(selector).all_text_contents()
        except Exception:
            return None
        for text in texts:
            match = re.search(r"\d+", text.replace(",", ""))
            if match:
                return int(match.group(0))
        return None

    def _read_screenshot(self, page: Page) -> int:
        if not any(self.templates.values()):
            raise RuntimeError(
                f"No digit templates found in {self.digit_templates_dir}. "
                "Run tools/create_digit_template.py or add 0-9 PNG templates."
            )
        screen = page_screenshot_bgr(page)
        roi = crop(screen, self.cfg.region)
        debug_path = Path("screenshots") / f"key_region_{int(time.time())}.png"
        save_png(debug_path, roi)
        gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
        attempts = [
            ("bright", cv2.threshold(gray, self.cfg.threshold, 255, cv2.THRESH_BINARY)[1]),
            ("dark_outline", cv2.threshold(gray, 120, 255, cv2.THRESH_BINARY_INV)[1]),
            (
                "adaptive_dark",
                cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, 11, 4),
            ),
        ]

        best_error = "unknown"
        best_score = -1.0
        for mode, binary in attempts:
            binary = cv2.resize(binary, None, fx=self.cfg.scale, fy=self.cfg.scale, interpolation=cv2.INTER_NEAREST)
            boxes = self._digit_boxes(binary)
            if not boxes:
                best_error = f"No digit contours in key crop mode={mode}."
                continue
            try:
                value, digits, scores = self._read_digits_from_boxes(binary, boxes)
            except RuntimeError as exc:
                score = self._extract_error_score(str(exc))
                if score > best_score:
                    best_score = score
                    best_error = f"{exc} mode={mode}"
                continue
            self.logger.info(
                "OCR digits=%s scores=%s mode=%s",
                digits,
                ",".join(f"{s:.2f}" for s in scores),
                mode,
            )
            return value
        raise RuntimeError(best_error)

    def _digit_boxes(self, binary: np.ndarray) -> list[tuple[int, int, int, int]]:
        contours, _ = cv2.findContours(binary, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        boxes: list[tuple[int, int, int, int]] = []
        img_h, img_w = binary.shape[:2]
        for c in contours:
            x, y, w, h = cv2.boundingRect(c)
            if h < 20 or w < 2 or (w * h) < 40:
                continue
            if w > img_w * 0.85 and h > img_h * 0.85:
                continue
            boxes.append((x, y, w, h))
        boxes = self._merge_digit_boxes(sorted(boxes, key=lambda b: b[0]))
        return self._split_wide_boxes(boxes)

    def _read_digits_from_boxes(
        self,
        binary: np.ndarray,
        boxes: list[tuple[int, int, int, int]],
    ) -> tuple[int, str, list[float]]:
        digits: list[str] = []
        scores: list[float] = []
        for box in boxes:
            x, y, w, h = box
            digit_img = binary[max(0, y - 2) : y + h + 2, max(0, x - 2) : x + w + 2]
            digit, score = self._classify_digit(digit_img)
            if score < self.cfg.min_confidence:
                raise RuntimeError(f"Low confidence digit={digit} score={score:.3f}")
            digits.append(digit)
            scores.append(score)
        return int("".join(digits)), "".join(digits), scores

    @staticmethod
    def _prepare_digit(img: np.ndarray) -> np.ndarray:
        _, binary = cv2.threshold(img, 127, 255, cv2.THRESH_BINARY)
        return cv2.resize(binary, (24, 36), interpolation=cv2.INTER_NEAREST)

    @staticmethod
    def _merge_digit_boxes(boxes: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
        if not boxes:
            return []
        merged = [boxes[0]]
        for x, y, w, h in boxes[1:]:
            px, py, pw, ph = merged[-1]
            if x <= px + pw + 2:
                nx = min(px, x)
                ny = min(py, y)
                merged[-1] = (nx, ny, max(px + pw, x + w) - nx, max(py + ph, y + h) - ny)
            else:
                merged.append((x, y, w, h))
        return merged

    @staticmethod
    def _split_wide_boxes(boxes: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
        split: list[tuple[int, int, int, int]] = []
        for x, y, w, h in boxes:
            if h > 0 and w > h * 1.15:
                digit_count = max(2, min(4, round(w / max(1, h * 0.75))))
                step = w / digit_count
                for idx in range(digit_count):
                    sx = int(round(x + idx * step))
                    ex = int(round(x + (idx + 1) * step))
                    split.append((sx, y, max(1, ex - sx), h))
            else:
                split.append((x, y, w, h))
        return split

    @staticmethod
    def _extract_error_score(error: str) -> float:
        match = re.search(r"score=([0-9.]+)", error)
        return float(match.group(1)) if match else -1.0

    def _classify_digit(self, img: np.ndarray) -> tuple[str, float]:
        sample = self._prepare_digit(img)
        best_digit = "?"
        best_score = -1.0
        for digit, templates in self.templates.items():
            for tpl in templates:
                score = float(cv2.matchTemplate(sample, tpl, cv2.TM_CCOEFF_NORMED)[0][0])
                if score > best_score:
                    best_digit = digit
                    best_score = score
        return best_digit, best_score

from __future__ import annotations

import re
import time
from datetime import datetime
from pathlib import Path

import cv2
import numpy as np
from playwright.sync_api import Page

from .config import AppConfig, ClickTarget
from .image_utils import Match, match_template, page_screenshot_bgr, save_png
from .logger import BotLogger


class PageNavigator:
    def __init__(self, cfg: AppConfig, logger: BotLogger) -> None:
        self.cfg = cfg
        self.logger = logger
        self.capture_dir: Path | None = None
        self.capture_index = 0
        if cfg.session.capture_flow:
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            self.capture_dir = cfg.paths.screenshots_dir / f"capture_flow_{stamp}"
            self.capture_dir.mkdir(parents=True, exist_ok=True)

    def wait_page_ready(self, page: Page) -> None:
        page.wait_for_load_state("domcontentloaded", timeout=int(self.cfg.timeouts.page_load_sec * 1000))
        try:
            page.wait_for_load_state("networkidle", timeout=15_000)
        except Exception:
            self.logger.warning("Network idle wait timed out; continuing with visual flow.")
        try:
            page.locator("canvas").first.wait_for(timeout=int(self.cfg.timeouts.canvas_wait_sec * 1000))
            self.logger.info("Canvas detected.")
        except Exception:
            self.logger.warning("Canvas wait timed out; continuing with screenshot stability checks.")
        self.wait_visual_stable(page, reason="initial page ready")

    def wait_visual_stable(self, page: Page, *, reason: str) -> bool:
        deadline = time.monotonic() + self.cfg.timeouts.visual_stable_timeout_sec
        required_stable_until = 0.0
        previous: np.ndarray | None = None
        last_diff = 999.0

        while time.monotonic() < deadline:
            current = page_screenshot_bgr(page)
            gray = cv2.cvtColor(current, cv2.COLOR_BGR2GRAY)
            gray = cv2.resize(gray, (0, 0), fx=0.25, fy=0.25, interpolation=cv2.INTER_AREA)

            if previous is not None:
                diff = float(cv2.absdiff(previous, gray).mean())
                last_diff = diff
                if diff <= self.cfg.timeouts.visual_diff_threshold:
                    if required_stable_until == 0.0:
                        required_stable_until = time.monotonic() + self.cfg.timeouts.visual_stable_sec
                    elif time.monotonic() >= required_stable_until:
                        self.logger.info("Screen stable for %s diff=%.3f", reason, diff)
                        return True
                else:
                    required_stable_until = 0.0

            previous = gray
            time.sleep(self.cfg.timeouts.visual_check_interval_sec)

        self.logger.warning("Visual stable wait timed out for %s last_diff=%.3f", reason, last_diff)
        return False

    def _capture(self, page: Page, label: str) -> None:
        if not self.capture_dir:
            return
        self.capture_index += 1
        safe_label = re.sub(r"[^A-Za-z0-9_.-]+", "_", label).strip("_")[:90]
        path = self.capture_dir / f"{self.capture_index:04d}_{safe_label}.png"
        save_png(path, page_screenshot_bgr(page))
        self.logger.info("Captured flow screenshot: %s", path)

    def _pause_for_capture(self, step: str) -> None:
        if not self.capture_dir:
            return
        try:
            input(f"[capture-flow] Ready for step '{step}'. Press Enter to continue...")
        except EOFError:
            self.logger.warning("Capture-flow pause skipped because stdin is not interactive.")

    def find_target(self, page: Page, target: ClickTarget) -> Match | None:
        if not target.template:
            return None
        screen = page_screenshot_bgr(page)
        template_path = self.cfg.paths.ui_templates_dir / target.template
        return match_template(
            screen,
            template_path,
            region=target.region,
            threshold=target.threshold,
            scales=[0.85, 0.9, 1.0, 1.1, 1.2],
        )

    def wait_for_target(self, page: Page, target_name: str, timeout_sec: float | None = None) -> bool:
        target = self.cfg.targets.get(target_name)
        if not target:
            raise KeyError(f"Wait target not configured: {target_name}")
        if not target.template:
            raise ValueError(f"Cannot wait for target without template: {target_name}")

        deadline = time.monotonic() + (timeout_sec if timeout_sec is not None else target.timeout_sec)
        while time.monotonic() < deadline:
            match = self.find_target(page, target)
            if match:
                self.logger.info(
                    "Target visible %s via template %s score=%.3f at %s",
                    target.name,
                    target.template,
                    match.score,
                    match.center,
                )
                return True
            time.sleep(0.4)
        self.logger.warning("Timed out waiting for target: %s", target_name)
        return False

    def click_target(self, page: Page, target: ClickTarget) -> bool:
        for attempt in range(1, target.retries + 1):
            if target.template:
                deadline = time.monotonic() + target.timeout_sec
                while time.monotonic() < deadline:
                    match = self.find_target(page, target)
                    if match:
                        self.logger.info(
                            "Click %s via template %s score=%.3f at %s",
                            target.name,
                            target.template,
                            match.score,
                            match.center,
                        )
                        if target.wait_stable_before_click:
                            self.wait_visual_stable(page, reason=f"before click {target.name}")
                        page.mouse.click(*match.center)
                        time.sleep(target.delay_after_sec)
                        return True
                    time.sleep(0.4)
            if target.point:
                if target.wait_stable_before_click:
                    self.wait_visual_stable(page, reason=f"before fallback click {target.name}")
                self.logger.info("Click %s via fallback point %s attempt=%s", target.name, target.point, attempt)
                page.mouse.click(*target.point)
                time.sleep(target.delay_after_sec)
                return True
        self.logger.error("Failed to click target: %s", target.name)
        return False

    def tap_until_visible(
        self,
        page: Page,
        tap_target_name: str,
        visible_target_name: str,
        timeout_sec: float,
        delay_sec: float,
    ) -> None:
        tap_target = self.cfg.targets.get(tap_target_name)
        if not tap_target:
            raise KeyError(f"Tap target not configured: {tap_target_name}")

        deadline = time.monotonic() + timeout_sec
        attempt = 0
        while time.monotonic() < deadline:
            if self.wait_for_target(page, visible_target_name, timeout_sec=0.8):
                return
            attempt += 1
            self.logger.info(
                "Tap until visible %s -> %s attempt=%s",
                tap_target_name,
                visible_target_name,
                attempt,
            )
            self.click_target(page, tap_target)
            time.sleep(delay_sec)
        raise RuntimeError(f"Target {visible_target_name} did not appear after tapping {tap_target_name}")

    def click_named(self, page: Page, name: str) -> None:
        if name.startswith("sleep:"):
            seconds = float(name.split(":", 1)[1])
            self.logger.info("Sleep %.2fs", seconds)
            time.sleep(seconds)
            return
        if name == "wait_stable":
            self.wait_visual_stable(page, reason="flow wait_stable")
            return
        if name.startswith("wait_for:"):
            parts = name.split(":")
            target_name = parts[1]
            timeout_sec = float(parts[2]) if len(parts) > 2 else None
            if not self.wait_for_target(page, target_name, timeout_sec=timeout_sec):
                raise RuntimeError(f"Cannot see required target: {target_name}")
            return
        if name.startswith("optional_wait_for:"):
            parts = name.split(":")
            target_name = parts[1]
            timeout_sec = float(parts[2]) if len(parts) > 2 else None
            self.wait_for_target(page, target_name, timeout_sec=timeout_sec)
            return
        if name.startswith("tap_until:"):
            _, tap_target_name, visible_target_name, timeout_sec, delay_sec = name.split(":", 4)
            self.tap_until_visible(
                page,
                tap_target_name,
                visible_target_name,
                timeout_sec=float(timeout_sec),
                delay_sec=float(delay_sec),
            )
            return
        if name.startswith("optional:"):
            optional_name = name.split(":", 1)[1]
            target = self.cfg.targets.get(optional_name)
            if not target:
                raise KeyError(f"Optional flow target not configured: {optional_name}")
            if not self.click_target(page, target):
                self.logger.warning("Optional target not found, skipped: %s", optional_name)
            return
        if name.startswith("repeat:"):
            _, target_name, count, delay = name.split(":", 3)
            for idx in range(int(count)):
                self.logger.info("Repeat %s %s/%s", target_name, idx + 1, count)
                self.click_named(page, target_name)
                time.sleep(float(delay))
            return
        target = self.cfg.targets.get(name)
        if not target:
            raise KeyError(f"Flow target not configured: {name}")
        if not self.click_target(page, target):
            raise RuntimeError(f"Cannot click required target: {name}")

    def run_initial_flow(self, page: Page) -> None:
        self.wait_page_ready(page)
        for idx, step in enumerate(self.cfg.flow, start=1):
            self._capture(page, f"before_{idx:02d}_{step}")
            self._pause_for_capture(step)
            self.click_named(page, step)
            self._capture(page, f"after_{idx:02d}_{step}")
            if self.capture_dir and step != "wait_stable":
                self.wait_visual_stable(page, reason=f"capture after {step}")
                self._capture(page, f"stable_{idx:02d}_{step}")

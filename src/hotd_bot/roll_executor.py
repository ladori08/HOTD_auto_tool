from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from playwright.sync_api import Page

from .config import AppConfig
from .image_utils import page_screenshot_bgr, save_png
from .logger import BotLogger
from .page_navigator import PageNavigator
from .roll_planner import RollPlan
from .target_detector import TargetDetector


class RollExecutor:
    def __init__(
        self,
        cfg: AppConfig,
        navigator: PageNavigator,
        detector: TargetDetector,
        logger: BotLogger,
    ) -> None:
        self.cfg = cfg
        self.navigator = navigator
        self.detector = detector
        self.logger = logger

    def execute(self, page: Page, plan: RollPlan, session_id: int) -> list[Path]:
        found_screenshots: list[Path] = []
        first_roll = True
        roll_order = self.cfg.session.roll_order
        sequence: list[tuple[str, int]] = []
        if roll_order == "single_first":
            sequence = [("x1", plan.single_rolls), ("x10", plan.ten_rolls)]
        elif roll_order == "ten_first":
            sequence = [("x10", plan.ten_rolls), ("x1", plan.single_rolls)]
        else:
            raise ValueError(f"Unsupported roll_order: {roll_order}")

        for mode, count in sequence:
            target_name = "roll_x1" if mode == "x1" else "roll_x10"
            for i in range(count):
                self.logger.info("Roll %s %s/%s", mode, i + 1, count)
                self._click_roll(page, target_name, first_roll)
                first_roll = False
                found_screenshots.extend(self._wait_and_detect(page, session_id, mode, i + 1))
                if found_screenshots:
                    self.logger.info("Stopping rolls immediately because target was detected.")
                    return found_screenshots

        return found_screenshots

    def _click_roll(self, page: Page, target_name: str, first_roll: bool) -> None:
        if first_roll:
            shop_target = f"{target_name}_shop"
            if shop_target in self.cfg.targets:
                try:
                    self.navigator.click_named(page, shop_target)
                    return
                except Exception:
                    self.logger.warning("Shop roll target failed; falling back to %s", target_name)
        self.navigator.click_named(page, target_name)

    def _wait_and_detect(self, page: Page, session_id: int, mode: str, index: int) -> list[Path]:
        time.sleep(self.cfg.timeouts.result_wait_sec)
        screen = page_screenshot_bgr(page)
        detection = self.detector.detect(screen)
        if not detection.found:
            return []
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = self.cfg.paths.screenshots_dir / f"target_session{session_id}_{mode}_{index}_{stamp}.png"
        save_png(path, screen)
        self.logger.info("Saved target evidence: %s", path)
        return [path]

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .config import DetectorConfig, Region
from .image_utils import crop, match_template
from .logger import BotLogger


@dataclass
class TargetDetection:
    found: bool
    score: float = 0.0
    template: Path | None = None
    slot_index: int | None = None
    center: tuple[int, int] | None = None


class TargetDetector:
    def __init__(self, cfg: DetectorConfig, templates_dir: Path, logger: BotLogger) -> None:
        self.cfg = cfg
        self.templates = sorted(templates_dir.glob("*.png"))
        self.priority_templates = [p for p in self.templates if p.stem.startswith("target_outfit1")]
        self.secondary_templates = [p for p in self.templates if p not in self.priority_templates]
        self.logger = logger
        if not self.templates:
            self.logger.warning("No target templates in %s. Target detection will always be false.", templates_dir)

    def detect(self, screen: np.ndarray) -> TargetDetection:
        if not self.templates:
            return TargetDetection(False)

        priority = self._detect_with_templates(screen, self.priority_templates)
        if priority.found:
            self.logger.info(
                "Priority target detected template=%s score=%.3f slot=%s center=%s",
                priority.template,
                priority.score,
                priority.slot_index,
                priority.center,
            )
            return priority
        return self._detect_with_templates(screen, self.secondary_templates)

    def _detect_with_templates(self, screen: np.ndarray, templates: list[Path]) -> TargetDetection:
        regions = self._slot_regions() or [self.cfg.result_region]
        best = TargetDetection(False)
        for slot_index, region in enumerate(regions):
            for template in templates:
                match = match_template(
                    screen,
                    template,
                    region=region,
                    threshold=self.cfg.threshold,
                    scales=self.cfg.scales,
                    mask_white_lock=self.cfg.mask_lock,
                )
                if match and match.score > best.score:
                    best = TargetDetection(True, match.score, template, slot_index, match.center)
        if best.found:
            self.logger.info(
                "Target detected template=%s score=%.3f slot=%s center=%s",
                best.template,
                best.score,
                best.slot_index,
                best.center,
            )
        return best

    def _slot_regions(self) -> list[Region]:
        grid = self.cfg.slot_grid
        if not grid:
            return []
        cols = int(grid["cols"])
        rows = int(grid["rows"])
        gap_x = int(grid.get("gap_x", 0))
        gap_y = int(grid.get("gap_y", 0))
        slot_w = int(grid["slot_w"])
        slot_h = int(grid["slot_h"])
        start_x = int(grid["x"])
        start_y = int(grid["y"])
        regions = []
        for row in range(rows):
            for col in range(cols):
                regions.append(
                    Region(
                        start_x + col * (slot_w + gap_x),
                        start_y + row * (slot_h + gap_y),
                        slot_w,
                        slot_h,
                    )
                )
        return regions

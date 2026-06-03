from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass
class Region:
    x: int
    y: int
    w: int
    h: int

    @classmethod
    def from_mapping(cls, data: dict[str, Any]) -> "Region":
        return cls(int(data["x"]), int(data["y"]), int(data["w"]), int(data["h"]))

    def tuple(self) -> tuple[int, int, int, int]:
        return self.x, self.y, self.w, self.h


@dataclass
class ClickTarget:
    name: str
    point: tuple[int, int] | None = None
    template: str | None = None
    region: Region | None = None
    threshold: float = 0.82
    retries: int = 3
    timeout_sec: float = 15.0
    delay_after_sec: float = 0.5
    wait_stable_before_click: bool = True

    @classmethod
    def from_mapping(cls, name: str, data: dict[str, Any]) -> "ClickTarget":
        point = data.get("point")
        return cls(
            name=name,
            point=(int(point[0]), int(point[1])) if point else None,
            template=data.get("template"),
            region=Region.from_mapping(data["region"]) if data.get("region") else None,
            threshold=float(data.get("threshold", 0.82)),
            retries=int(data.get("retries", 3)),
            timeout_sec=float(data.get("timeout_sec", 15.0)),
            delay_after_sec=float(data.get("delay_after_sec", 0.5)),
            wait_stable_before_click=bool(data.get("wait_stable_before_click", True)),
        )


@dataclass
class BrowserConfig:
    url: str
    executable_path: str | None
    viewport_width: int
    viewport_height: int
    slow_mo_ms: int = 0
    launch_timeout_sec: float = 45.0


@dataclass
class PathsConfig:
    ui_templates_dir: Path
    target_templates_dir: Path
    digit_templates_dir: Path
    screenshots_dir: Path
    logs_dir: Path


@dataclass
class TimeoutsConfig:
    page_load_sec: float = 60.0
    loading_sec: float = 60.0
    session_sec: float = 900.0
    result_wait_sec: float = 8.0
    canvas_wait_sec: float = 45.0
    startup_visual_timeout_sec: float = 60.0
    startup_log_interval_sec: float = 5.0
    startup_non_blank_mean: float = 8.0
    startup_non_blank_std: float = 8.0
    visual_stable_sec: float = 1.2
    visual_stable_timeout_sec: float = 30.0
    visual_check_interval_sec: float = 0.4
    visual_diff_threshold: float = 1.5


@dataclass
class KeyReaderConfig:
    region: Region
    min_confidence: float = 0.62
    retries: int = 3
    retry_delay_sec: float = 1.0
    threshold: int = 170
    scale: int = 4
    dom_selectors: list[str] = field(default_factory=list)


@dataclass
class DetectorConfig:
    result_region: Region
    slot_grid: dict[str, int] | None = None
    threshold: float = 0.72
    scales: list[float] = field(default_factory=lambda: [0.85, 0.95, 1.0, 1.1, 1.2])
    mask_lock: bool = True


@dataclass
class SessionConfig:
    max_sessions: int = 0
    keep_browser_on_target: bool = True
    dry_run: bool = False
    capture_flow: bool = False
    roll_order: str = "ten_first"


@dataclass
class AppConfig:
    browser: BrowserConfig
    paths: PathsConfig
    timeouts: TimeoutsConfig
    key_reader: KeyReaderConfig
    detector: DetectorConfig
    session: SessionConfig
    targets: dict[str, ClickTarget]
    flow: list[str]


def _resolve_path(base: Path, value: str) -> Path:
    p = Path(value)
    return p if p.is_absolute() else (base / p).resolve()


def load_config(path: Path) -> AppConfig:
    base = path.resolve().parent
    with path.open("r", encoding="utf-8") as fh:
        raw = yaml.safe_load(fh)

    paths_raw = raw["paths"]
    paths = PathsConfig(
        ui_templates_dir=_resolve_path(base, paths_raw["ui_templates_dir"]),
        target_templates_dir=_resolve_path(base, paths_raw["target_templates_dir"]),
        digit_templates_dir=_resolve_path(base, paths_raw["digit_templates_dir"]),
        screenshots_dir=_resolve_path(base, paths_raw["screenshots_dir"]),
        logs_dir=_resolve_path(base, paths_raw["logs_dir"]),
    )
    for p in vars(paths).values():
        Path(p).mkdir(parents=True, exist_ok=True)

    targets = {
        name: ClickTarget.from_mapping(name, data)
        for name, data in raw.get("targets", {}).items()
    }

    return AppConfig(
        browser=BrowserConfig(**raw["browser"]),
        paths=paths,
        timeouts=TimeoutsConfig(**raw.get("timeouts", {})),
        key_reader=KeyReaderConfig(
            region=Region.from_mapping(raw["key_reader"]["region"]),
            min_confidence=float(raw["key_reader"].get("min_confidence", 0.62)),
            retries=int(raw["key_reader"].get("retries", 3)),
            retry_delay_sec=float(raw["key_reader"].get("retry_delay_sec", 1.0)),
            threshold=int(raw["key_reader"].get("threshold", 170)),
            scale=int(raw["key_reader"].get("scale", 4)),
            dom_selectors=list(raw["key_reader"].get("dom_selectors", [])),
        ),
        detector=DetectorConfig(
            result_region=Region.from_mapping(raw["detector"]["result_region"]),
            slot_grid=raw["detector"].get("slot_grid"),
            threshold=float(raw["detector"].get("threshold", 0.72)),
            scales=[float(v) for v in raw["detector"].get("scales", [1.0])],
            mask_lock=bool(raw["detector"].get("mask_lock", True)),
        ),
        session=SessionConfig(**raw.get("session", {})),
        targets=targets,
        flow=list(raw.get("flow", [])),
    )

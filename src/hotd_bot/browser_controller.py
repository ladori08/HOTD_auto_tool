from __future__ import annotations

import time
from pathlib import Path

from playwright.sync_api import Browser, Page, Playwright, sync_playwright

from .config import BrowserConfig
from .logger import BotLogger


DEFAULT_COC_COC_PATHS = [
    r"C:\Program Files\CocCoc\Browser\Application\browser.exe",
    r"C:\Program Files (x86)\CocCoc\Browser\Application\browser.exe",
    r"C:\Users\Admin\AppData\Local\CocCoc\Browser\Application\browser.exe",
]


class BrowserController:
    def __init__(self, cfg: BrowserConfig, logger: BotLogger) -> None:
        self.cfg = cfg
        self.logger = logger
        self.playwright: Playwright | None = None
        self.browser: Browser | None = None
        self.page: Page | None = None

    def _resolve_executable(self) -> str:
        if self.cfg.executable_path:
            path = Path(self.cfg.executable_path)
            if path.exists():
                return str(path)
            raise FileNotFoundError(f"Coc Coc executable not found: {path}")
        for candidate in DEFAULT_COC_COC_PATHS:
            if Path(candidate).exists():
                return candidate
        raise FileNotFoundError(
            "Cannot find Coc Coc browser.exe. Set browser.executable_path in config.yaml."
        )

    def start(self) -> Page:
        started = time.monotonic()
        executable = self._resolve_executable()
        self.logger.info("Launching Coc Coc: %s", executable)
        self.playwright = sync_playwright().start()
        self.browser = self.playwright.chromium.launch(
            executable_path=executable,
            headless=False,
            slow_mo=self.cfg.slow_mo_ms,
            timeout=int(self.cfg.launch_timeout_sec * 1000),
            args=[
                "--incognito",
                "--disable-features=Translate,TranslateUI",
                "--disable-popup-blocking",
                f"--window-size={self.cfg.viewport_width + 80},{self.cfg.viewport_height + 100}",
            ],
        )
        self.logger.info("Browser launched in %.2fs", time.monotonic() - started)
        context = self.browser.new_context(
            viewport={"width": self.cfg.viewport_width, "height": self.cfg.viewport_height},
            device_scale_factor=1,
            is_mobile=False,
            has_touch=False,
            locale="en-US",
        )
        self.page = context.new_page()
        self.logger.info("Navigating to %s", self.cfg.url)
        nav_started = time.monotonic()
        self.page.goto(self.cfg.url, wait_until="commit", timeout=int(self.cfg.launch_timeout_sec * 1000))
        self.logger.info("Navigation committed in %.2fs", time.monotonic() - nav_started)
        return self.page

    def close(self) -> None:
        if self.browser:
            self.logger.info("Closing browser.")
            self.browser.close()
        if self.playwright:
            self.playwright.stop()
        self.browser = None
        self.playwright = None
        self.page = None

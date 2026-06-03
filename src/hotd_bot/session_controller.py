from __future__ import annotations

import time

from .browser_controller import BrowserController
from .config import AppConfig
from .key_reader import KeyReader
from .logger import BotLogger
from .page_navigator import PageNavigator
from .roll_executor import RollExecutor
from .roll_planner import RollPlanner
from .target_detector import TargetDetector


class SessionController:
    def __init__(self, cfg: AppConfig, logger: BotLogger) -> None:
        self.cfg = cfg
        self.logger = logger

    def run(self) -> None:
        session_id = 0
        while self.cfg.session.max_sessions == 0 or session_id < self.cfg.session.max_sessions:
            session_id += 1
            found = self._run_one_session(session_id)
            if found:
                if self.cfg.session.dry_run:
                    self.logger.info("Dry-run/capture session completed.")
                else:
                    self.logger.info("Target found. Keeping browser open.")
                if self.cfg.session.keep_browser_on_target:
                    while True:
                        time.sleep(60)
                return
            self.logger.info("Target not found in session %s. Restarting.", session_id)

    def _run_one_session(self, session_id: int) -> bool:
        started = time.monotonic()
        browser = BrowserController(self.cfg.browser, self.logger)
        page = None
        keep_browser = False
        try:
            page = browser.start()
            navigator = PageNavigator(self.cfg, self.logger)
            key_reader = KeyReader(self.cfg.key_reader, self.cfg.paths.digit_templates_dir, self.logger)
            detector = TargetDetector(self.cfg.detector, self.cfg.paths.target_templates_dir, self.logger)
            executor = RollExecutor(self.cfg, navigator, detector, self.logger)

            self.logger.info("Session %s started.", session_id)
            navigator.run_initial_flow(page)
            if self.cfg.session.dry_run:
                self.logger.info("Dry run stops before key reading/rolling.")
                keep_browser = self.cfg.session.keep_browser_on_target
                if keep_browser:
                    self._held_browser = browser
                return True

            if time.monotonic() - started > self.cfg.timeouts.session_sec:
                raise TimeoutError("Session timeout before rolling.")

            key_count = key_reader.read(page)
            plan = RollPlanner.plan(key_count)
            self.logger.info(
                "Session %s key_count=%s single_rolls=%s ten_rolls=%s",
                session_id,
                key_count,
                plan.single_rolls,
                plan.ten_rolls,
            )
            evidence = executor.execute(page, plan, session_id)
            if evidence:
                print("\a", end="")
                self.logger.info("Target found %s time(s). Evidence=%s", len(evidence), evidence)
                keep_browser = self.cfg.session.keep_browser_on_target
                if keep_browser:
                    self._held_browser = browser
                return True
            return False
        except Exception:
            self.logger.exception("Session %s failed.", session_id)
            return False
        finally:
            if not keep_browser:
                browser.close()

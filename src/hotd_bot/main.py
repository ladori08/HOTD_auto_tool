from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .config import load_config
from .logger import BotLogger
from .session_controller import SessionController


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="HOTD G123 automation bot")
    parser.add_argument("--config", default="config.yaml", help="Path to config YAML.")
    parser.add_argument("--max-sessions", type=int, default=None, help="Override max session count. 0 means unlimited.")
    parser.add_argument("--once", action="store_true", help="Run one session then stop.")
    parser.add_argument("--dry-run", action="store_true", help="Open browser and navigate, but do not roll.")
    parser.add_argument(
        "--capture-flow",
        action="store_true",
        help="Save screenshots before/after each flow step, pause before actions, and stop before rolling.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    config_path = Path(args.config)
    cfg = load_config(config_path)
    if args.max_sessions is not None:
        cfg.session.max_sessions = args.max_sessions
    if args.once:
        cfg.session.max_sessions = 1
    cfg.session.dry_run = args.dry_run or args.capture_flow
    cfg.session.capture_flow = args.capture_flow

    logger = BotLogger(cfg.paths.logs_dir)
    controller = SessionController(cfg, logger)
    try:
        controller.run()
    except KeyboardInterrupt:
        logger.info("Stopped by user.")
        return 130
    except Exception as exc:
        logger.exception("Fatal error: %s", exc)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

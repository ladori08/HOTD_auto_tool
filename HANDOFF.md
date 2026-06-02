# HOTD Automation Bot Handoff

This document records the current analysis, implementation decisions, known issues, and next steps so work can continue without losing context.

## User Goal

Build a local automation tool that:

- Opens Coc Coc in an incognito/private session.
- Navigates to `https://h5.g123.jp/game/hotd?lang=en`.
- Follows the referenced UI flow to reach Shop/Roll.
- Reads current key count.
- Rolls all keys in the current session.
- Scans roll results for a target item in locked/unlocked states.
- If target is found, saves evidence and keeps browser open.
- If target is not found, closes browser and starts a new session.

## Current Project Layout

- `run_bot.py`: Entry point.
- `execute.bat`: Double-click runner for Windows.
- `execute.ps1`: Interactive runner that asks for one-session, loop, or dry-run.
- `config.yaml`: Main runtime configuration for browser, timeouts, click targets, flow, OCR, and detector.
- `src/hotd_bot/browser_controller.py`: Opens/closes Coc Coc through Playwright.
- `src/hotd_bot/page_navigator.py`: Executes visual flow using template matching or fallback coordinates.
- `src/hotd_bot/key_reader.py`: Reads key count through DOM first, then screenshot OCR.
- `src/hotd_bot/roll_planner.py`: Converts key count into x1 and x10 roll counts.
- `src/hotd_bot/roll_executor.py`: Executes roll x1 first, then x10, and scans after each roll.
- `src/hotd_bot/target_detector.py`: OpenCV template matching for target item in roll result slots.
- `src/hotd_bot/image_utils.py`: Screenshot, crop, template matching helpers.
- `src/hotd_bot/logger.py`: File and console logger.
- `tools/create_digit_templates.py`: Creates digit OCR templates from known screenshot/value.
- `tools/crop_template.py`: Crops UI/target templates from screenshots.
- `assets/references/`: Original reference screenshots copied from chat attachments.
- `assets/ui_templates/`: UI button/navigation templates.
- `assets/target_templates/`: Seed target item templates.
- `assets/digit_templates/`: Seed digit OCR templates.

## Implemented Architecture

### BrowserController

- Uses `playwright.sync_api`.
- Launches Coc Coc executable at one of these default paths:
  - `C:\Program Files\CocCoc\Browser\Application\browser.exe`
  - `C:\Program Files (x86)\CocCoc\Browser\Application\browser.exe`
  - `C:\Users\Admin\AppData\Local\CocCoc\Browser\Application\browser.exe`
- On this machine, Coc Coc was found at `C:\Program Files\CocCoc\Browser\Application\browser.exe`.
- Uses a fixed viewport of `455x810`.
- Uses a fresh browser context per session.

### PageNavigator

- Clicks are configured in `config.yaml`.
- Each click target supports:
  - `template`: OpenCV template under `assets/ui_templates`.
  - `region`: Search region in page viewport coordinates.
  - `threshold`: Minimum match score.
  - `point`: Fallback coordinate in page viewport coordinates.
  - `retries`, `timeout_sec`, `delay_after_sec`.
  - `wait_stable_before_click`.
- Flow syntax:
  - `wait_stable`: Wait until screenshots stop changing.
  - `optional:name`: Try a target and skip if not visible.
  - `repeat:name:count:delay`: Repeat target click.
  - `name`: Required target, fail session if not found.

### Visual Stable Wait

Reason for addition:

- The game is canvas-heavy.
- `domcontentloaded` and `networkidle` do not guarantee the game screen is ready.
- Log showed clicks occurring while page/screen state was still changing.

Current logic:

- Wait for `domcontentloaded`.
- Try waiting for `networkidle`.
- Try waiting for first `canvas`.
- Repeatedly screenshot the page.
- Convert screenshot to grayscale and downscale to 25%.
- Compare mean pixel difference with previous screenshot.
- Treat screen as stable when diff stays under threshold for configured duration.

Config:

```yaml
timeouts:
  canvas_wait_sec: 45
  visual_stable_sec: 1.2
  visual_stable_timeout_sec: 30
  visual_check_interval_sec: 0.4
  visual_diff_threshold: 1.5
```

If the game has continuous animation and stable wait times out often, increase `visual_diff_threshold` to `2.5` or `3.5`, or use more specific visual templates instead of fallback points.

### KeyReader

Read order:

1. Try DOM selectors:
   - `[data-key-count]`
   - `.key-count`
   - `.item-key-count`
2. If DOM fails, screenshot crop OCR.

OCR:

- Crop `key_reader.region`.
- Grayscale.
- Threshold.
- Resize.
- Detect digit contours.
- Match each digit against templates in `assets/digit_templates`.

Current seed templates only include digits:

- `0`
- `1`
- `2`
- `6`

This is not enough for all sessions. If key count contains missing digits, OCR will fail or misread. Use `tools/create_digit_templates.py` with a known screenshot/value to add templates.

Current key region:

```yaml
key_reader:
  region: { x: 415, y: 10, w: 40, h: 22 }
```

This region is page viewport coordinates and targets the top-right Shop resource bar. It may need adjustment after capture-mode debugging.

### RollPlanner

Logic:

```python
single_rolls = key_count % 10
ten_rolls = key_count // 10
```

Roll x1 is always done before roll x10.

### RollExecutor

- Uses `roll_x1_shop` or `roll_x10_shop` for the first roll from Shop.
- Uses `roll_x1` or `roll_x10` for subsequent rolls from the roll-result screen.
- Waits `result_wait_sec` after each roll.
- Takes screenshot and runs target detector.
- Does not stop immediately when target is found; it saves evidence and continues until all planned rolls are done.

### TargetDetector

- Scans only the configured result area, not the full screen.
- Uses slot grid for x10 results.
- Runs template matching at multiple scales.
- Supports masking white overlay regions to reduce lock-overlay interference.

Current target templates are seed templates and may need replacement with cleaner screenshots from real roll results:

- `locked_dark_01.png`
- `locked_dark_02.png`
- `locked_dark_03.png`
- `unlocked_01.png`
- `bonus_item_seed_01.png`

## Current Configured Flow

```yaml
flow:
  - "wait_stable"
  - "optional:close_popup"
  - "wait_stable"
  - "optional:progress_bonus_button"
  - "wait_stable"
  - "optional:initial_reward_item"
  - "wait_stable"
  - "optional:exit_pause"
  - "wait_stable"
  - "optional:exit_defeat"
  - "wait_stable"
  - "repeat:main_screen_click:3:2.0"
  - "wait_stable"
  - "optional:popup_claim_area"
  - "wait_stable"
  - "optional:close_popup"
  - "wait_stable"
  - "optional:back_arrow"
  - "wait_stable"
  - "shop_tab"
```

Important caveat:

- This flow is based on mixed reference screenshots and may not exactly match the real sequence every session.
- Some steps are optional to prevent hard failure when a popup does not appear.
- For stable production behavior, capture real screenshots at each step and update templates/regions.

## Log Analysis From `hotd_bot_20260602_180135.log`

Session 1:

- Coc Coc launched successfully.
- `networkidle` timed out, then visual flow continued.
- `close_popup`, `progress_bonus_button`, and `exit_pause` were not found.
- `initial_reward_item` clicked by fallback point.
- `exit_defeat` was detected successfully with score `0.996`.
- `main_screen_click` clicked by fallback point three times.
- `shop_tab` clicked by fallback point.
- OCR read `key_count=0`.
- Since key count was 0, no rolls were executed.
- Browser closed and session restarted.

Session 2:

- Browser/page closed while taking screenshot.
- Error:
  - `TargetClosedError: Page.screenshot: Target page, context or browser has been closed`

Session 3:

- Navigation aborted.
- Error:
  - `Page.goto: net::ERR_ABORTED`

Main interpretation:

- The tool likely clicked ahead of the game state or reached the wrong screen before reading key.
- OCR region may also be wrong for the actual screen reached.
- Restart loop was too aggressive after failure.

## Changes Made After Log Analysis

- Added visual stable wait.
- Added `wait_stable` flow step.
- Added wait before template/fallback click.
- Increased delays for sensitive click steps:
  - `initial_reward_item`
  - `main_screen_click`
  - `popup_claim_area`
  - `shop_tab`

## Current Commands

Install dependencies:

```powershell
cd F:\untitled
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Run interactive executor:

```powershell
.\execute.bat
```

Run dry-run:

```powershell
.\.venv\Scripts\python.exe .\run_bot.py --once --dry-run
```

Run one real session:

```powershell
.\.venv\Scripts\python.exe .\run_bot.py --once
```

Run loop:

```powershell
.\.venv\Scripts\python.exe .\run_bot.py
```

## Recommended Next Step

Add capture/debug mode.

Desired behavior:

- Run the same flow step by step.
- Before each click:
  - Save screenshot.
  - Log current step name.
  - Pause and ask user to press Enter.
- After each click:
  - Save screenshot.
  - Wait stable.
- This will produce exact screenshots for:
  - Correct templates.
  - Correct fallback points.
  - Correct key OCR region.
  - Correct target result region.

This is the best next improvement because current reference images are not a guaranteed complete chronological flow.

## Screenshot Capture Needed From User

Useful screenshots:

- Initial screen after URL/game finished loading.
- Popup 1 before Exit.
- Popup 2 before Exit.
- Main screen before three clicks.
- Screen after three clicks, before bonus/claim.
- Shop screen with key count clearly visible.
- Roll screen before x1/x10 click.
- Roll x1 result.
- Roll x10 result.
- Target item locked/dark state.
- Target item unlocked/bright state.

Screenshots should ideally be Playwright page screenshots at `455x810`, not full desktop screenshots. If full desktop screenshots are used, keep Coc Coc window size identical to tool runtime.

## Known Risks / Open Issues

- OCR digit templates are incomplete.
- Some UI templates are seed crops and may not match actual runtime state.
- Flow can still drift if random popups appear.
- The game may continuously animate, causing visual stable wait to timeout.
- Browser restart needs a small delay/backoff after failed sessions.
- `key_count=0` should probably save a debug screenshot and stop instead of immediately restarting.
- There is no capture mode yet.

## Git / Repository Status

- Workspace was not originally a git repository.
- `.gitignore` was added to exclude `.venv`, logs, screenshots, pycache, and IDE files.
- GitHub CLI is not installed on this machine, so automatic GitHub repo creation cannot be done with `gh`.
- To push, either:
  - Provide a remote URL for a new repository, then run `git remote add origin <url>` and `git push -u origin main`.
  - Install/authenticate GitHub CLI, then create a repo with `gh repo create`.

## Suggested Repository Name

Use a private repo because this is game automation code:

```text
hotd-g123-automation
```


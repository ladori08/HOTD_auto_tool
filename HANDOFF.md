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

## Update 2026-06-03: Code From Other Machine

Current branch after sync:

```text
test
```

Current HEAD:

```text
2d18844 Merge feature/capture-flow-state-waits into test
```

Feature commit merged into `test`:

```text
a7892ed Add capture flow and state-aware navigation
```

Files changed by the new feature:

- `config.yaml`
- `execute.ps1`
- `src/hotd_bot/config.py`
- `src/hotd_bot/main.py`
- `src/hotd_bot/page_navigator.py`
- `src/hotd_bot/session_controller.py`

New runtime option:

```powershell
.\.venv\Scripts\python.exe .\run_bot.py --once --capture-flow
```

`execute.ps1` now has option `4`:

```text
Capture flow tung buoc, chup screenshot va khong roll
```

Capture-flow behavior:

- Saves screenshot before every flow step.
- Pauses and asks for Enter before each step.
- Executes the step.
- Saves screenshot after the step.
- Waits for visual stable and saves a stable screenshot.
- Sets `dry_run=True`, so it stops before key reading/rolling.

New `PageNavigator` flow commands:

- `wait_for:<target>:<timeout>` waits until a template target is visible, and fails if not visible.
- `optional_wait_for:<target>:<timeout>` waits but does not fail.
- `tap_until:<tap_target>:<visible_target>:<timeout>:<delay>` repeatedly clicks one target until another template appears.

Current `config.yaml` flow after the new feature:

```yaml
flow:
  - "wait_stable"
  - "optional:close_popup"
  - "wait_stable"
  - "dismiss_anywhere"
  - "tap_until:menu_button:exit_pause:60:1.0"
  - "wait_stable"
  - "exit_pause"
  - "wait_stable"
  - "exit_defeat"
  - "wait_stable"
  - "repeat:dismiss_anywhere:4:1.0"
  - "wait_stable"
  - "optional:close_popup"
  - "wait_stable"
  - "dismiss_anywhere"
  - "wait_stable"
  - "map_tab"
  - "wait_stable"
  - "survival_list"
  - "wait_stable"
  - "progress_bonus_button"
  - "wait_stable"
  - "claim_bonus_first"
  - "wait_stable"
  - "dismiss_anywhere"
  - "wait_stable"
  - "back_arrow"
  - "wait_stable"
  - "shop_tab"
  - "wait_for:roll_x1_shop:20"
```

Important note:

- `map_tab` is currently configured at point `[45, 765]` and bottom-left region. In the original screenshots, Map is bottom-right. Confirm whether this is intentional or a config mistake.

## Update 2026-06-03: User Video Analysis

User provided a Bandicam recording:

```text
C:\Users\Admin\Videos\Bandicam\bandicam 2026-06-03 10-37-38-774.mp4
```

Video metadata:

- Resolution: `496x908`
- FPS: `30`
- Duration: about `119.5s`
- Recording includes full Coc Coc window and right sidebar, not just Playwright page viewport.

Extracted analysis frames were saved under:

```text
screenshots/video_analysis/
```

These are runtime/debug outputs and are ignored by git.

Observed high-level flow from video:

1. Page loads from black screen into HOTD loading splash.
2. Game enters `Stg.1-Abandoned School 1`.
3. User waits on stage screen.
4. A yellow dialogue banner appears.
5. User opens pause/menu.
6. Pause popup appears.
7. User clicks blue `Exit`.
8. Defeat reward popup appears.
9. User clicks blue `Exit` again.
10. Stage main screen appears with bottom nav.
11. User dismisses level-up/story/advertising popups by clicking anywhere and/or close X.
12. User opens a Server popup, switches from `In Progress` to `All Servers`, then closes/backs out.
13. User eventually reaches `Ranking`.
14. User clicks `Progress Bonus`.
15. Progress Bonus popup appears.
16. User clicks a claimable reward in the right reward column.
17. Yellow reward overlay appears, then is dismissed.
18. User returns to Ranking.
19. User opens Shop.
20. Shop screen shows key count `62`.
21. User scrolls/positions Shop so `Rare Supply Box` buttons are visible.
22. User clicks `Rare Supply Box` `x10`, not `x1`.
23. Roll result screen appears.
24. User keeps clicking `x10`.
25. Key count decreases `62 -> 52 -> 42 -> 32 -> 22 -> 12 -> 2`.
26. At key count `2`, the `x10` button changes to a red gem cost button (`2500`), and the x1 button remains available.
27. User screenshot shows a target-like item appeared during roll results.
28. A Coc Coc translate popup appears near the end. It can block clicks and should be dismissed or disabled robustly.

Observed difference from original spec:

- Original spec said to use leftover `x1` rolls first, then `x10`.
- Video behavior uses `x10` first repeatedly until fewer than 10 keys remain.
- Video does not clearly show whether the final 2 keys should be rolled via `x1`; recording appears to stop while 2 keys remain and target is visible.

This requires user confirmation before changing `RollPlanner`/`RollExecutor`.

Candidate target from user-provided screenshot:

- User said one desired item appeared in the test recording.
- The screenshot contains at least two plausible rare/target items:
  - Orange character portrait item in row 2, column 2.
  - Purple/yellow `Leg Gear` item in row 2, column 5, with top banner text saying got `Leg Gear`.
- A candidate crop was created but placed outside active detector templates to avoid runtime changes before confirmation:

```text
assets/target_candidates/target_leg_gear_roll_result_01.png
```

Important detector issue found during analysis:

- Current `TargetDetector` can match `bonus_item_seed_01.png` strongly on the provided roll screenshot, but it may match the wrong slot/item depending on region/grid.
- This means target templates and result slot grid need cleanup after the desired target item is confirmed.
- Do not blindly keep all seed templates in `assets/target_templates`; move unrelated templates out or split by target class.

Open questions for user:

1. In the provided screenshot, which exact item is the desired target?
2. Are both the orange character item and the purple/yellow `Leg Gear` item targets, or only one of them?
3. Should the bot now follow the video roll order, i.e. run `x10` first until fewer than 10 keys remain, then optionally `x1`?
4. If target is found before all keys are spent, should the bot still finish all remaining keys or stop immediately and keep browser open?
5. Should Coc Coc translate popup always be dismissed by clicking `No`, or should browser launch disable translation more aggressively?

Recommended next implementation after answers:

- Add `roll_order` config, e.g. `single_first` vs `ten_first`.
- Add a `translate_no` target and optional wait/click into roll flow or global popup handling.
- Replace seed target templates with confirmed real templates from video/user screenshots.
- Update detector grid/result region using actual roll result coordinates from the `496x908` recording translated to Playwright viewport coordinates.
- Add debug screenshot when `key_count=0` and stop instead of restarting immediately.

## Update 2026-06-03: Startup Wait Fix

User observed that at the very beginning the browser/page sits still for a long time and the log only shows activity much later.

Latest log confirmed the delay:

```text
11:07:20 Session 1 started.
11:08:13 Canvas wait timed out.
```

Root cause:

- `PageNavigator.wait_page_ready()` waited for `page.locator("canvas").first.wait_for(...)`.
- `canvas_wait_sec` was `45`.
- The game screen can load/render without a Playwright-visible `canvas`, so this became a fixed dead wait.

Changes made:

- `browser_controller.py` now logs:
  - browser launch duration
  - navigation start
  - navigation commit duration
- `page.goto()` now waits for `commit` instead of `domcontentloaded`.
- `page_navigator.py` now logs before/after DOMContentLoaded and network-idle waits.
- `canvas_wait_sec` in `config.yaml` was reduced from `45` to `3`.
- Added screenshot-based startup monitor:
  - logs grayscale `mean`, `std`, `diff`, and URL every few seconds
  - proceeds when the screen is non-blank
  - avoids silent waits during black/loading screens

New config fields:

```yaml
timeouts:
  canvas_wait_sec: 3
  startup_visual_timeout_sec: 60
  startup_log_interval_sec: 5
  startup_non_blank_mean: 8
  startup_non_blank_std: 8
```

Expected new startup logs:

```text
Browser launched in ...
Navigating to ...
Navigation committed in ...
Waiting for DOMContentLoaded.
DOMContentLoaded reached.
Waiting briefly for network idle.
Canvas wait timed out after 3.0s; switching to screenshot startup checks.
Startup visual check mean=... std=... diff=... url=...
Startup screen is non-blank ...
```

If startup still advances too early while screen is black, increase:

```yaml
startup_non_blank_mean
startup_non_blank_std
```

If startup waits too long even when loading splash is visible, decrease those values.

## Update 2026-06-03: Pause/Menu Button Coordinate Fix

User reported that the bot likely missed the `||` pause/menu button, so the pause menu did not appear.

Root cause:

- `menu_button` in `config.yaml` was configured as:

```yaml
point: [425, 42]
```

- In the video, the `||` pause/menu button is at the top-left of the game viewport, not top-right.
- `[425, 42]` is near the top-right speed/overlay area and will not open the pause menu.

Fix:

- Added UI template:

```text
assets/ui_templates/menu_pause_button.png
```

- Updated `menu_button`:

```yaml
menu_button:
  template: "menu_pause_button.png"
  region: { x: 0, y: 0, w: 70, h: 80 }
  threshold: 0.70
  point: [28, 32]
```

Validation:

- Tested against video frame `frame_0160_016p0s.png` cropped to page viewport.
- Template matched at center `(28, 32)` with score `1.0`.

## Update 2026-06-03: User-Defined State Scan Flow

User provided the final intended behavior as a state-driven sequence rather than a fixed blind click list.

New requested flow:

1. Scan screen; if it looks like stage/story screen with the `||` pause/menu icon, click the `||` icon about 2 times per second until the pause popup appears.
2. On pause popup, click blue `Exit`.
3. On defeat/reward popup, click blue `Exit` again.
4. On post-defeat/main screen, click/dismiss popups one by one while rescanning after each click until transient popup disappears.
5. On main stage screen, click user avatar top-left.
6. On Game Settings, click `Select Server`.
7. On Server selection:
   - click `All Servers`
   - click range `60-51`
   - click server `S58`
8. Page reloads.
9. Wait for page reload, then repeat steps 1-4.
10. On main stage screen, click `Map` bottom-right. It may require one or two clicks due to tutorial/level-up overlays.
11. On Map, click `Survival List`.
12. On Ranking, click `Progress Bonus`.
13. On Progress Bonus, click the top reward box.
14. On reward overlay, click anywhere to dismiss.
15. Back on Progress Bonus, click top-right `X`.
16. Back on Ranking, click bottom-left back arrow.
17. Back on Map, click `Shop` bottom-left.
18. On Shop, read key count and start opening keys.
19. During key opening, if an outfit matches target outfit templates, stop immediately, notify user, and keep the browser/tab open.

Code/config changes made:

- Added state reference images under:

```text
assets/state_references/
```

- Added UI/state templates under:

```text
assets/ui_templates/
```

New key UI templates include:

- `state_main_stage_start_button.png`
- `user_avatar_top_left.png`
- `select_server_button.png`
- `all_servers_tab.png`
- `server_range_60_51.png`
- `server_s58_row.png`
- `story_popup_paper.png`
- `level_up_banner.png`
- `ad_popup_saeko.png`
- `survival_list_map.png`
- `state_ranking_header.png`
- `progress_bonus_claim_top.png`
- `reward_overlay_banner.png`
- `state_defeat_title.png`
- `menu_pause_button.png`

- Added active target outfit directory:

```text
assets/target_outfits/
```

- `config.yaml` now uses:

```yaml
paths:
  target_templates_dir: "assets/target_outfits"
```

Active target templates currently include target outfit 1/2 locked/unlocked crops.

- `assets/target_candidates/` holds non-active candidate crops that should not be scanned at runtime.
- `outfit_drawn_candidate.png` was moved to `assets/target_candidates/` because it caused a false-positive and may only be a draw-screen illustration, not the real target.

New PageNavigator command:

```text
click_until_gone:<visible_target>:<click_target>:<timeout>:<delay>
```

Behavior:

- Scan for `visible_target`.
- If visible, click `click_target`.
- Wait delay.
- Scan again.
- Stop when target disappears or timeout is reached.

Roll behavior changed:

- `session.roll_order` added.
- Current config:

```yaml
session:
  roll_order: "ten_first"
```

- `RollExecutor` now supports:
  - `ten_first`
  - `single_first`
- Current behavior matches the user video: roll x10 first, then x1 remainder.
- `RollExecutor` now stops immediately when target is detected, saves evidence, and returns to `SessionController`, which keeps the browser open.

Target priority:

- `TargetDetector` now prioritizes templates whose filename starts with `target_outfit1`.
- If target_outfit1 matches, it returns immediately.
- Only if target_outfit1 is not found does it scan secondary target templates.

Current caveat:

- The target outfit detector was tested against `outfit_drawn.png`; after moving the candidate crop out of active templates, it no longer false-positives on that screenshot.
- Need real roll-result screenshots containing target_outfit1/2 to validate detection score and slot grid.

## Update 2026-06-03: Character Skill Popup Blocker

Latest log:

```text
Target gone: story_popup
Click until gone level_up_popup via dismiss_anywhere attempt=1
Target gone: level_up_popup
Target gone: ad_popup
Timed out waiting for target: main_stage
```

Screenshot showed the actual blocker:

- Character/skill popup for `Saeko Busujima` remained on screen after level-up.
- Flow did not know this state, so it waited for `main_stage` and timed out.

Fix:

- Added reference:

```text
assets/state_references/character_skill_saeko.png
```

- Added template:

```text
assets/ui_templates/character_skill_saeko_banner.png
```

- Added config target:

```yaml
character_skill_popup:
  template: "character_skill_saeko_banner.png"
  region: { x: 0, y: 480, w: 455, h: 280 }
  threshold: 0.72
```

- Added this step after `level_up_popup` dismissal in both pre-server-change and post-server-change flow sections:

```text
click_until_gone:character_skill_popup:dismiss_anywhere:25:0.8
```

Validation:

- Template tested against video frame `frame_0340_034p0s.png`.
- Match score: `1.0`.
- Match center: `(232, 621)` in page viewport coordinates.

## Update 2026-06-03: Ad Close X and Avatar Tutorial Click

User reported two issues:

1. `10000 Coin` ad popup did not close; likely X coordinate was wrong.
2. Avatar click may be consumed by the level-up/tutorial hand overlay, so one avatar click may only dismiss the tutorial rather than open Game Settings.

Latest log confirmed ad close issue:

```text
Click until gone ad_popup via close_popup attempt=1
Failed to click target: close_popup
...
Target still visible after click_until_gone timeout: ad_popup
```

Fix for ad:

- Added reference:

```text
assets/state_references/ad_popup_10000_coin_current.png
```

- Added template:

```text
assets/ui_templates/ad_close_x_top_right.png
```

- Added config target:

```yaml
ad_close_x:
  template: "ad_close_x_top_right.png"
  region: { x: 390, y: 20, w: 65, h: 80 }
  point: [430, 45]
```

- Changed flow from:

```text
click_until_gone:ad_popup:close_popup:10:0.8
```

to:

```text
click_until_gone:ad_popup:ad_close_x:10:0.8
```

Validation:

- `ad_close_x` matched the new screenshot at page coordinate `(427, 48)` with score `1.0`.

Fix for avatar:

- `user_avatar` now has `wait_stable_before_click: false` to avoid waiting forever on animated tutorial overlays.
- Flow changed from one avatar click:

```text
user_avatar
wait_stable
select_server_button
```

to:

```text
tap_until:user_avatar:select_server_button:20:1.0
wait_stable
select_server_button
```

This repeatedly clicks avatar until the `Select Server` button is visible, handling the case where the first click only dismisses tutorial/level-up guidance.

## Update 2026-06-03: Speed Tuning

User reported the one-session run works but feels too slow.

Main causes found from logs:

- `visual_stable_timeout_sec` was `30`, so animated screens could pause the bot for 30s.
- Many template/fallback clicks had `wait_stable_before_click` enabled, causing extra waits even when the intended button was already detected.
- `tap_until` waited up to `0.8s` for the visible target before each tap, so the pause/menu click loop was slower than requested.
- Roll result wait was `8s`, making key opening slow.

Speed changes:

```yaml
timeouts:
  result_wait_sec: 3
  visual_stable_sec: 0.6
  visual_stable_timeout_sec: 6
  visual_check_interval_sec: 0.25
  visual_diff_threshold: 4.0
```

Other config speed changes:

- `sleep:5` after S58 selection changed to `sleep:3`.
- Most navigation targets now use `wait_stable_before_click: false`.
- Navigation click delays were reduced to `0.4s-1.0s` depending on transition cost.
- `server_s58` remains slower at `2s` because selecting a server starts a reload.

Code change:

- `tap_until_visible()` no longer waits a fixed `0.8s` before every tap.
- It now waits `min(0.25, max(0.1, delay_sec * 0.5))`, so with `delay_sec=0.5` it scans quickly and taps closer to the requested 2 clicks/sec pace.

Rollback knobs if accuracy drops:

- If clicks happen too early, increase `visual_stable_sec` to `0.8` or `1.0`.
- If animated screens still timeout too often, increase `visual_diff_threshold` to `5.0`.
- If roll detection happens before results fully appear, increase `result_wait_sec` to `4` or `5`.

## Update 2026-06-04: Dependency Setup

User hit this runner error:

```text
Khong tim thay Python venv: G:\Quincy\Projects\AI\HOTD_auto_tool\.venv\Scripts\python.exe
```

Root cause:

- Project had no local `.venv`.
- `python` in PATH pointed to Microsoft Store alias:

```text
C:\Users\Lad\AppData\Local\Microsoft\WindowsApps\python.exe
```

Setup performed:

- Installed Python `3.12.10` with `winget`.
- Real interpreter path:

```text
C:\Users\Lad\AppData\Local\Programs\Python\Python312\python.exe
```

- Created project venv:

```powershell
& 'C:\Users\Lad\AppData\Local\Programs\Python\Python312\python.exe' -m venv .venv
```

- Installed dependencies:

```powershell
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Validation passed:

```powershell
.\.venv\Scripts\python.exe -m compileall -q src run_bot.py
.\.venv\Scripts\python.exe .\run_bot.py --help
.\.venv\Scripts\python.exe -c "import cv2, numpy, yaml, playwright; print('imports ok')"
```

Current recommended command:

```powershell
.\execute.bat
```

## Update 2026-06-04: Temporary Two-Phase Flow Using Server Selection

User requested temporarily using the server-selection segment as a split between two phases:

- Phase 1: initial load, exit stage, clear popups, open avatar/server selection, choose server `S58`.
- Phase 2: after server reload, repeat exit/clear-popups, then proceed through Map -> Survival List -> Ranking -> Progress Bonus -> Shop/Roll.

Current branch:

```text
test
```

Current flow in `config.yaml` already includes both phases. Important phase boundary:

```text
server_s58
sleep:3
wait_for:menu_button:120
```

After this, phase 2 starts by clicking `||` until the pause popup appears again, then exits the stage.

## Update 2026-06-04: Phase 2 Map Click Failure Analysis

User reported:

- In phase 2, after closing `ad_popup`, bot does not open Map.
- Possible causes:
  - Bot clicks wrong coordinate.
  - First Map click only dismisses tutorial, so Map does not open.
  - Page has not reached a state where Map click is accepted.

Latest log analyzed:

```text
Click until gone ad_popup via ad_close_x attempt=1
Click ad_close_x via template ad_close_x_top_right.png score=1.000 at (427, 53)
Target gone: ad_popup
Screen stable for flow wait_stable diff=3.702
Target visible main_stage via template state_main_stage_start_button.png score=0.994 at (237, 626)
Timed out waiting for target: survival_list
Tap until visible map_tab -> survival_list attempt=1
Click map_tab via fallback point (410, 765) attempt=1
Timed out waiting for target: survival_list
Tap until visible map_tab -> survival_list attempt=2
Click map_tab via fallback point (410, 765) attempt=1
RuntimeError: Target survival_list did not appear after tapping map_tab
```

Interpretation:

- `ad_popup` close works.
- Bot is back on main stage and can detect `main_stage`.
- `map_tab` template does not match in that state, so `click_target()` waits until `map_tab.timeout_sec` expires before fallback click.
- Fallback point `(410, 765)` is consistent with the bottom-right Map button template.
- Failure is likely caused by tutorial/overlay consuming the first click, slow transition after Map click, or `survival_list` template not being a reliable state marker.

## Update 2026-06-04: Phase 2 Map Robustness Fix

Files changed:

- `config.yaml`
- `src/hotd_bot/page_navigator.py`

Config changes:

- After each ad popup close, added extra tutorial-clearing taps:

```text
repeat:dismiss_anywhere:2:0.8
```

- `map_tab` now falls back quickly instead of waiting 8 seconds for a template that did not match:

```yaml
map_tab:
  timeout_sec: 0.7
  delay_after_sec: 1
```

- Phase 2 Map entry changed from shorter retry to longer state-driven retry:

```text
tap_until:map_tab:survival_list:45:2.0
```

- Shop entry no longer depends on seeing `map_tab` after going back from Ranking. It now clicks Shop until roll buttons are visible:

```text
tap_until:shop_tab:roll_x1_shop:35:2.0
```

- `shop_tab` also falls back quickly:

```yaml
shop_tab:
  timeout_sec: 0.7
  delay_after_sec: 1
```

Code changes in `PageNavigator.tap_until_visible()`:

- It now waits longer for the destination target before and after each click.
- Previous fast-scan tuning was too aggressive for Map transitions and tutorial-clearing cases.
- On failure, it now saves a debug screenshot under:

```text
screenshots/failures/
```

Failure screenshot filename pattern:

```text
YYYYMMDD_HHMMSS_failed_tap_until_<tap_target>_to_<visible_target>.png
```

Validation performed:

```powershell
.\.venv\Scripts\python.exe -m compileall -q src run_bot.py
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0, 'src'); from pathlib import Path; from hotd_bot.config import load_config; cfg=load_config(Path('config.yaml')); print('flow_steps=', len(cfg.flow)); print('map_timeout=', cfg.targets['map_tab'].timeout_sec); print('shop_timeout=', cfg.targets['shop_tab'].timeout_sec); print(cfg.flow[-5:])"
git diff --check
```

Validation result:

```text
flow_steps=50
map_timeout=0.7
shop_timeout=0.7
['close_popup', 'wait_for:ranking_header:20', 'back_arrow', 'wait_stable', 'tap_until:shop_tab:roll_x1_shop:35:2.0']
```

`git diff --check` passed with only Windows CRLF warnings.

## Current Immediate Debug Instruction

Run the bot again:

```powershell
.\execute.bat
```

If phase 2 still fails around Map or Shop, inspect/send the newest screenshot in:

```text
screenshots/failures/
```

That screenshot is now the highest-signal artifact because it shows the actual page state at the failed `tap_until`.

Most likely next fixes depend on that image:

- If screenshot shows main stage with tutorial overlay, add a specific tutorial blocker target and dismiss step.
- If screenshot shows Map screen but not matched, update `survival_list_map.png` template/region.
- If screenshot shows another popup, add it to the transient popup cleanup sequence.
- If screenshot shows Map opened but transition is slow, increase the `tap_until:map_tab:survival_list` delay/timeout.

## Current Working Tree Status

At the time of this update:

```text
## test...origin/test
 M config.yaml
 M src/hotd_bot/page_navigator.py
```

These are the uncommitted phase 2 robustness changes plus this `HANDOFF.md` update.

## Update 2026-06-04: Intermittent `Stg. Select` State After Ad Close

User observed a new intermittent issue:

- After closing the ad popup, some sessions return to normal main stage.
- Other sessions land on the `Stg. Select` screen.

Evidence:

- User screenshot and runtime failure screenshot showed the page on `Stg. Select`.
- The bot then tried:

```text
tap_until:user_avatar:select_server_button
```

- This failed because avatar clicks do not open server settings from `Stg. Select`.
- `main_stage` also false-positive matched the `START` button on the `Stg. Select` screen:

```text
Target visible main_stage via template state_main_stage_start_button.png score=0.994 at (237, 626)
```

Root cause:

- `Stg. Select` was an unmodeled state.
- Extra center taps after ad close can leave the game on that screen in some sessions.
- The old flow assumed that after transient popup cleanup, a visible `START` button means normal main stage, but `Stg. Select` also contains a matching `START` button.

Fix added:

- Added new template:

```text
assets/ui_templates/state_stage_select_title.png
```

- Added config targets:

```yaml
stage_select:
  template: "state_stage_select_title.png"
  region: { x: 145, y: 0, w: 180, h: 70 }
  threshold: 0.72

stage_select_close_x:
  point: [432, 26]
```

- Added cleanup in both phase 1 and phase 2 after ad/tutorial cleanup and before waiting for `main_stage`:

```text
click_until_gone:stage_select:stage_select_close_x:10:0.8
```

Validation:

- Tested `state_stage_select_title.png` against runtime failure screenshot:

```text
Match(center=(230, 32), score=1.0, box=(160, 12, 140, 40))
```

Current modified files now include:

```text
M HANDOFF.md
M config.yaml
M src/hotd_bot/page_navigator.py
?? assets/ui_templates/state_stage_select_title.png
```

## Update 2026-06-04: Progress Bonus First Gift Click

User clarified the intended phase 2 Progress Bonus sequence:

1. On Ranking, click `Progress Bonus`.
2. A `Progress Bonus` popup opens.
3. Click the first reward square in the right column, highlighted red in the user's screenshot.
4. Dismiss the reward overlay.
5. Close the Progress Bonus popup.
6. Return/back to Map.
7. Click Shop.
8. Read key count, roll keys, then check target outfit.

Latest log confirmed the old flow issue:

```text
Click progress_bonus_button via template progress_bonus_button.png score=1.000 at (221, 782)
Timed out waiting for target: progress_bonus_claim_top
RuntimeError: Cannot see required target: progress_bonus_claim_top
```

Root cause:

- The old flow required this step before clicking:

```text
wait_for:progress_bonus_claim_top:20
```

- The template `progress_bonus_claim_top.png` did not match the current popup art/state.
- Because `wait_for` failed first, the bot never reached the configured fallback point `[390, 195]`.
- User screenshot showed that fallback point is approximately correct for the red first-gift square when scaled to the Playwright viewport.

Fix:

- Added point-only target:

```yaml
progress_bonus_first_gift:
  point: [390, 195]
  delay_after_sec: 1
```

- Added point-only target for the Progress Bonus popup X:

```yaml
progress_bonus_close_x:
  point: [425, 105]
  delay_after_sec: 0.8
```

- Replaced old flow:

```text
progress_bonus_button
wait_for:progress_bonus_claim_top:20
progress_bonus_claim_top
click_until_gone:reward_overlay:dismiss_anywhere:15:0.8
close_popup
```

with:

```text
progress_bonus_button
sleep:1.2
progress_bonus_first_gift
click_until_gone:reward_overlay:dismiss_anywhere:15:0.8
progress_bonus_close_x
```

Validation:

```powershell
.\.venv\Scripts\python.exe -m compileall -q src run_bot.py
.\.venv\Scripts\python.exe -c "import sys; sys.path.insert(0,'src'); from pathlib import Path; from hotd_bot.config import load_config; cfg=load_config(Path('config.yaml')); print('ok', len(cfg.flow)); print(cfg.targets['progress_bonus_first_gift'].point, cfg.targets['progress_bonus_close_x'].point); print(cfg.flow[cfg.flow.index('progress_bonus_button')-2:cfg.flow.index('back_arrow')+1])"
```

Validation output:

```text
ok 52
(390, 195) (425, 105)
['survival_list', 'wait_for:progress_bonus_button:20', 'progress_bonus_button', 'sleep:1.2', 'progress_bonus_first_gift', 'click_until_gone:reward_overlay:dismiss_anywhere:15:0.8', 'progress_bonus_close_x', 'wait_for:ranking_header:20', 'back_arrow']
```

## Update 2026-06-04: Key Reading Before Rolling

User reported:

- After opening Shop, the bot appears to "check target" and leave immediately.
- Desired behavior:
  - Read current key count.
  - Roll `x1` for the remainder keys.
  - Roll `x10` for the remaining groups of ten.
  - During roll results, scan for target.
  - If target is found, stop immediately, notify user, and keep browser open.
  - If target is not found after all planned rolls, restart session.

Log analysis:

```text
Target visible roll_x1_shop via template rare_roll_x1_shop.png score=0.938 at (123, 474)
Key OCR attempt 1 failed: Low confidence digit=2 score=0.120
Key OCR attempt 2 failed: Low confidence digit=2 score=0.120
Key OCR attempt 3 failed: Low confidence digit=2 score=0.120
RuntimeError: Cannot read key count after retries: Low confidence digit=2 score=0.120
```

Interpretation:

- The bot was not scanning target immediately after opening Shop.
- It reached Shop and found the roll button.
- It failed at key OCR before any roll happened.
- Since the session failed, the browser closed/restarted, which looked like it checked and left.

Key crop evidence:

```text
screenshots/key_region_1780510036.png
```

The crop clearly showed:

```text
62
```

Root cause:

- Existing key OCR used bright thresholding.
- The Shop key crop has a bright/gray background, so bright thresholding captured too much background.
- The `62` digits became a bad contour and classification confidence was low.
- Existing digit templates were also sparse: only `0`, `1`, `2`, and `6`, created from older runtime style.

Fixes:

- Added `dark_outline` OCR mode in `KeyReader`.
- Added `adaptive_dark` OCR mode as another fallback.
- `KeyReader` now tries multiple preprocessing modes:
  - `bright`
  - `dark_outline`
  - `adaptive_dark`
- Added splitting for wide digit boxes. This handles cases where `62` is detected as one connected contour.
- Added runtime digit templates from the real Shop key crop:

```text
assets/digit_templates/6_runtime_shop_20260604.png
assets/digit_templates/2_runtime_shop_20260604.png
```

Validation on the real crop:

```text
dark_outline [(76, 44, 30, 44), (106, 44, 30, 44)]
(62, '62', [1.0, 0.9999999403953552])
```

Roll order changed:

```yaml
session:
  roll_order: "single_first"
```

This means for `62` keys:

```text
2 x roll_x1
6 x roll_x10
```

Current `RollExecutor` behavior already matches user intent:

- Detects target only after a roll result screenshot.
- Stops immediately if target is detected.
- Saves evidence screenshot.
- Returns found evidence to `SessionController`.
- `SessionController` beeps and keeps browser open if `keep_browser_on_target` is true.

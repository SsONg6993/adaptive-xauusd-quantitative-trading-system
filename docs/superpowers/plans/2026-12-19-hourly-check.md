# Hourly Check Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A double-click, read-only console window that, for the XAUUSD H1 candle now forming, shows expected size with an 80% band, an honest direction probability, nearby key levels and a self-scored track record.

**Architecture:** A small `axq.hourly_check` package of pure functions over a UTC H1 bar frame (size, direction, levels, walk-forward validation, journal, render), plus one MT5-facing runner that polls every 30 s, recomputes when a new candle opens, and redraws the console. Nothing touches Master/Shadow/Risk.

**Tech Stack:** Python 3.12, pandas, numpy, scikit-learn (LogisticRegression), MetaTrader5 (market data only), pytest, ruff, mypy strict.

**Spec:** `docs/superpowers/specs/2026-12-18-hourly-check-design.md`

## Global Constraints

- Read-only. The only MT5 calls allowed are `initialize`, `shutdown`, `last_error`, `symbol_select`, `symbol_info_tick` and `copy_rates_range`. No account, order, or position calls.
- All bar times are converted with `axq.mt5.history_time` (`BrokerClock.parse("new-york+7")`, `verify_terminal_clock`, `rates_to_utc_frame`). Times are displayed in Asia/Kuala_Lumpur.
- History starts at 2020-01-01T00:00Z. Walk-forward test months run from 2022-01 to the last complete month.
- Range gate:
  - the model's walk-forward MAE must be ≤ 0.95 × the MAE of the naive forecast (the mean range of the last 24 bars);
  - the 80% band coverage must be within [0.75, 0.85].
  - On failure, the size line reads `预计波幅    未通过检验，暂不显示`.
- No 买 or 卖 anywhere in the output.
- Journal and cache live in `runtime/hourly-check/`, which is git-ignored. The journal is append-only CSV; scoring appends `scored` rows and never edits earlier ones.
- ruff line length is 100, and mypy strict applies to `src/axq`.

## Review Focus

- **Weekend or daily break with no forming candle:** show `休市中，下一根开盘后自动更新`, with no stale numbers. Owner: Task 4 (`test_closed_market_status`).
- **MT5 not running, or the clock check fails:** show a one-line reason and retry on the next poll; never crash the window. Owner: Task 4 (`test_runner_reports_connection_failure`).
- **The candle after a gap**, such as Monday open or after the daily break: the size forecast must still use the hour factor of the forming candle's own hour. Owner: Task 1 (`test_forecast_uses_forming_candle_hour`).
- **Restarting the window mid-hour:** the same candle must not be journaled twice. Owner: Task 3 (`test_journal_forecast_is_idempotent_per_candle`).
- **The journal holds forecasts for candles that closed while the window was shut:** they are scored on the next start. Owner: Task 3 (`test_score_pending_scores_backlog`).

---

### Task 1: Size, direction and levels

**Files:**
- Create: `src/axq/hourly_check/__init__.py`, `src/axq/hourly_check/models.py`, `src/axq/hourly_check/levels.py`
- Test: `tests/test_hourly_check_models.py`

**Interfaces:**
- Produces, in `models.py`:
  - `RangeForecast(expected: float, low80: float, high80: float, vs_typical: float)`, a frozen dataclass.
  - `fit_range_model(bars: pd.DataFrame) -> RangeModel`.
  - `RangeModel.forecast(history: pd.DataFrame, candle_open: pd.Timestamp) -> RangeForecast`.
  - `naive_range(history) -> float`: the mean `high - low` of the last 24 bars.
  - `direction_features(bars) -> pd.DataFrame`, using the feasibility-study features minus hour and day-of-week.
  - `fit_direction_model(bars) -> DirectionModel`.
  - `DirectionModel.prob_up(history) -> float`.
- Produces, in `levels.py`:
  - `Level(price: float, label: str)`.
  - `key_levels(history, price, half_width) -> tuple[list[Level], list[Level]]`, which returns the levels above (ascending) and below (descending).
- `bars` is always a frame of `timestamp` (tz-aware UTC bar open), `open`, `high`, `low` and `close`, completed bars only.

- [ ] **Step 1: Write failing tests**
  - `test_range_forecast_scales_with_recent_volatility`: on synthetic bars whose ranges double for the last 24 bars, `expected` doubles to within 10%.
  - `test_forecast_uses_forming_candle_hour`: hour-13 bars have 3× range. The forecast for `candle_open` at 13:00 is greater than 2× the forecast at 03:00, even when the history ends at Friday 20:00 and the candle opens Monday 13:00.
  - `test_band_brackets_expected`: `low80 < expected < high80`.
  - `test_vs_typical_is_one_for_ordinary_hour`: on constant-range bars, `vs_typical` equals 1.0 to within 0.05.
  - `test_prob_up_is_probability`: the result is in [0, 1].
  - `test_key_levels_include_today_yesterday_and_round_numbers`:
    - Broker days roll over at 17:00 New York time.
    - The labels are `今日高`, `今日低`, `昨日高`, `昨日低` and `整数`, with round numbers every 10 USD.
    - Only levels within `half_width` of `price` are returned, and each side is sorted nearest-first.
- [ ] **Step 2: Run `pytest tests/test_hourly_check_models.py` and confirm the tests fail on import.**
- [ ] **Step 3: Implement.**
  - **Range model:**
    - `base` = `naive_range`.
    - `hour_factor[h]` = the median of `range_t / naive_range(bars before t)` for bars with hour `h`.
    - `expected` = `base × hour_factor[candle_open.hour]`, falling back to 1.0 for an unseen hour.
    - The band comes from the 10% and 90% quantiles of `actual / expected` over the training bars.
    - `vs_typical` = `expected` / the median range of that hour over the last 20 broker days.
  - **Direction model:** `StandardScaler + LogisticRegression(C=0.1, max_iter=500)`, with target `next close > next open` on contiguous bars only.
- [ ] **Step 4: Run the tests and confirm they pass.** Then run `ruff check` and `mypy src/axq`.
- [ ] **Step 5: Commit** with the message `hourly check: size, direction and key-level models`.

### Task 2: Walk-forward validation and gate

**Files:**
- Create: `src/axq/hourly_check/validation.py`
- Test: `tests/test_hourly_check_validation.py`

**Interfaces:**
- Consumes everything Task 1 produces.
- Produces:
  - `ValidationReport(range_mae: float, naive_mae: float, band_coverage: float, direction_buckets: dict[str, tuple[float, int]], months: int, last_month: str)`, a frozen dataclass with `to_json` and `from_json`.
  - `walk_forward(bars, first_month="2022-01") -> ValidationReport`. It refits monthly on bars strictly before each test month.
  - `range_gate_passes(report) -> bool`.
  - `bucket_for(prob_up: float) -> str`, which returns one of `"<2%"`, `"2-4%"` or `">=4%"`, measured on `|p - 0.5|`.

- [ ] **Step 1: Write failing tests**
  - `test_walk_forward_never_sees_test_month`: monkeypatch the fit functions to record the max timestamp of their training data. Every recorded max must be earlier than the first day of its test month.
  - `test_gate_thresholds`:
    - `mae 0.95×naive` with coverage 0.80 passes;
    - `0.96×naive` fails;
    - coverage 0.74 fails;
    - coverage 0.86 fails.
  - `test_bucket_for`: `0.51` → `"<2%"`, `0.53` → `"2-4%"`, `0.40` → `">=4%"`.
  - `test_report_round_trips_json`.
- [ ] **Step 2: Run the tests and confirm they fail.**
- [ ] **Step 3: Implement.** `direction_buckets` maps each bucket to `(hit rate, n)` over test bars.
- [ ] **Step 4: Run the tests, ruff and mypy, and confirm they pass.**
- [ ] **Step 5: Commit** with the message `hourly check: walk-forward validation and range gate`.

### Task 3: Journal and scoring

**Files:**
- Create: `src/axq/hourly_check/journal.py`
- Test: `tests/test_hourly_check_journal.py`

**Interfaces:**
- Produces:
  - `HourlyForecast(candle_open, made_at, open_price, expected, low80, high80, prob_up)`, a frozen dataclass.
  - `Journal(path: Path)` with these methods:
    - `.record(forecast) -> bool`, which returns False if this `candle_open` is already recorded;
    - `.score_pending(bars) -> int`;
    - `.track_record(now, days=7) -> TrackRecord`.
  - `TrackRecord(hours: int, in_band: float | None, direction_hit: float | None, last: ScoredRow | None)`.
  - `ScoredRow(candle_open, expected, actual_range, in_band: bool, called_up: bool, went_up: bool)`.
- The CSV has a `kind` column with the value `forecast` or `scored`. Rows are only ever appended.

- [ ] **Step 1: Write failing tests**
  - `test_journal_forecast_is_idempotent_per_candle`.
  - `test_score_pending_scores_backlog`: three forecasts, two of them completed in `bars`, give `score_pending` = 2; a second call gives 0.
  - `test_track_record_counts_last_seven_days_only`.
  - `test_existing_rows_are_never_rewritten`: the file bytes before the append are a prefix of the bytes after it.
- [ ] **Step 2: Run the tests and confirm they fail.**
- [ ] **Step 3: Implement.** A candle with `close == open` counts as not up.
- [ ] **Step 4: Run the tests, ruff and mypy, and confirm they pass.**
- [ ] **Step 5: Commit** with the message `hourly check: append-only forecast journal and scoring`.

### Task 4: Render, runner, launcher and docs

**Files:**
- Create: `src/axq/hourly_check/render.py`, `src/axq/hourly_check/runner.py`, `scripts/hourly_check.py`, `下一小时体检.cmd`
- Modify: `README.md`, `docs/decision_log.md`, `docs/project_status.md`
- Test: `tests/test_hourly_check_runner.py`

**Interfaces:**
- Consumes the outputs of Tasks 1–3.
- Produces:
  - `render_check(...) -> str`, following the spec's sample layout in Chinese, with MYT times;
  - `render_status(message: str, now: datetime) -> str`;
  - `HourlyCheckRunner(mt5: Any, journal: Journal, cache_dir: Path, symbol="XAUUSD", clock=NY7)` with `.step(now: datetime) -> str` (one poll, returning the screen text);
  - `main(argv)` in `scripts/hourly_check.py`, with the flags `--terminal`, `--symbol` and `--once`.
- **Runner behaviour on each step:**
  - Connect if needed and verify the clock. On failure, return `render_status("MT5 未连接：…")`.
  - Download H1 from 2020-01-01 up to `now`.
  - Split off the forming bar: it is the last bar, if `open + 1h > now`.
  - If there is no forming bar, return `休市中，下一根开盘后自动更新`.
  - Refit the models and validation when the cached `validation.json` is older than one day, or when no cache exists.
  - Score any pending forecasts, record this candle's forecast and render the screen.
- **Main loop:** clear the screen, print, and sleep 30 s. Ctrl+C or closing the window exits. `--once` prints one screen and exits.

- [ ] **Step 1: Write failing tests** using a fake MT5 module, like `_FakeMT5` in `tests/test_mt5_history_time.py`:
  - `test_renders_full_check_when_candle_forming`: the output contains `预计波幅`, `方向`, `关键价位` and `往绩`, and contains neither `买` nor `卖`.
  - `test_closed_market_status`.
  - `test_runner_reports_connection_failure`.
  - `test_failed_gate_hides_size`.
  - `test_runner_only_calls_market_data_api`: the fake records every attribute accessed, and that set must be a subset of the allowed calls.
- [ ] **Step 2: Run the tests and confirm they fail.**
- [ ] **Step 3: Implement the runner, render, script and `.cmd`.** The `.cmd` reuses the venv lookup from `Start AXQ Dashboard.cmd` and keeps the window open on error.
- [ ] **Step 4: Run the full suite, ruff and mypy, and confirm everything passes.**
- [ ] **Step 5: Do a real-terminal smoke test** with `python scripts/hourly_check.py --once`. The screen must show sane numbers and the journal must gain one row.
- [ ] **Step 6: Update the docs:**
  - a README section on how to use it;
  - a decision_log entry recording that direction is about 51%, so the tool leads with size, plus the gate thresholds;
  - a project_status line.
- [ ] **Step 7: Commit** with the message `hourly check: console runner, launcher and docs`.

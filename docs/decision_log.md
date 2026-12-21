# Architecture decision log

Dates record when the current repository baseline was ratified. Later reversals require a new entry;
do not silently rewrite earlier decisions.

## 2026-09-08 — Independent XAUUSD system

- **Decision:** Build a brand-new independent project; do not reuse unrelated previous EA code.
- **Reason:** Preserve clean assumptions, auditability, and ownership boundaries.
- **Consequence:** XAUUSD is the initial market and M5/M15/H1/H4 are the supported analysis frames.

## 2026-09-08 — Python intelligence, MQL5 safety and execution

- **Decision:** Python owns intelligence and orchestration; the future MQL5 EA owns broker-facing
  execution and hard safety checks.
- **Reason:** Use the strongest local ecosystem for analytics while retaining broker-native safety.
- **Consequence:** Deterministic risk controls and the EA may veto; agent advice never bypasses them.

## 2026-09-08 — Local-first operation

- **Decision:** Core inference is local-first with low recurring API cost. Paid LLM/news APIs remain
  optional. Serious training runs locally under user control.
- **Reason:** Reliability, privacy, cost control, and reproducibility.
- **Consequence:** Codex builds pipelines and runs tiny smoke tests unless heavier work is explicit.

## 2026-09-08 — Point-in-time market data

- **Decision:** Store internal timestamps as timezone-aware UTC. Higher-timeframe values become
  available only after their candles fully close. Features are causal at every timestamp.
- **Reason:** Prevent look-ahead leakage and broker-time ambiguity.
- **Consequence:** Swing confirmation is delayed; future-candle mutation must not change past features.

## 2026-09-08 — Versioned features and immutable datasets

- **Decision:** Bind feature manifests, label manifests, split manifests, source hashes, and Git
  identity into immutable Phase 3 dataset artifacts.
- **Reason:** Make every training input reproducible and auditable.
- **Consequence:** Incompatible identity, schema, order, chronology, or content fails loudly.

## 2026-09-08 — Conservative label ambiguity

- **Decision:** Same-bar TP/SL collision policy defaults to `AMBIGUOUS`.
- **Reason:** Candle OHLC cannot prove intrabar event ordering.
- **Consequence:** Alternative policies require explicit configuration or lower-timeframe evidence.

## 2026-09-08 — Chronological evaluation

- **Decision:** Support purge and embargo gaps; protect OOS from preprocessing, selection, fitting,
  and calibration.
- **Reason:** Overlapping forward labels and random splits otherwise leak future information.
- **Consequence:** TRAIN fits transforms/models, VALIDATION calibrates, and frozen artifacts alone
  inspect OOS.

## 2026-09-08 — Calibrated three-way Quant output

- **Decision:** Calibration uses VALIDATION only. `HOLD` is a valid outcome through the explicit
  neutral class or a configurable confidence threshold.
- **Reason:** Confidence quality matters, and forcing BUY/SELL creates false actionability.
- **Consequence:** Preserve BUY/SELL/HOLD coverage, confidence buckets, and Opportunity Utilization
  so later filters cannot silently eliminate trade frequency.

## 2026-09-08 — Explicit model lifecycle

- **Decision:** Models begin as `CANDIDATE`; Champion/Challenger promotion is explicit,
  multi-metric, evidence-based, and reversible.
- **Reason:** One metric or one OOS period cannot justify autonomous replacement.
- **Consequence:** No automatic promotion and no uncontrolled online mutation after each trade.

## 2026-09-08 — Controlled future learning and reporting

- **Decision:** Future learning uses scheduled, versioned retraining with drift review. Weekly
  reporting must retain predictions, outcomes, returns, MFE/MAE, confidence, regimes, versions, and
  success/failure attribution.
- **Reason:** Improvement must be measurable and auditable.
- **Consequence:** Online learning and full reporting remain future reviewed phases.

## 2026-09-09 — Separate Quant development layer

- **Decision:** Place experiment suites, walk-forward evaluation, ablation, drift, comparison, and
  tuning in `axq.quant.development` around the Phase 3–4 contracts rather than expanding the
  production trainer.
- **Reason:** Model-development orchestration has different recovery, reporting, and comparison
  responsibilities from one frozen production training run.
- **Consequence:** Phase 4 remains the ordinary manifest-bound training/inference path; Phase 5 jobs
  are content-addressed, atomic, resumable, auditable, and locally user-run.

## 2026-09-09 — Immutable final OOS is evaluation-only

- **Decision:** Final OOS cannot participate in tuning, feature selection, calibration, threshold
  selection, ablation choice, or model choice. Walk-forward development folds end before final OOS.
- **Reason:** Repeatedly consulting final OOS converts it into development data and invalidates the
  claimed generalization estimate.
- **Consequence:** Every development fold fits fresh preprocessing, selection, model, and calibration;
  fold models remain unregistered evidence. Optuna accepts only validation or walk-forward-validation
  objectives, and model promotion stays manual.

## 2026-09-09 — Tool-augmented agentic baseline; ML becomes optional

- **Decision:** V1 decisions must not require predictive ML. Tools produce facts, stateful specialist
  agents interpret them, and Phase 4/5 models remain optional `OptionalPredictiveModelTool` evidence
  and Challenger artifacts.
- **Reason:** Current experiments have not demonstrated stable enough temporal edge to make ML a
  mandatory runtime dependency, while the causal data and governance work remains valuable.
- **Consequence:** No current model is promoted automatically. The runtime remains useful when ML,
  an LLM, news, or the internet is unavailable.

## 2026-09-09 — One deterministic kernel for live and replay

- **Decision:** Live and historical replay share tools, agent contracts/state transitions, Master
  fusion, Discipline Guard, Risk logic, policy versions, and decision logging. Only clock,
  event/data sources, external-state adapters, and execution sinks may differ.
- **Reason:** A simplified parallel backtest strategy would drift from production behavior.
- **Consequence:** Events are replayed in causal availability order. Simulated execution models
  broker behavior and returns normal execution feedback; it contains no alternative strategy logic.

## 2026-09-09 — Shared runtime state includes broker/account truth

- **Decision:** Kernel state contains market snapshots and available MT5 balance, equity, free
  margin, floating and daily realized/unrealized P/L, drawdown, positions, pending orders, exposure,
  broker constraints, and execution feedback.
- **Reason:** Master, Discipline, and Risk decisions cannot be faithfully reproduced from candles.
- **Consequence:** State is versioned, UTC-timestamped, freshness-aware, and persisted with decision
  traces. Missing mandatory broker state fails closed for execution.

## 2026-09-09 — M5 thesis cadence with causal intrabar confirmation

- **Decision:** Completed M5 candles normally establish/update the primary thesis. Causally available
  ticks, completed M1 bars, or microstructure events may confirm or invalidate an existing scenario
  and make it entry-eligible before the next M5 close.
- **Reason:** Candle-close-only execution loses valid confirmation opportunities; unconstrained
  tick-level thesis creation increases noise, duplicates, and replay mismatch.
- **Consequence:** Intrabar events reference an existing `thesis_id`/`setup_id`, cannot see future
  M1/M5 values, and traverse the same Master, Discipline, Risk, and logging path.

## 2026-09-09 — Master, Discipline, Risk, and Reflection stay separate

- **Decision:** Master is structured evidence fusion, real-time Discipline is deterministic, Risk is
  an independent final veto, and Reflection may propose but never automatically apply changes.
- **Reason:** Interpretation, behavioral control, survival constraints, and offline learning require
  distinct authority and audit boundaries.
- **Consequence:** HOLD/ABSTAIN is valid, rejected opportunities are logged, and changes follow
  candidate → deterministic replay/walk-forward → explicit promotion.

## 2026-09-09 — Phase 6 closes at deterministic evidence

- **Decision:** The implemented shared semantic path is `RuntimeEvent -> reducer -> tools ->
  specialists -> scenario lifecycle -> EvidenceBundle`; live-like and journal replay use the same
  reducer, tools, specialists, scenario transitions, and trace identities.
- **Reason:** Closing at evidence establishes causal live/replay parity without prematurely coupling
  interpretation to trade authorization or broker behavior.
- **Consequence:** Master fusion, Discipline Guard, agentic Risk, execution, position management, and
  broker/P&L simulation remain explicitly unimplemented Phase 7+ work. Replay-only strategy logic is
  prohibited.

## 2026-09-09 — Append-only semantic runtime journal

- **Decision:** Persist content-addressed `JournalRecord` payloads with event, parent, and previous
  linkage plus explicit applied/duplicate/no-op/rejected outcomes. SQLite UPDATE and DELETE are
  blocked; database row IDs do not affect semantic identity.
- **Reason:** Live/replay parity and diagnosis require the exact causal facts, memory, evidence,
  thesis/scenario states, and outcomes that existed at decision time.
- **Consequence:** Exact duplicates are auditable no-ops, snapshot mismatches reject, and journal
  replay can reconstruct Phase 6 traces without revising history.

## 2026-09-09 — Phase 7 Risk is a separate deterministic final veto

- **Decision:** Only Discipline `PASS` enters the versioned financial Risk boundary. Risk consumes
  bounded causal runtime/account/broker facts, performs deterministic safety vetoes and sizing, and
  emits `PASS`, `REJECT`, `NO_ACTION`, or `EMERGENCY_STOP`; it never creates a broker instruction.
- **Reason:** Behavioral cadence, financial survival, and broker execution require separate
  authorities and independently auditable outcomes.
- **Consequence:** Missing or stale state fails closed, sizing reuses the established broker-spec
  primitive, equivalent live/replay inputs have identical identities, and only Risk `PASS` can reach
  a future execution boundary.

## 2026-09-09 — Phase 7 execution is provenance-bound and demo-safe

- **Decision:** Only a linked Risk `PASS` becomes a content-addressed `ExecutionIntent`. The shared
  adapter contract is disabled by default; the reference adapter permits demo accounts only and
  rechecks bounded pre-submit facts without altering direction, volume, stop, or thesis identity.
- **Reason:** Transport retries, changed broker conditions, and uncertain acknowledgements must not
  bypass Master, Discipline, Risk, or produce duplicate orders.
- **Consequence:** Stable intent IDs are reserved before submission. Duplicate and `UNKNOWN`
  submissions are never resent without future reconciliation; partial remainders are reported, not
  automatically resubmitted. Results enter the existing runtime execution-feedback path. Direct
  MT5/MQL5 transport and durable recovery remain unimplemented.

## 2026-09-09 — Execution recovery is append-only and fail-closed

- **Decision:** Durable execution state is reconstructed from append-only SQLite transitions.
  Reconciliation uses exact persisted linkage only; every later report explicitly supersedes the
  previous report, and checkpoints are recovery anchors rather than authority.
- **Reason:** Mutating UNKNOWN/CONFLICT history or heuristically pairing broker objects could hide
  duplicate exposure after a crash or lost acknowledgement.
- **Consequence:** UNKNOWN, broker-only/local-only objects, and ticket/direction/material-volume
  conflicts block safe resume until a new semantic reconciliation record resolves them. Broker-only
  remains a classifiable anomaly because manual trades may be legitimate. No mutable current-state
  execution table exists.

## 2026-09-09 — Restart recovery is a future safety gate

- **Decision:** Unattended runtime may resume only after journal flush/cursor restoration, MT5
  account/position/order reconciliation, missing-candle backfill, explicit continuity handling, TTL
  evaluation, and freshness validation.
- **Reason:** A process restart cannot safely infer broker truth or silently bridge missing intrabar
  history.
- **Consequence:** Phase 6 does not claim restart recovery; Phase 7+ entries must fail closed until the
  reconciliation gate is implemented and satisfied.

## 2026-09-09 — Local reasoning and self-improvement remain governed candidates

- **Decision:** A future local LLM may sit behind stable evidence/memory contracts with bounded modes,
  timeout, structured validation, provenance checks, and deterministic fallback. Evolution follows
  experience → reflection → proposal → replay/shadow comparison → explicit promotion.
- **Reason:** Reasoning experiments and agent/tool proposals must not mutate production behavior or
  weaken deterministic fallbacks.
- **Consequence:** No LLM, vision, reflection, automatic gap detection, or autonomous deployment is a
  Phase 6 dependency. Final OOS governance and manual promotion remain intact.

## 2026-09-10 — Open-position management is a separate deterministic boundary

- **Decision:** Manage an already-open position through a strict content-addressed context and pure
  evaluator that emits only `NO_ACTION`, `HOLD_POSITION`, `PROTECT_POSITION`, or `EXIT_POSITION`.
  Task 5 safe readiness and exact execution-to-position linkage are mandatory. V1 protection is
  limited to a monotonic, policy-enabled, broker-valid move toward break-even.
- **Reason:** Entry evidence cannot safely double as an exit, reversal, or trailing strategy, and
  uncertain broker state must never trigger autonomous position changes.
- **Consequence:** HOLD creates no modification, bearish evidence cannot silently reverse a long,
  and protection/exit outcomes remain append-only journal facts that require a future dedicated
  safety validation and transport. Scale-in/out, dynamic trailing, and broker submission are absent.

## 2026-09-10 — Position actions require independent action-time safety

- **Decision:** A `PositionManagementOutcome` cannot be transported directly. A separate immutable
  action context rechecks current authoritative position, exact execution/broker linkage, Task 5
  reconciliation/readiness, freshness, volume, and broker constraints. Only safety `PASS` creates a
  content-addressed `MODIFY_PROTECTIVE_STOP` or full `CLOSE_POSITION` intent.
- **Reason:** Broker/manual changes and elapsed time can invalidate an otherwise valid management
  recommendation before transport. A close is not an opposing entry, and stop normalization must
  never widen risk.
- **Consequence:** HOLD produces no intent; uncertain facts fail closed as `REJECT` or
  `EMERGENCY_BLOCK`. The runtime journal stores an idempotent append-only management → safety →
  intent chain. Position-action transport/results, reversal, scale-in/out, and broker calls remain
  unimplemented.

## 2026-09-10 — Task 8 uses a swappable direct MetaTrader5 demo gateway

- **Decision:** Implement a narrow lazy-loaded `MT5Gateway` with direct Python `order_check` then
  `order_send` adapters for demo entries, monotonic protective-stop changes, and exact full closes.
  Broker snapshots enter the existing recovery snapshot, runtime-event, and reducer path. Execution
  remains `DISABLED` by default; `DRY_RUN` performs the complete preflight and `order_check` but no
  mutating broker call.
- **Reason:** This closes the smallest testable broker boundary while preserving all upstream
  Master, Discipline, Risk, intent, recovery, reconciliation, and journaling contracts for a future
  MQL5/IPC transport.
- **Consequence:** Demo mode must be proven from the current account immediately before mutation.
  Broker acceptance is authoritative even after a passing check. An exception, absent response, or
  uninterpretable acknowledgement after submission becomes append-only `UNKNOWN` and is never
  resent automatically. Position actions have their own durable reservation/result transitions and
  can only address an exact ticket; live money, fuzzy symbol/ticket matching, reversal, scale-in,
  runtime orchestration, MQL5/IPC, and a simulated broker remain absent.

## 2026-09-10 — Task 9 composes one restart-safe replay/shadow/demo runtime

- **Decision:** Add a narrow `RuntimeOrchestrator` that restores committed semantic state, acquires
  broker truth in live-like modes, performs exact reconciliation/readiness, invokes one injected
  decision-cycle processor, dispatches only in DEMO, routes results through canonical events, and
  coordinates checkpoint/flush/close. `DISABLED` is the checked-in default; there is no live mode.
- **Reason:** Continuous demo operation and daily host restarts require deterministic sequencing,
  but duplicating Master, Discipline, Risk, position-management, or broker semantics inside a loop
  would break live/replay parity and auditability.
- **Consequence:** Replay, shadow, and demo share semantic contracts. Shadow journals would-act
  intents without mutation. DEMO reacquires readiness before every action; UNKNOWN or reconciliation
  anomalies block autonomy. Runtime paths and terminal location remain operational metadata.

## 2026-09-10 — Phase 8 experiences are exact, immutable facts before reflection

- **Decision:** Normalize Phase 7 journal, ledger, and replay outcomes into content-addressed actual
  experience records joined only by persisted semantic IDs, then store them in append-only SQLite.
  Counterfactual experiences use a separate explicitly simulated contract.
- **Reason:** Reliability analysis and future reflection need queryable causal facts without fuzzy
  timestamp inference, fabricated values, mutable history, or accidental mixing of actual and
  simulated outcomes.
- **Consequence:** Missing exact links produce explicit incomplete attribution. Replay validation
  retains only fixed-size `RUNTIME_EVENT` and `AGENT_EVIDENCE` runner records needed by attribution,
  while downstream Phase 7 semantics remain journaled by the orchestrator. Task 1 exposes only
  deterministic descriptive analytics; Reflection, proposals, graph/vector indexing, LLMs, tuning,
  and policy mutation remain outside scope.

## 2026-09-11 — Daily reflection is causal, guarded, and append-only

- **Decision:** Aggregate immutable experiences by half-open UTC day using `available_at`, under a
  content-addressed diagnostic `ReflectionPolicy`. Persist immutable findings and explicit
  `PASSED`, `INSUFFICIENT`, or `UNAVAILABLE` sample guards; revisions must append and name the latest
  same-day reflection they supersede.
- **Reason:** Reflection must distinguish knowledge time from trade time, avoid invented conclusions
  from weak or missing samples, and retain an auditable history when source attribution is revised.
- **Consequence:** Canonical JSON and exact experience IDs determine identity. Identical reruns are
  idempotent. Daily findings remain descriptive and cannot tune Master, Discipline, Risk,
  execution, or position-management behavior. Weekly reflection, proposals, graphs, RAG, LLMs, and
  runtime mutation remain outside Task 2.

## 2026-09-11 — Weekly patterns begin as observations and advance only explicitly

- **Decision:** Aggregate terminal Daily Reflections into ISO Monday-to-Monday UTC records, validate
  every exact Experience source, and suppress patterns for incomplete weeks. New success/failure
  patterns always start as `OBSERVATION`; later status changes are explicit immutable operator or
  evaluation actions replayed as a linear chain.
- **Reason:** Repeated evidence should be queryable without turning descriptive recurrence into
  hidden truth, while incomplete coverage and revised daily attribution must remain auditable.
- **Consequence:** Pattern keys bind only stable semantics and recur across weeks, while observation
  IDs bind interval and evidence. Weekly revisions and lifecycle transitions append and supersede;
  no mutable status, automatic validation, proposal, tuning, or runtime mutation exists.

## 2026-09-11 — Improvement proposals are recurring-evidence advisories

- **Decision:** Create one immutable advisory proposal only when a semantic pattern key recurs in at
  least two complete weeks and every required completeness, provenance, day-support, and
  experience-support guard passes. Revalidate every exact pattern/finding/daily/Experience link.
- **Reason:** A single observation or copied identifier is insufficient authority for a change,
  while repeated guarded evidence should be reviewable through a stable, auditable artifact.
- **Consequence:** Proposals use deterministic templates, start as `OBSERVATION`, supersede rather
  than overwrite when evidence changes, and advance only through explicit append-only actions.
  `VALIDATED` means evidence status only; no code, config, runtime, replay, or broker mutation occurs.

## 2026-09-11 — Proposal evaluation is preregistered evidence, not deployment authority

- **Decision:** Register an immutable evaluation candidate and plan only for an exact proposal whose
  replayed lifecycle status is `CANDIDATE`. Persist supplied observations, plan-derived criterion
  outcomes, and a separate operator evidence decision as append-only content-addressed records.
- **Reason:** Criteria defined after seeing results permit selection leakage, while combining an
  evidence judgment with proposal promotion or deployment would erase the operator boundary.
- **Consequence:** Plans precede results and copy the proposal's exact canonical provenance. Final
  OOS observations are retained only for reporting and cannot influence selection, tuning,
  calibration, or acceptance. `ACCEPT_EVIDENCE`, `REJECT_EVIDENCE`, and `DEFER` never transition a
  proposal or mutate code, configuration, models, runtime, or deployment state.

## 2026-09-11 — Evaluation execution is exact, deterministic, and Final-OOS blind

- **Decision:** Execute an exact persisted proposal-evaluation plan only through a closed
  `CANONICAL_METRIC_SAMPLES_V1` adapter over content-digested DEVELOPMENT/VALIDATION artifacts.
  Preserve every preregistered Final OOS metric as unavailable without requesting its artifact.
- **Reason:** Execution must not expand or retrospectively change the plan, and operational retry
  times must not break content-addressed reproducibility or expose protected evidence.
- **Consequence:** Request identity excludes `requested_at`; audit identity excludes `started_at`
  and `completed_at`. Both remain strict-UTC audit facts. Equivalent semantic retries reuse exact
  request/result/audit IDs and result bytes. Append-only audits confer no tuning, proposal
  promotion, replay/challenger, deployment, runtime, or broker authority.

## 2026-09-11 — Candidate replay begins with one governed fixture engine

- **Decision:** Establish a narrow `CandidateReplayEngine` protocol with only the allowlisted
  `CONTROLLED_REPLAY_FIXTURE_V1` implementation. Bind each request to an exact persisted CANDIDATE
  proposal, candidate, plan, seed/environment, and content-digested DEVELOPMENT/VALIDATION causal
  fixture; emit only Task 6 canonical sample artifacts for preregistered scope keys.
- **Reason:** Producer-side replay governance and Task 6 compatibility can be proven without
  prematurely injecting arbitrary candidate types into the already-validated Phase 7 kernel or
  creating a plugin, tuning, deployment, broker, or Final OOS path.
- **Consequence:** Requests, outputs, and terminal audits are append-only and content-addressed;
  operational timestamps and output paths do not affect identity. Completed retries reuse exact
  artifact bytes without rerunning the engine. Full Phase 7 candidate injection and real proposal
  evaluation require separate approval.

## 2026-09-11 — Frozen candidates enter through one shared-kernel policy boundary

- **Decision:** Introduce a content-addressed `SharedKernelPolicySet` at the existing system-replay
  composition root and permit V1 to replace only its `FusionPolicy` from an exact frozen
  `CONFIGURATION / MASTER_FUSION` candidate. Bind each run to authoritative governance records and
  content-digested DEVELOPMENT/VALIDATION CSV manifests.
- **Reason:** Candidate evidence must exercise the same tools, specialists, lifecycle, Master,
  Discipline, Risk, execution, and position-management semantics as live/replay operation without
  creating scattered overrides or a candidate-only strategy.
- **Consequence:** The omitted/default policy set remains byte-identical on the controlled replay.
  Migration 012 stores requests, inputs, replay refs, outputs, and audits append-only. Only closed,
  preregistered metrics become Task 6/7 artifacts; Final OOS, tuning, broker access, promotion,
  deployment, runtime mutation, and the seven real proposals remain outside authority.

## 2026-09-11 — Paired comparison reuses preregistered candidate criteria unchanged

- **Decision:** Compare exact baseline and candidate DEVELOPMENT/VALIDATION canonical artifacts only
  when proposal/candidate/plan, baseline policy, frozen configuration, manifests, scopes, seed, and
  environment are explicitly bound. Calculate `candidate - baseline` using canonical decimal
  serialization, but evaluate only the candidate through the existing `AcceptanceCriterion`.
- **Reason:** Baseline context is useful evidence, while adding a delta threshold after results exist
  would create an unregistered acceptance rule and selection leakage.
- **Consequence:** Baseline and delta never change PASS/FAIL. Missing or non-identical paired evidence
  is UNAVAILABLE. Final OOS remains structurally inaccessible. Migration 013 is append-only and
  deterministic retries reuse exact result bytes without replay, tuning, promotion, deployment,
  runtime mutation, broker access, or execution of the seven real proposals.

## 2026-09-12 — Paired-result review is a linear human evidence chain

- **Decision:** Append immutable `ACCEPT_EVIDENCE`, `REJECT_EVIDENCE`, or `DEFER` reviews only after
  exact paired-result/request/proposal/candidate/plan verification. Include strict-UTC effective time
  in semantic identity and require each later record to reference the current terminal review.
- **Reason:** Human judgment must be auditable and retry-safe without permitting stale reviews to
  fork history or conflating evidence acceptance with proposal promotion or deployment.
- **Consequence:** Migration 014 has no mutable current-state table; terminal state is replayed from
  immutable predecessors. Identical retries reuse IDs, while stale/forked histories fail closed.
  Paired-result bytes and proposal status remain unchanged, and no Final OOS, execution, tuning,
  runtime, deployment, or broker authority is introduced.

## 2026-09-12 — Accepted review authorizes permission, not a lifecycle mutation

- **Decision:** Permit only an exact current `CANDIDATE` proposal and its terminal
  `ACCEPT_EVIDENCE` paired review to support a content-addressed `CANDIDATE -> VALIDATED`
  authorization. Store authorizations as a strict append-only linear chain per proposal.
- **Reason:** Human acceptance should be usable as explicit permission while preserving separation
  between evidence review, authorization, proposal lifecycle action, and deployment.
- **Consequence:** Authorization time is strict UTC and part of identity. Identical retries reuse the
  same record; stale/forked authorization history fails closed. The bridge never calls the proposal
  transition API and has no Final OOS, evaluation, replay, tuning, runtime, deployment, or MT5 path.

## 2026-09-12 — Local LLM reasoning begins as an offline append-only boundary

- **Decision:** Implement only `REFLECTION_EXPLANATION` through a provider-neutral protocol and one
  loopback native Ollama adapter. Bind exact provider/model and code-owned prompt/schema identities,
  accept only bounded immutable context, validate strict structured output/citations, and persist
  requests, responses, and terminal attempts append-only.
- **Reason:** Local explanations can aid controlled reflection research without becoming an
  instruction channel, hiding provider/model changes, retaining chain of thought, or coupling an
  unreliable generative dependency to deterministic trading.
- **Consequence:** Exact completed-result reuse skips provider invocation and preserves response
  bytes; failures remain permanent audit evidence. Semantic identities and reuse are deterministic,
  while independent generations are not promised byte equality. No RAG, Experience Graph, cloud
  provider, arbitrary tool use, Final OOS, proposal promotion, deployment, runtime, broker, or MT5
  authority is introduced.

## 2026-09-15 — Phase 9 stabilization preserves history and one semantic kernel

- **Decision:** Version-dispatch runtime-journal semantic decoding, preserve V1 Shadow-cycle bytes
  and IDs, and write interaction-bearing cycles as V2. Replay excludes rejected-only events while
  preserving their event and outcome records. Every completed M5 event in Shadow and replay uses the
  shared evidence kernel; the scanner remains observational.
- **Reason:** Schema evolution, rejected-event resurrection, and scanner-gated quiet processing each
  violated deterministic replay or historical-evidence guarantees.
- **Consequence:** Mixed V1/V2 journals decode deterministically, unknown/corrupt versions fail
  closed, and live/replay event semantics are aligned without changing Master, Discipline, Risk,
  sizing, execution authorization, symbol selection, or alpha policy.

## 2026-09-15 — Dataset completion and Final-OOS governance are explicit

- **Decision:** Require a timezone-aware source-availability cutoff before dataset synchronization
  and exclude bars that have not closed by it. Development training and comparison expose only
  TRAIN/VALIDATION metrics; final OOS is an explicit, one-way post-freeze evaluation.
- **Reason:** Supplied forming bars and repeated OOS inspection could contaminate causal features or
  model selection even when downstream fitting code was otherwise chronological.
- **Consequence:** M5/H1/H4 completion boundaries are testable and the conservative MTF lag remains
  unchanged. Historical runs whose OOS metrics were inspected during experimentation are honestly
  classified as contaminated for clean final-performance claims.

## 2026-09-15 — Operator process ownership and offline audit failures fail closed

- **Decision:** Measure LLM attempt duration with a monotonic clock, persist safe terminal failures
  for unexpected provider/response-persistence exceptions, and exact-identity terminate spawned
  Dashboard/Shadow children when readiness or durable registration fails. Exercise the singleton
  lock with two real processes.
- **Reason:** Zero-duration audits and unowned startup failures obstruct diagnosis and can leave
  orphan processes even when trading semantics remain safe.
- **Consequence:** Operational failure evidence is more accurate, startup cleanup remains
  PID-reuse-resistant, and no new broker or runtime reasoning authority is introduced. Phase 9 Task
  2 retrieval/embedding work remains PAUSED.

## 2026-09-15 — Dashboard yields MT5 ownership to the managed runtime

- **Decision:** Do not perform an implicit MT5 probe while rendering the Overview. Require the
  operator's explicit **CHECK MT5 CONNECTION** action in stopped/error states, and suppress direct
  Dashboard probes while a managed Shadow child is active.
- **Reason:** Streamlit fragment rendering kept START unavailable during the terminal IPC timeout,
  and an in-flight Dashboard probe could compete with the newly started child for MT5 ownership.
- **Consequence:** START and duplicate START render promptly and the managed child has exclusive MT5
  initialization ownership. The IPC timeout was isolated to a different terminal installation; the
  configured Vantage terminal at `C:\Program Files\MetaTrader\terminal64.exe` initializes and
  resolves `XAUUSD.sc`. The real Dashboard smoke reached RUNNING, processed a completed M5, reused
  the exact managed instance on duplicate START, and stopped gracefully with zero broker mutation
  or orphan process. Phase 9 Task 2 remains PAUSED.

## 2026-09-15 — Same-bar Shadow restart remains fail-closed

- **Decision:** Treat an immediate restart before a newer completed M5 exists as a known operational
  constraint. Do not weaken persisted source-sequence, journal, replay, ordering, or decision
  semantics to accept the already-processed completed bar.
- **Reason:** The immediate restart rejected the same latest M5 as `stale source sequence`, while a
  restart after the next genuinely completed M5 accepted that new bar naturally and returned to
  healthy waiting. This distinguishes a timing edge from a restart-state defect.
- **Consequence:** Operators wait for the next completed M5 before restarting a stopped instance
  that already processed the latest bar. The verified newer-bar restart passed through RUNNING,
  completed-M5 processing, HOLD, graceful STOP, and exact-process exit with zero broker mutation.
  No runtime semantic change is authorized; the stabilization gate passes and Task 2 remains PAUSED.

## 2026-09-16 — Live compute is causal-event-driven and discussion impact is explicit

- **Decision:** Restrict idle Shadow polling to quote health plus a two-row completed-M5 probe;
  compute full M5 features only for a new completed M5 and reuse M15 results until a new completed
  M15. Separate the Dashboard's two-second lifecycle-control fragment from five-minute analytical
  fragments. Record operational performance in a non-semantic sidecar. Persist a bounded interaction
  impact record with exact Master before/after values.
- **Reason:** Full M5/M15 history reads and page-wide analytical rerenders were recurring without a
  new causal event. Master attribution also needed to distinguish excluded no-stance evidence from
  valid uncertainty and contradiction penalties, while discussion effects needed a measured result.
- **Consequence:** Idle polls do not run feature engineering, specialists, historical similarity,
  LLM, Master, or interaction. Broker health remains independently refreshed. Fusion thresholds and
  formulas are unchanged: no-stance evidence retains zero applied weight, and aligned raw confidence
  may correctly remain below threshold after recorded uncertainty/internal-contradiction penalties.
  Large live journals are queried by indexed semantic subsets for recovery and Candidate context,
  avoiding repeated full-history decoding without rewriting history or changing replay. V1 discussion
  remains advisory and records zero confidence/stance change. Phase 9 Task 2 remains PAUSED.

## 2026-12-17 — Bulk MT5 history is converted from broker clock to true UTC

- **Decision:** `data/download_mt5.py`, `data/build_mt5_dataset.py`, and
  `data/inspect_mt5_history.py` convert MT5 bar times through `axq.mt5.history_time` using an explicit
  broker clock rule (default `new-york+7`, or a fixed `utc+N`). Range requests are translated to the
  broker wall clock, and a fresh tick must confirm the rule before any download; a stale tick is
  retried while a just-launched terminal syncs, then fails closed. `--allow-unverified-clock` is the
  only explicit override (needed while the market is closed).
- **Reason:** The three scripts stored MT5 epoch seconds as UTC, but MT5 reports broker wall-clock
  time. On Vantage that is New York + 7h, so history was 3 hours late in US summer and 2 hours late
  in US winter. The live Shadow path already normalized ticks, but it infers one whole-hour offset,
  which cannot cover history that spans a daylight-saving change.
- **Consequence:** New downloads carry true UTC bar opens, so session features, the execution-window
  analysis, and live/replay comparisons use one clock. Raw files and datasets built before this fix
  (including `data/raw/mt5/xauusd-six-months` and the Phase 7/8 replays built from it) remain
  broker-time labelled; re-download them before drawing any session- or time-of-day conclusion.
  Position, deal, and Dashboard quote timestamps in `axq.mt5.snapshot` and
  `axq.dashboard.mt5_reader` have the same broker-clock assumption and are not changed here.

## 2026-12-17 — Live account, position, order, and Dashboard quote times are broker-clock aware

- **Decision:** `MT5BrokerSnapshotProvider` converts position `time`, order `time_setup`, and order
  `time_expiration` with the session's frozen `MT5BrokerTimeNormalizer`, the same one the Shadow
  runtime already uses for ticks and M5/M15 bars. `MT5EntryPreflight`, `MT5ExecutionAdapter`, and
  `MT5PositionActionAdapter` accept an optional `broker_time_normalizer` and pass submission-time
  ticks through `normalize_tick` before their unchanged freshness checks (stale, or later than the
  local UTC clock, still blocks the mutation); a broker offset change mid-session fails closed. The
  Dashboard has no session normalizer, so `read_live_mt5_snapshot` converts the quote time with the
  `axq.mt5.history_time` clock rule (`broker_clock`, default `new-york+7`), via the new scalar
  `broker_epoch_seconds_to_utc`. Without a normalizer the snapshot and transports keep the legacy
  UTC reading; on any broker ahead of UTC that path already fails closed (tick `CLOCK_SKEW` / "tick
  ahead").
- **Reason:** The 2026-09 snapshot code left object times unconverted because their clock was "not
  proven equivalent" to ticks. It is now proven, read-only, on the Vantage demo terminal: all
  three deals of the last 120 days matched a tick at the deal's own encoded time (none at ±2h or
  ±3h), and each open position's `time` equals its opening deal's. Left unconverted, a position opened within the
  last 2–3 hours carries an `opened_at` later than the snapshot's `as_of`, which the Position
  Management and Discipline contracts reject and which makes position age negative; the Dashboard
  showed every fresh quote as STALE; and both transports could never pass their tick check on
  Vantage.
- **Consequence:** Master, Discipline, and Risk semantics are unchanged; they now receive true UTC
  object times. The transports are not wired to a live session anywhere yet, so whoever wires them
  must pass the session normalizer. A position held across a US daylight-saving weekend is
  converted with the session's current offset, so its `opened_at` can be off by one hour (earlier
  in spring, later in autumn, never in the future); the Shadow runtime has no configured broker clock
  rule to do better. **Persisted rows written with broker-time values:**
  `.worktrees/phase-9-llm-reasoning/runtime/live-shadow/shadow-runtime.sqlite3` holds 140 records
  (20 `RUNTIME_EVENT` `POSITIONS_UPDATED`, 120 `RUNTIME_STATE`) from 2026-09-16 14:03:01Z to
  14:35:08Z for one manual XAUUSD BUY, ticket 2028463271, recorded with `opened_at`
  2026-09-16T17:03:00Z, three hours later than true UTC (true open 14:03:00Z). A read-only scan of
  every other journal under the repository found no position or order times, and Dashboard quote
  times are never persisted. The journal is append-only and is not rewritten; anyone reading it must
  subtract three hours from those `opened_at` values.

## 2026-12-18 — The hourly check leads with candle size, not direction

- **Decision:** Add a standalone, read-only "hourly check" console (`axq.hourly_check`,
  `scripts/hourly_check.py`, `下一小时体检.cmd`). For the XAUUSD H1 candle that is forming, it shows:
  - the expected high−low with an 80% band;
  - a direction probability, shown with its tested hit rate;
  - nearby key levels;
  - a self-scored 7-day track record.

  It is not wired into Master, Shadow, Discipline, or Risk, and it makes market-data MT5 calls only.
- **Reason:** The user asked for a tool that says whether the next candle goes up or down. A
  walk-forward study (H1 2020-01..2026-12, test months 2022-01..2026-11, each fitted only on earlier
  bars) found:
  - **Direction:** about 51% accuracy. Even the most confident 5% of calls reached only 51.6%, with
    years flipping sign, and a 0.18 spread against a 2.4 median body erases that.
  - **Size:** predictable. Recent range × hour-of-day correlates 0.75 with the actual range.

  A direction-only tool would therefore mislead, and size is what is useful.
- **Consequence:**
  - **Size gate.** Size is shown only while walk-forward MAE ≤ 0.95× the naive 24-bar mean and the
    80% band covers 75–85%. At introduction: 0.86× and 78.9%.
  - **Direction.** It is always shown with its bucket's tested hit rate: 50.2% / 52.1% / 52.1% for
    |p−0.5| < 2%, 2–4%, ≥ 4%.
  - **Wording.** The output never says buy or sell.
  - **Journal.** It is append-only; scoring adds rows and never edits earlier ones.
  - **Models.** They refit at start and daily, are not registered, and promote nothing.
  - **Stale terminal (found in the first live run, 2026-12-21).** A just-launched terminal serves
    cached bars, which looked like a closed market. "Closed" is now decided by the regular New York
    schedule. Otherwise the check waits up to 30 s once per connection, then says MT5 has no current
    quotes. The fresh-tick check runs on every poll, so a dropped connection hides the numbers.
  - **Longer horizons.** Predictability over 4h or a day was not studied and needs its own test.

## 2026-12-21 — The gold workspace predicts whether a level is touched, not direction

- **Decision:** Add a standalone, read-only local page (`axq.gold_workspace`, `scripts/gold_workspace.py`,
  `黄金工作台.cmd`) built around the probability that a price is touched within 1, 4 or 23 trading hours.
  It shares the read-only H1 feed with the hourly check and is not wired into Master, Shadow,
  Discipline or Risk. The user chose a separate page over a tab in the AXQ Dashboard.
- **Reason:** A walk-forward study on XAUUSD H1 from 2018-04 (quarterly refits, overlapping labels
  purged) kept 2024-07..2026-11 as a confirmation period.
  - **Direction:** logistic regression (gold only, or with XAGUSD, EURUSD, USDJPY and SP500) and
    LightGBM never beat always guessing up. Best 52.2% / 54.0% / 58.6% at 4 / 23 / 115 bars, against
    52.7% / 54.4% / 58.9%.
  - **Touch:** scaling by recent volatility and hour-of-day activity gives calibrated chances. Over
    2021-01..2026-12 the mean calibration error is 0.2 / 0.3 / 0.8 points, and Brier is 8.6% / 6.2% /
    2.2% below the frequency of the last 1000 hours.
  - **Any time of day:** on M5 data from 2025-10, asking at half past is as accurate as on the hour.
- **Consequence:**
  - **Gate, per horizon.** Hidden unless Brier beats the simple frequency over all quarters and over
    the last 180 days, calibration error is at most 3 points, and the 80% band covers 75–85%.
  - **Journal.** Append-only, with distances fixed in advance.
  - **History.** Gold "H1" before 2018-04 on this terminal is daily bars; never train on it.
  - **Limits.** Touch chances say nothing about what price does after the touch. The 1-day horizon has
    the smallest advantage.

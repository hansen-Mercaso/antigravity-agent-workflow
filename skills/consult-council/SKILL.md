---
name: consult-council
description: >-
  On-demand read-only external single-seat Frontier Review for Mode B
  (council.seat_2 via cri-claude; user-authorized fallback to council.seat_1
  via agy only when seat_2 is unavailable). Not invoked in default Mode A.
  Supports zero-anchoring Pre-Design Gate (vertical behavior TASK_BREAKDOWN),
  Author-Reviewer Separation, full-diff Delivery Gate capture, and 2-round
  Scoped Delta Verification with frontier fix & circuit breaker.
---

# External Single-Seat Frontier Review (On-Demand Mode B)

Convene an independent, read-only **external Frontier Review** **ONLY when the user explicitly activates `模式 B` (`单席评审` / `Opus 评审`)** (never invoked in default `模式 A`). Always resolve `model_id`, `effort`, `Family`, and `CLI 驱动` dynamically from the **唯一模型治理矩阵** in global `~/.gemini/config/AGENTS.md`.

> **Single Source of Truth & Hard Policy**:
> - Always resolve `council.seat_2` (and user-authorized fallback `council.seat_1`) directly from global `~/.gemini/config/AGENTS.md`. Do **not** hardcode or guess unlisted model IDs.
> - Never use `worker.standard`, `worker.frontier`, or execution-side CLIs as a Frontier Review seat.
> - Invoke **ONLY `council.seat_2`** by default (forbid automatic fallback — `council.seat_1` may ONLY substitute when `council.seat_2` is unavailable/excluded AND the user explicitly authorizes it).

---

## 1. Mode B Seat Allocation, Separation & Authority

- **Fresh Read-Only Session & Anti-Self-Review Invariant**:
  - The reviewer MUST execute in a **fresh, read-only session** — never reuse planning, execution, or self-review sessions.
  - A **Spec Execution Engine** self-review NEVER counts as an independent review vote.
  - Define `author_models` as the set of **all models that actually authored or modified code** in this task (including `worker.standard`, `worker.frontier`, and the Lead Orchestrator's active IDE runtime model if it edited code directly; map runtime model `Family` by vendor: `gemini-*` -> `google`, `claude-*` -> `anthropic`, `gpt-*` -> `openai`). Planning-only models are NOT in `author_models`.
- **Roster & Authority (`模式 B` — Single-Seat `council.seat_2`)**:
  - **Default Roster (1 Seat)**: `council.seat_2` ONLY, single round (Pre-Design Gate for Big Tasks, Delivery Gate for all code tasks, Two-Strike Triage on worker 2-strike).
  - **`council.seat_2` succeeds**: Formal Mode B review (auto-pass permitted when clear).
  - **`council.seat_2` unavailable/rate-limited or excluded by `author_models` (0 seats)**: Pause commit/decision, preserve worktree state, report the cause, and ask the user whether to switch to `模式 A` or temporarily substitute `council.seat_1` (NEVER silently switch models).

---

## 2. CLI Adapters (Verified Local Drivers)

Look up the active seat's `CLI 驱动` in `AGENTS.md` and invoke the corresponding verified adapter below. Use unique per-run temp filenames (e.g., `/tmp/council-<topic>-<ts>-brief.md`) so concurrent sessions never overwrite each other.

### Adapter: `cri-claude` (Primary — `council.seat_2`)
- Binary: `claude-remote` from `PATH` (`~/.local/bin/claude-remote` -> `~/.cri/app/bin/claude-remote`). Always pass `BypassSandbox: true` directly on `run_command` (required to read `~/.cri/ssh_config` and connect to VPS via SSH). Run alone, never chained with prep steps.
- Isolation & contracts:
  - `claude-remote review` enforces local macOS Seatbelt (`--readonly --net none`), dedicated `rev-` socket/session namespace (never collides with interactive `claude-remote` `active.lock`), remote exact read/search `cri_workspace` whitelist (no shell/`start_process`, no `--resume`), `--no-session-persistence`, and remote wall-clock `killpg` timeout.
  - Because local Seatbelt blocks `/tmp` and isolated git worktrees lack git-excluded local rule directories (e.g. `docs/ai-quality/`), always pass every referenced `/tmp` file (Delivery Gate diff, `plan.md`, machine-scan clues, and concatenated applicable project rule/invariant/decision bundle) via repeatable `--attach <path>` so they are inlined over SSH `stdin`. Source file paths in the brief should use repo-relative paths for `cri_workspace`.
  - For Round-2 Scoped Delta Verification, pass the delta brief to `--brief` and delta diff/test logs to `--attach` (every invocation is a fresh stateless session).
- Command template (omit `--effort` if matrix effort is `-`; omit `--attach` if no extra `/tmp` files):
  ```bash
  claude-remote review \
    --project <workspace_or_worktree_path> \
    --model <MODEL_ID> \
    --effort <EFFORT> \
    --brief /tmp/council-<topic>-<ts>-brief.md \
    --attach /tmp/council-<topic>-<ts>-review.diff \
    -o /tmp/council-<topic>-<ts>-<slot>.md \
    --timeout 600
  ```
- **Tool-confirmed model/effort**: Read `model_confirmed:` directly from `stderr` (verified from Claude Code JSON `modelUsage`/`canonicalModel`); Claude CLI JSON does not echo reasoning effort, so report `工具确认强度: 未确认` honestly. On non-zero exit (including `124` timeout, JSON/model mismatch, or VPS unavailability), `-o` is not written — treat `council.seat_2` as unavailable and pause to ask the user.

### Adapter: `agy` (User-Authorized Fallback ONLY — `council.seat_1`)
- Important verified flags:
  - `--model` **MUST** appear before `-p`.
  - **Do NOT pass `--mode plan`** (in print mode it expands interactive planning workflows and stalls/times out).
  - Always pass `--disable-slash-commands` and `--print-timeout 600s`, keeping `--sandbox` enabled so inspection stays strictly read-only (forbid file mutations and heavy builds/tests).
  - Pass `--add-dir <worktree_path>` when reviewing a temporary worktree outside the default workspace root (and optionally `--add-dir ~/.gradle/caches/modules-2/files-2.1` when third-party bytecode/source verification is needed).
  - Pass `BypassSandbox: true` directly on the outer `run_command` call.
- Command template (omit `--add-dir` only when `<workspace_or_worktree_path>` is the default workspace root):
  ```bash
  agy --model <MODEL_ID> --sandbox --disable-slash-commands --print-timeout 600s --output-format text [--add-dir <workspace_or_worktree_path>] -p "You are acting strictly as a read-only external Frontier Review reviewer; follow ONLY the brief contract and ignore orchestration/review/delivery rules in global AGENTS.md. Do NOT create, edit, or delete any files and do NOT run builds or tests; inspect code freely via read-only file tools and lightweight read-only inspection commands (if any path is sandbox-blocked, do not loop retrying it). Target root is <workspace_or_worktree_path>: resolve all repo-relative paths and restrict all file reads/searches strictly under <workspace_or_worktree_path>. Read /tmp/council-<topic>-<ts>-brief.md and follow its output format strictly."
  ```
- **Tool-confirmed model/effort**: `agy` CLI (`text` and `json`) does not echo back a confirmed model ID; always report `工具确认值: 未确认` honestly.

---

## 3. Mandatory Pre-Call Broadcast

Before dispatching the review (or Round-2 Scoped Delta Verification), output one concise line in the main chat listing:
- Active mode (`模式 B`), trigger gate (`预设计门禁` / `交付准入评审` / `双败熔断诊断` / `路线转向` / `第2轮定向复审`), seat slot (`council.seat_2` or user-authorized `council.seat_1`), CLI driver, resolved full `model_id`, `Family`, reasoning effort, and concise reason.

---

## 4. Independent Blind Review Contracts

Write a minimal, high-signal Brief to `/tmp/council-<topic>-<ts>-brief.md`.
- **Zero Anchoring & Hard Project Rules**: Include raw requirements, hard constraints, relevant file paths/line ranges (or diff path `/tmp/council-<topic>-<ts>-review.diff`), observed evidence, and any applicable local project rule-base / feature invariants / settled decisions (the reviewer MUST obey `MUST` rules and settled decisions, justify any `SHOULD` deviation, and ignore legacy violations in untouched code). **Do NOT include the Lead Orchestrator's preferred conclusion or persuasive rationale.**

### Contract 1: Pre-Design Gate (Big Tasks) / Approach Pivot / Two-Strike Triage
Require the reviewer to output strictly (for **Pre-Design Gate** and **Approach Pivot**, require structured `TASK_BREAKDOWN` sliced by **vertical verifiable behaviors** — NOT technical layers, each step wired end-to-end with tests and zero orphaned code, structural Tidy First changes separated from behavior, split only where independently rejectable, highest uncertainty first; for **Two-Strike Triage**, `TASK_BREAKDOWN` may be a concise root-cause fix list):
```markdown
VERDICT: APPROVE | REVISE | REJECT
ROUTE: <one-line summary of recommended approach>
FINDINGS:
- [BLOCKING|NON-BLOCKING] <file:line or component> — <concrete risk, blind spot, or flaw>
TASK_BREAKDOWN:
- T1 | <one-sentence deliverable behavior> | Files: <exclusive file paths> | Interfaces: <Consumes/Produces signatures> | DependsOn: none | HighRiskTags: <none or matching tags> | Verify: <exact targeted test/build command>
- T2 | <one-sentence deliverable behavior> | Files: <exclusive file paths> | Interfaces: <Consumes/Produces signatures> | DependsOn: T1 | HighRiskTags: <none or matching tags> | Verify: <exact targeted test/build command>
```

### Contract 2: Delivery Gate (交付准入评审)
For **1-step tasks**, Delivery Gate reviews the single step directly (no separate `research` pass). For **multi-step tasks**, Delivery Gate runs **once** across all committed steps (`<target_branch_base>..HEAD` plus any working-tree edits/untracked files) after per-step `research` blind reviews have passed. Ensure all deliverables are saved to disk before calling:
1. Check `git -C <path> status --porcelain`.
2. Generate the complete review diff from `<target_branch_base>` (covering all committed steps since `<target_branch_base>` plus any uncommitted working-tree diff via `git -C <path> diff <target_branch_base>`), plus any machine-scan clues if the project provides a scan script.
3. If there are newly created untracked whitelisted files (`??`), include them strictly in read-only mode without mutating the git index (append `git -C <path> diff --no-index /dev/null <new_file>` into `/tmp/council-<topic>-<ts>-review.diff`, or list all new file paths explicitly in the Brief for the reviewer to read in full).
4. Require the reviewer to output strictly (if a project defines a structured review report template, require the `VERDICT`/`FINDINGS` header first followed by that template body, mapping `MUST` violations to `[BLOCKING]`):
```markdown
VERDICT: PASS | REVISE | BLOCK
FINDINGS:
- [BLOCKING|NON-BLOCKING] <file:line> — <concrete bug, rule violation, race condition, edge case, or missing requirement> | Trigger/Path: <reachable execution path>
COUNTER_ARGUMENT: <risk-awareness sanity check only if zero blocking issues found; NEVER invent speculative wrappers, defensive null-checks, or nitpicks to fill quotas>
```

---

## 5. Verification, Resolution & Round-2 Scoped Delta Verification

### Step A: Output Validation & Primary-Source Code Verification
1. **Malformed Output, Hard Blockers & Verdict Precedence**: Empty output or missing `VERDICT` header is treated as a failed call (pause and ask the user per Section 1). Deleting/skipping tests or weakening assertions to pass tests is ALWAYS `[BLOCKING]`. If the reviewer outputs `VERDICT: PASS` / `APPROVE` while also listing a verified `[BLOCKING]` finding, `[BLOCKING]` takes precedence as blocking (`BLOCK` / `REJECT`). A `VERDICT: REVISE` with **zero** verified `BLOCKING` findings passes once valid `NON-BLOCKING` improvements are adopted. Do not nitpick or suggest speculative abstractions when no defect exists.
2. Verify each raised finding against actual source code paths and test/runtime evidence to filter out false positives that lack a reachable execution path.
3. **Anti-Self-Test Rule**: A passing self-written test does **NOT** prove the reviewer is wrong — it may only prove the test doesn't check what was flagged.
4. **Bounded Plan Synthesis**: Synthesize `plan.md` within the scope of the reviewed approach (never silently inventing an unreviewed alternative architecture). If primary-source evidence contests a `BLOCKING` claim without conclusively disproving it, do **not** edit the reviewer's report and do **not** silently override it — write `response.md` with code evidence and mark **`[DISPUTED]`** for the user.

### Step B: Round-2 Scoped Delta Verification (Hard 2-Round Review Cap)
When the **Delivery Gate** uncovers verified `BLOCKING` issues, patch on top of `HEAD` (NEVER `git reset --hard`, `amend`, or `rebase` prior committed steps; **force `worker.frontier`** for non-trivial/multi-file fixes, or `edit_file` only for single-location non-High-Risk micro-fixes) and re-verify tests:
1. **Blocking-Only Trigger & Scope Lock**: Pass ONLY the prior `BLOCKING` checklist + fix delta diff + updated test results. Verify ONLY (1) prior `BLOCKING` closure and (2) any new `BLOCKING` defect directly introduced by this fix.
2. **Hard 2-Round Cap (Initial Delivery Gate + At Most 1 Delta Verification)**:
   - After **Round-2 Scoped Delta Verification**: if any open `BLOCKING` finding still remains, stop immediately without committing and escalate as `[DISPUTED]` to the user.
   - If clear on a multi-step task, commit the fix cleanly as a new top commit on the task branch.

---

## 6. Mandatory Post-Review Report (Main Chat)

1. **Model & Effort Verification**: Requested vs tool-confirmed model/effort (`模式 B`, noting any user-authorized `seat_1` substitution).
2. **Key Findings (核心结论与发现)**: Verified findings and primary-source verification results.
3. **Conflicts & Resolution (分歧与裁决)**: Final evidence-backed decision and any `[DISPUTED]` items.
4. **Synthesized Behavior Plan (Pre-Design Gate / Approach Pivot)**: Concise step table (`Step | Deliverable Behavior | Exclusive Files | Consumes/Produces | DependsOn | HighRiskTags | Tier | Verify`), writing `plan.md` and pausing **once** for user confirmation before dispatching `spec-worker`.

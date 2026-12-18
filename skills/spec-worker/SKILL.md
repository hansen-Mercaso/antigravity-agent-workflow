---
name: spec-worker
description: >-
  Delegate bounded code implementation ("Frontier Plans, Spec Engine Codes")
  and targeted Independent QA Verification to the 2-tier Spec Execution Engine
  (worker.standard / worker.frontier) and Independent QA Verifier (qa.verifier)
  resolved dynamically from the Single Source of Truth Model Matrix in global
  AGENTS.md inside an isolated git worktree using a structured Execution Spec
  (Task Packet). Supports Mode A (default built-in blind review) and Mode B
  (on-demand single-seat external Frontier Review), Gradle 8.8 targeted --tests + --rerun
  cache preservation (no --rerun-tasks), file-whitelist audits, content-level
  snapshots, and objective 2-strike escalation.
---

# Spec Execution Engine & Independent QA Verifier (Vendor-Agnostic)

Execute the **"Frontier Plans, Spec Engine Codes"** workflow across both governance modes (`模式 A` default built-in blind review, `模式 B` on-demand single-seat Opus review): the **Lead Orchestrator** (plus `consult-council` in Mode B) handles orientation, design, vertical behavior slicing, and acceptance, while the **2-tier Spec Execution Engine** (`worker.standard` / `worker.frontier`, resolved from global `~/.gemini/config/AGENTS.md`) writes code and targeted tests strictly from a structured **Execution Spec (Task Packet)**.

> **Role Isolation**:
> - `worker.standard` / `worker.frontier` are strictly for **code implementation + targeted self-testing** (NEVER participate in architecture or delivery reviews).
> - For standalone/final test verification (zero file edits + before/after content-level snapshots), use the **Independent QA Verifier** (`qa.verifier` in `AGENTS.md`).

---

## 1. Objective Delegation Boundary & Upfront Tier Routing

- **Lead Orchestrator edits directly (ONLY exception)**: Single-file, single-location micro-edits **with zero High-Risk Tags** (typos, variable rename, one-line guard/config tweak) where the file is already in context, completes in 1 `edit_file`, **AND the main checkout is NOT on `master`/`main` or dirty on another branch** (plus single-location non-High-Risk micro-fixes during review, followed by test re-verification).
- **Delegate to Spec Execution Engine (default)**: ANY task matching one or more of:
  1. Touches `>= 2` files (including 1 source file + 1 test file), hits any High-Risk Tag, OR the main checkout is on `master`/`main`;
  2. Multi-step feature work, structural refactor, or bulk unit-test generation;
  3. Any formal behavior step finalized by the Lead Orchestrator (Mode A) or Pre-Design Gate (Mode B).
- **Upfront Routing via Canonical High-Risk Tags**:
  - **High-Risk Tags**: `concurrency/locking/race conditions`, `DB transaction boundaries`, `async state-machine transitions`, `DB schema/data migrations`, `auth/permissions/security logic`, `cross-module public API signature changes`.
  - After vertical behavior slicing, if a step hits **any High-Risk Tag** → route directly upfront to **`worker.frontier`**.
  - Otherwise → route to **`worker.standard`**.
- **Unified Sizing & Project Rule Inheritance**: Non-code tasks (Q&A/docs/comments/formatting) skip dev/review gates. Code tasks follow 4-condition sizing: **Small Task** (1 step + unambiguous + verifiable with peer reference or repro test + zero High-Risk/cross-module impact) runs without user pause and skips Mode B Pre-Design Gate; **Big Task** (any condition unmet) pauses **once** after `plan.md` confirmation (and pauses if deviating mid-execution). Always inherit local repo rules/decisions (`MUST` forbidden, `SHOULD` deviations justified, legacy violations untouched).

---

## 2. Worktree, Wave DAG & Parallel Isolation Rules

1. **Always isolate in a dedicated `git worktree`**: Never run an unrestricted execution engine directly inside the user's dirty main checkout.
2. **Vertical Behavior Slicing, Per-Step Commits & Worktree Branch Strategy**:
   - Record the starting commit SHA as `<target_branch_base>` when cutting the worktree. Slice tasks by **vertical verifiable behaviors** (NOT horizontal technical layers): each step wires end-to-end with its own tests, leaves zero orphaned code, separates structural Tidy First changes from behavior changes, splits only where independently rejectable, orders highest-uncertainty steps first, and documents `Consumes/Produces` interfaces.
   - **Branch Strategy**: When starting a new task branch (e.g. from `master`), cut the worktree directly on that target task branch (removing the worktree at the end leaves all clean commits landed on the branch without touching the dirty main checkout). When continuing a branch already checked out in the main workspace, cut a temporary branch (preserving it at the end for user `ff-only` merge).
   - **Serial Steps (Default — 1 Isolated Worktree)**: Execute each step cleanly in sequence: `spec-worker implementation + self-test (TDD red→green for bugfixes) → whitelist audit against HEAD → independent verification (`qa.verifier` unless smart exemption holds) → per-step zero-context blind review against HEAD (Mode B 1-step tasks merge directly with Delivery Gate) → formal local commit for that step` (preserving clean per-step commits; NEVER squash, amend, or rebase prior steps).
   - **Parallel Orthogonal Steps (`>= 2` strictly file-orthogonal steps)**: Branch up to **3 concurrent** worktrees (strict **One Writer Per File**) from the prior step's verified commit; each completes its own blind review and formal step commit, then linearly `git cherry-pick` back onto the task/staging branch (preserving per-step commits), run **1 combined `qa.verifier`** for cross-step regression safety, and in Mode B run **1 unified full-diff Delivery Gate** (`<target_branch_base>..HEAD`). Delete all temporary worktrees/branches once landed (or preserve on pause/block).
3. **Zero Git Mutations by Engine**: The Spec Execution Engine is strictly forbidden from running `git commit`, `git push`, `git merge`, `git rebase`, or deleting worktrees. All git integration belongs exclusively to the **Lead Orchestrator**.

---

## 3. Mandatory Pre-Call Broadcast

Before spawning a worker or QA verifier, resolve the slot's concrete `model_id`, `effort`, and `CLI 驱动` from `AGENTS.md`'s **唯一模型治理矩阵** and output one concise line in the main chat:
`任务名｜<槽位> (<CLI>/<sandbox>)｜<已解析完整型号>｜<推理强度>｜实施或验真范围与原因`

---

## 4. Execution Spec (Task Packet) Contract & Targeted Test Speed Rules

Never dump raw chat logs or vague goals into the execution engine. Write a self-contained **Execution Spec (Task Packet)** to `/tmp/spec-task-<topic>-<ts>.md` (never pollute the repo root):

```markdown
# Execution Spec (Task Packet): <short title>

## 1. Objective & Acceptance Criteria
- <concrete verifiable outcome 1>
- <concrete verifiable outcome 2>

## 2. Allowed Files Whitelist (ONLY touch these paths)
- `path/to/FileA.java` (modify: <what>)
- `path/to/FileATest.java` (create/modify: <what>)

## 3. Forbidden Changes & Invariants
- Do NOT modify any file outside the whitelist above, and NEVER "clean up" legacy rule violations in existing code.
- Do NOT change public API / DB schema / unrelated modules unless explicitly listed.
- Do NOT delete/skip tests or weaken assertions to make tests pass.
- Do NOT run `git commit`, `git push`, `git merge`, `git rebase`, or remove worktrees.
- Explicit Non-Goals (不做的事): <out-of-scope abstractions/features forbidden for this step>

## 4. Approved Design, Project Rules & Contracts
- Exact class/method signatures (`Consumes/Produces`), state transitions, error handling, and edge cases.
- Applicable local project rules (`MUST`/`SHOULD`), feature invariants, and settled decisions inlined verbatim (essential because git-excluded local rule files do not exist inside isolated worktrees).
- Key existing reference files to read for local idioms: `path/to/Example.java`.
- *(Bugfixes only)* Follow TDD order: first add the failing reproduction test confirming the root cause, then fix production code until green, reporting both red and green outcomes.

## 5. Targeted Self-Test Command (NO --rerun-tasks)
- Run ONLY the targeted test class(es) directly covering this change:
  `./gradlew :services:<module>:test --tests '<TargetTest>' -x jacocoTestReport`
- NEVER pass global `--rerun-tasks` (it wipes incremental compilation and Lombok/MapStruct caches). If forcing a test task re-execution in Gradle 8.8+, place task-level `--rerun` IMMEDIATELY after the test task name (never after `-x`):
  `./gradlew :services:<module>:test --rerun --tests '<TargetTest>' -x jacocoTestReport`
- Fix compilation or test failures within the whitelist until green, or stop and report blockers clearly.

## 6. Required Output Summary
Return ONLY:
1. Modified/created files list
2. Exact test command run, exit code, and pass/fail/skip counts
3. Any blockers, assumptions, or edge cases requiring Lead Orchestrator attention
```

---

## 5. CLI Adapters (Verified Local Drivers)

Look up the target slot's `CLI 驱动` (`worker.standard` / `worker.frontier` / `qa.verifier`) in `AGENTS.md` and run the corresponding verified adapter below.

### Adapter: `codex`
- Binary: `codex` from `PATH`, fallback `/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex`. Do **not** inject `OPENAI_API_KEY`. Run alone (never chained with prep steps) and pass `BypassSandbox: true` directly on `run_command` (required for `~/.codex` and network access, avoiding wasted sandbox-failure retries).
- **Sandbox Selection**:
  - **Default (`--sandbox workspace-write`)**: Use when self-tests stay inside the worktree (e.g., static edits, Node/Python unit tests without host cache sockets).
  - **Host-Socket / Gradle Self-Test or Independent QA (`--sandbox danger-full-access`)**: Allowed **ONLY** inside an isolated `git worktree` when the engine must run macOS Gradle (`~/.gradle` + loopback socket) or local integration checks during implementation, OR when running `qa.verifier` (always paired with Step 6 content-level snapshot checks).
- **Command Template — Spec Execution (`worker.*`)**:
  ```bash
  /Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex exec \
    -C <isolated_worktree_path> \
    -m <MODEL_ID> \
    -c model_reasoning_effort="<EFFORT>" \
    --sandbox workspace-write \
    --skip-git-repo-check \
    -o /tmp/spec-worker-<topic>-<ts>-out.md \
    "You are the Spec Execution Engine. Follow ONLY /tmp/spec-task-<topic>-<ts>.md strictly. Edit ONLY whitelisted files, run the specified targeted self-test (NEVER use --rerun-tasks), and NEVER run git commit/push/merge or convene external councils."
  ```
  *(Swap `--sandbox workspace-write` to `--sandbox danger-full-access` only when macOS Gradle / host-socket self-testing is required inside the isolated worktree.)*
- **Command Template — Independent QA Verifier (`qa.verifier`)**:
  - Default `<CMD>` runs ONLY the combined targeted `--tests` classes covering all changes in this task (expand to broader suite ONLY when modifying shared foundational infrastructure without dedicated unit/IT coverage). **NEVER pass `--rerun-tasks`**; if forcing re-execution, use `<taskName> --rerun --tests '...' -x jacocoTestReport`.
  ```bash
  /Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex exec \
    -C <worktree_or_workspace_path> \
    -m <MODEL_ID> \
    -c model_reasoning_effort="<EFFORT>" \
    --sandbox danger-full-access \
    --skip-git-repo-check \
    -o /tmp/qa-verifier-<topic>-<ts>-out.md \
    "You are the Independent QA Verifier. Strictly DO NOT create, edit, or delete any source or test files, and NEVER pass --rerun-tasks. Run ONLY the exact test command(s): <CMD>. Return ONLY: exact command run, exit code, pass/fail/skip counts from XML/test output, failing test names, and concise error summary."
  ```
- **Tool-confirmed model/effort**: Read directly from `codex exec` stderr (`model:` and `reasoning effort:` lines).

---

## 6. Mandatory Post-Run Verification (Lead Orchestrator)

Immediately after the execution engine exits:
1. **Model & Effort Check**: Record requested vs tool-confirmed model/effort per CLI adapter (mark unconfirmed fields `未确认`).
2. **Deterministic Whitelist Audit (Tracked + Untracked)**: Run `git -C <worktree> status --porcelain` (covers newly created `??` files) AND `git -C <worktree> diff --name-only`.
   - If ANY file outside the Execution Spec whitelist was created, modified, or deleted → alert immediately and revert out-of-scope edits (`git checkout` / remove stray untracked files) before proceeding.
3. **Diff Review & Strict Smart No-Duplicate Re-Test**: Inspect the complete diff (including any newly created whitelisted files).
   - **Strict Exemption Conditions (ALL must hold)**: Only skip invoking `qa.verifier` when:
     1. In single-worktree execution, the Spec Execution Engine's final run already executed the **complete set of affected `--tests` classes required for this change**;
     2. The Lead Orchestrator verified the **raw test report, exit code (`0`), `executed_tests > 0` (preventing false-green 0-test runs from mistyped filters), and zero unexpected `skipped` counts**; AND
     3. The **code, test files, dependencies, and config** at test time are **100% identical** to the final delivery snapshot.
   - **Immediate Invalidation**: Multi-subtask/multi-worktree integration where earlier subtasks' tests were not re-run together, any post-run patch or whitelist revert, or any test/dependency/config change immediately invalidates the exemption — run `qa.verifier` **once** with the combined targeted `--tests` list (with before/after content-level snapshots) on the final integrated snapshot.
   - Then proceed to **Two-Stage Blind Review (Max 2 Review Rounds per Gate)**:
     - **Per-Step Blind Review**: For Mode A (all tasks) and Mode B multi-step tasks, spawn a fresh zero-context read-only `research(inherit)` subagent to blind-review the `HEAD` diff (plus any machine-scan clues and project rules). On verified `MUST`/`BLOCKING` issues, escalate directly to `worker.frontier` for 1 fix + re-verify + 2nd review (still failing or disputed false positive → stop without commit, preserve worktree, write `response.md` / `[DISPUTED]`). Once clear, commit that step cleanly.
     - **External Delivery Gate (Mode B)**: For 1-step tasks, run `consult-council` Delivery Gate **directly instead of** the `research` subagent (zero duplicate reviews); for multi-step tasks, run **1 unified `consult-council` Delivery Gate** across `<target_branch_base>..HEAD` after all steps commit (any fix commits on top of `HEAD` via `worker.frontier`, never amending/rebasing prior steps).
4. **Content-Level Deterministic Snapshot Command (`qa.verifier` & Delivery Lock)**:
   Never rely solely on `git status` or `git diff --stat`. Before and after running `qa.verifier` (and before final target-branch landing), capture and compare this content-level fingerprint:
   ```bash
   git -C <path> rev-parse HEAD
   git -C <path> status --porcelain --untracked-files=all
   git -C <path> diff --binary | shasum -a 256
   git -C <path> diff --cached --binary | shasum -a 256
   git -C <path> ls-files --others --exclude-standard -z | xargs -0 shasum -a 256 2>/dev/null || true
   ```

---

## 7. Implementation-Phase 2-Strike Escalation Protocol & Final Circuit Breaker

Count implementation-phase failures **per worker run** on the same subtask (**at most +1 per run**; a pure CLI crash/timeout/empty output with zero code edits is a tool error — retry once or treat CLI as unavailable):
1. Worker run exits with failing build/tests (including modifying code without executing the required self-test); OR
2. Post-run whitelist audit catches out-of-scope edits requiring revert (if both 1 and 2 occur in the same run, count +1 total).

When `worker.standard` reaches **2 implementation failures** on the same subtask:
1. **Hard Stop & Clean Subtask Baseline**: Do **NOT** attempt a 3rd blind run and do **NOT** `resume` a poisoned/derailed session. Reset ONLY the current subtask's dirty changes back to the prior verified checkpoint (`git -C <worktree> reset --hard`) AND remove any stray untracked files created by the failed attempt (preserving prior verified subtasks and required ignored artifacts).
2. **Root-Cause Diagnosis & Unconditional Escalation to `worker.frontier`**:
   - **Mode A (Default)**: The **Lead Orchestrator** directly inspects the error logs and failed diff to diagnose the root cause and revise the Execution Spec (zero external council calls).
   - **Mode B**: Convene `council.seat_2` (`consult-council` Two-Strike Triage) to diagnose and revise the Execution Spec.
   - **Unconditionally escalate** that subtask node to **`worker.frontier`** for **1 clean fresh** run in the same isolated worktree (escalate to the **Lead Orchestrator** directly only if the execution engine is unavailable/rate-limited).
3. **Final Circuit Breaker**: If the `worker.frontier` attempt (or the Lead Orchestrator fallback coding attempt) still fails to satisfy acceptance criteria, **pause the subtask, preserve the worktree state**, and escalate to the user with root cause and concrete options. Strictly forbid infinite restarts, repeated escalations, or splitting the task to reset the failure counter.
4. **QA Verifier Unavailable Fallback**: If the CLI backing `qa.verifier` is unavailable or rate-limited, explicitly broadcast the reason in the main chat and allow the Lead Orchestrator to run the required targeted test command(s) directly inside the target worktree (verifying exit code `0`, `executed_tests > 0`, and zero unexpected `skipped`, and marking the delivery report `qa.verifier 不可用，主 Agent 降级直跑`).

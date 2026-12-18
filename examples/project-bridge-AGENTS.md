# Local Quality Loop × Global Dual-Mode Governance Bridge (Template)

> Example project-level `AGENTS.md` showing how to bridge a repository's local rule-base (`docs/ai-quality/`) and `.claude/skills/` into the global dual-mode governance workflow. Typically listed in `.git/info/exclude` if kept local.
> Scope: `services/<your-service>/**` code changes and explicit review/rule-maintenance commands.

## 1. Auto-Mount & Workspace Protection
- Code changes under `services/<your-service>/**` automatically follow `.claude/skills/<service>-dev/SKILL.md`; standalone branch reviews follow `.claude/skills/<service>-review/SKILL.md` (base defaults to `git merge-base HEAD origin/master`).
- Before starting, record pre-existing dirty files under the service to `<main_repo>/docs/ai-quality/reports/<yyyyMMdd>-<short-name>/baseline-dirty.txt` (stop and ask the user if any planned file collides).
- **Worktree branch strategy**: When creating a new task branch from `master` (e.g., `<TICKET>-<short-name>` or `feat/<ticket>-<short-name>`), create the worktree directly on that target branch, commit each verified step cleanly (`<feat|fix|refactor|test>(<scope>): <summary> (<TICKET>)`), and remove the worktree upon completion. When continuing a branch already checked out in the main workspace, cut a temporary branch and hand off `ff-only` merge commands without touching the main checkout.
- Persist all plans, review reports, and candidate rules under `<main_repo>/docs/ai-quality/` so artifacts survive worktree cleanup.

## 2. Rule-Base Injection (Isolated Worktree Support)
- **Big-Task Pre-Design Gate (Mode B)**: Attach `docs/ai-quality/rules/README.md`, applicable rule cards, `feature-invariants/`, and `decisions/` to the zero-anchoring Brief (reviewers must obey `MUST` rules and settled decisions). Converge into `plan.md` and pause once for user approval.
- **`spec-worker` Execution Spec (`/tmp/spec-task-*.md`)**: Inline applicable `R-xxx` rules, feature invariants, explicit non-goals, and "do not touch legacy violations" directly into the Task Packet. For bugfixes, enforce TDD red→green ordering and report both runs.

## 3. Two-Stage Blind Review & Read-Only Sandbox Adaptation (Max 2 Rounds)
- **Pre-run machine scan**: Before each review, run `(cd <target_root> && bash <main_repo>/.claude/skills/<service>-review/scripts/scan-diff.sh <base> <baseline-dirty.txt>)` and export the full diff (including new files) to `/tmp/`.
- **Per-step blind review (Mode A all tasks + Mode B multi-step tasks steps 1..N)**: Spawn a fresh zero-context read-only `research(inherit)` subagent following `.claude/skills/<service>-review/references/reviewer-prompt.md` (no dev rationale attached); save its returned report verbatim to `review-step<N>.md`. Escalate real `MUST` violations to `worker.frontier` for 1 fix + re-review (`review-step<N>-2.md`); if still failing or disputed false positive (write `response.md` without editing the report), stop without committing and mark `[DISPUTED]`.
- **External single-seat Delivery Gate (Mode B)**:
  - **1-step tasks**: Run `consult-council` (`council.seat_2`) Delivery Gate directly (`review-step1.md`, no duplicate `research` pass).
  - **Multi-step tasks**: After all steps commit, run 1 unified `consult-council` Delivery Gate across `<target_branch_base>..HEAD` (`review-final.md`). Any fix commits on top of `HEAD` via `worker.frontier` (never `amend`/`rebase` prior steps).

## 4. Rule Evolution & Minimal Delivery Output
- Record user corrections during development as candidate rules under `<main_repo>/docs/ai-quality/candidates/from-dev-<yyyyMMdd>.md` (never mutate `rules/`, `feature-invariants/`, or `decisions/` directly without user approval).
- At delivery, output only: task sizing, per-step commits, review verdicts and report/`response.md` paths, high-risk items requiring human inspection, skipped/unrun tests, candidate rule count, and a 1-line mode + worktree status summary.

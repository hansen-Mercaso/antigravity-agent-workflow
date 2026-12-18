# Antigravity Agent Workflow

> **Frontier Plans, Spec Engine Codes** — A dual-mode, multi-model coding governance workflow for [Google Antigravity](https://antigravity.google/) featuring isolated `git worktree` execution, strict file-whitelist auditing, zero-context blind code review, independent QA verification with SHA256 content snapshots, and an async sidecar compliance observer.
>
> **Antigravity 双模式多模型研发治理工作流** — 主代理负责摸底、定方案与纵向行为拆步，规格实施引擎在独立 `git worktree` 内按白名单编码与精准自测，搭配独立质量验真（内容级 SHA256 快照）、双模式盲审（默认内置零上下文盲审 / 按需外部单席只读评审）与后台旁路合规巡检 Hook。

---

## Architecture / 工作流架构

```mermaid
flowchart TD
    U["User Request"] --> LO["Lead Orchestrator (Main Agent)\nOrientation · Rules · Vertical Behavior Slicing"]
    LO --> SIZE{"Task Sizing"}
    SIZE -->|Small Task| SPEC["Write Execution Spec\n(Whitelist · Contracts · Targeted Tests)"]
    SIZE -->|Big Task| MODE{"Active Mode?"}
    MODE -->|Mode A Default| PLAN["Write plan.md\nPause Once for User Approval"]
    MODE -->|Mode B On-Demand| PDG["External Single-Seat\nPre-Design Gate (Read-Only)"] --> PLAN
    PLAN --> SPEC

    SPEC --> WT["Isolated git worktree\nSpec Execution Engine (Codex)"]
    WT --> ROUTE{"High-Risk Tag?"}
    ROUTE -->|No| WS["worker.standard"]
    ROUTE -->|Yes| WF["worker.frontier"]
    WS -->|2-Strike Failure\nHard Reset + Triage| WF

    WS --> AUDIT["Whitelist Audit + Diff Check"]
    WF --> AUDIT
    AUDIT --> QA["Independent QA Verifier\nTargeted --tests + SHA256 Snapshot"]
    QA --> REV{"Blind Review (Max 2 Rounds)"}
    REV -->|Mode A / Per-Step| SUB["Zero-Context Read-Only Subagent"]
    REV -->|Mode B Delivery Gate| EXT["External Single-Seat Review\n(Full-Diff / Scoped Delta)"]
    SUB -->|Pass| COMMIT["Formal Local Commit\n& Worktree Cleanup"]
    EXT -->|Pass| COMMIT

    HOOK["Async Sidecar Observer\n(hooks.json · Pre/Post/Stop)"] -.->|Read-Only Digest\nUser-Only Alerts| U
```

---

## Core Design Principles / 核心特性

1. **Frontier Plans, Spec Engine Codes（规划与施工分离）**
   - Lead Orchestrator handles codebase research, architecture planning, vertical behavior slicing (not horizontal layer slicing), and acceptance.
   - Code implementation is delegated to a 2-tier Spec Execution Engine (`worker.standard` / `worker.frontier`) via self-contained Execution Specs (`/tmp/spec-task-*.md`) inside isolated `git worktree`s.
2. **Dual-Mode Governance（双模式随时切换）**
   - **`模式 A`（Default / 极速研发）**：Zero external council calls; Lead Orchestrator plans & diagnoses, and a fresh zero-context read-only subagent performs blind review after every step.
   - **`模式 B`（On-Demand / 外部单席只读评审）**：Triggered by saying `模式 B` / `单席评审` / `Opus 评审`; adds zero-anchoring Pre-Design Gate (big tasks) and Delivery Gate via an external read-only reviewer (`council.seat_2`), strictly enforcing Author-Reviewer Separation.
3. **2-Strike Escalation & Circuit Breaker（客观双败硬升档与熔断）**
   - Per-run failure counting (test/build failure or whitelist violation).
   - At 2 failures on `worker.standard`, hard-reset the subtask baseline, diagnose root cause, revise the spec, and unconditionally escalate to `worker.frontier`. If `worker.frontier` still fails, trigger final circuit breaker and preserve worktree state for the user.
4. **Independent QA Verifier（独立质量验真与精准测试）**
   - Targeted `--tests` execution (forbidding Gradle global `--rerun-tasks` to preserve incremental compilation & annotation processor caches).
   - Before/after content-level SHA256 snapshots guarantee the QA verifier never mutates source or test files.
5. **Async Sidecar Observer（旁路合规巡检员）**
   - Lightweight local hook (`hooks.json` + `heads_up_observer.py`) that stays `< 20ms` on the hook path, spawns a detached read-only background observer on `transcript.jsonl`, and surfaces high-signal `Heads up` / `You should know` cards strictly to the user without polluting the main agent context.

---

## Repository Structure / 目录结构

| Repo Path | Local Target Path | Purpose |
| :--- | :--- | :--- |
| `config/AGENTS.md` | `~/.gemini/config/AGENTS.md` | Global governance rules, dual-mode switch, and Single Source of Truth Model Matrix |
| `config/hooks.json` | `~/.gemini/config/hooks.json` | Lifecycle hook registration (`PreInvocation`, `PostInvocation`, `Stop`) for `heads-up-observer` |
| `skills/spec-worker/SKILL.md` | `~/.gemini/config/skills/spec-worker/SKILL.md` | Spec Execution Engine (`worker.*`) & Independent QA Verifier (`qa.verifier`) SOP |
| `skills/consult-council/SKILL.md` | `~/.gemini/config/skills/consult-council/SKILL.md` | Mode B on-demand external single-seat read-only review SOP |
| `skills/heads-up-observer/scripts/heads_up_observer.py` | `~/.gemini/config/skills/heads-up-observer/scripts/heads_up_observer.py` | Detached async sidecar observer script |
| `examples/project-bridge-AGENTS.md` | `<your-repo>/AGENTS.md` *(optional)* | Sanitized example showing how to bridge a repo's local rule-base / `.claude/skills` into this workflow |

---

## Quick Start & Restore / 快速安装与还原

### Prerequisites
- [Google Antigravity](https://antigravity.google/)
- Local `codex` CLI (for `worker.standard`, `worker.frontier`, `qa.verifier`, and `sidecar.observer`)
- *(Optional, Mode B only)* `claude-remote` CLI (`cri-claude`) or `agy` CLI for external read-only review
- Python 3 (for `heads_up_observer.py`)

### Install / Restore to `~/.gemini/config/`

```bash
git clone https://github.com/hansen-Mercaso/antigravity-agent-workflow.git
cd antigravity-agent-workflow

mkdir -p ~/.gemini/config/skills/spec-worker \
         ~/.gemini/config/skills/consult-council \
         ~/.gemini/config/skills/heads-up-observer/scripts

cp config/AGENTS.md ~/.gemini/config/AGENTS.md
cp config/hooks.json ~/.gemini/config/hooks.json
cp skills/spec-worker/SKILL.md ~/.gemini/config/skills/spec-worker/SKILL.md
cp skills/consult-council/SKILL.md ~/.gemini/config/skills/consult-council/SKILL.md
cp skills/heads-up-observer/scripts/heads_up_observer.py ~/.gemini/config/skills/heads-up-observer/scripts/heads_up_observer.py
```

Restart or start a new Antigravity conversation to activate the rules, skills, and hooks.

---

## Customization / 自定义模型矩阵与口令

All model IDs, reasoning efforts, and CLI drivers are centrally managed in the **唯一模型治理矩阵** table inside `config/AGENTS.md` (Single Source of Truth):

- Update `worker.standard`, `worker.frontier`, `qa.verifier`, `council.seat_2`, `council.seat_1`, and `sidecar.observer` in one place — all skills and the observer script resolve models dynamically from `AGENTS.md`.
- **Mode switching commands in chat**:
  - Default: `模式 A` (fast mode, built-in zero-context blind review)
  - Enable external single-seat review: `模式 B` / `单席评审` / `Opus 评审`
  - Fall back mid-task if rate-limited: `切模式 A`

---

## License

[MIT](./LICENSE)

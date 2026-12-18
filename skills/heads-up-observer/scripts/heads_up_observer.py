#!/usr/bin/env python3
"""Async sidecar Heads-up / You-should-know observer for Antigravity hooks.

Invoked by ~/.gemini/config/hooks.json on PreInvocation, PostInvocation, and Stop.
- Hook handler path stays strictly local (< 20ms) and NEVER blocks waiting for an LLM.
- Background worker runs completely detached (start_new_session, stdio -> DEVNULL)
  and invokes local Codex CLI (gpt-6.2-sol, medium, --sandbox read-only) on a compact
  digest of transcript.jsonl.
- Surfaces alerts strictly to the user via metadata.user_markdown with systemMessage=""
  so the main agent context is never polluted.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

# Cadence & throttling (aligned with Claude Code's cc-plugin-you-should-know@builtin)
STEP_INTERVAL = 6          # Fire on every 6th main-agent PLANNER_RESPONSE (6, 12, 18, ...)
STOP_MIN_RESIDUAL = 3      # On Stop, scan residual tail if >= 3 new main steps since last check
COOLDOWN_SECONDS = 30.0    # Minimum wall-clock gap between background spawns per conversation
STALE_LOCK_SECONDS = 180.0 # Reclaim worker lock if older than 3 minutes
CODEX_TIMEOUT_SECONDS = 95

STATE_ROOT = Path("/tmp/agy-heads-up")
CODEX_FALLBACK = "/Applications/ChatGPT.app/Contents/Resources/codex-cli/CodexCLI.app/Contents/MacOS/codex"
AGENTS_MD_PATH = Path.home() / ".gemini/config/AGENTS.md"


def _resolve_observer_slot(
    default_model: str = "gpt-6.2-sol",
    default_effort: str = "medium",
) -> tuple[str, str]:
    """Resolve sidecar.observer (model_id, effort) from global AGENTS.md Model Matrix."""
    try:
        for line in AGENTS_MD_PATH.read_text(encoding="utf-8").splitlines():
            if "`sidecar.observer`" in line and "|" in line:
                cols = [c.strip().strip("`") for c in line.strip().strip("|").split("|")]
                if len(cols) >= 3 and cols[0] == "sidecar.observer" and cols[1]:
                    return cols[1], (cols[2] or default_effort)
    except OSError:
        pass
    return default_model, default_effort


OBSERVER_MODEL, OBSERVER_EFFORT = _resolve_observer_slot()


def _emit(obj: dict[str, Any]) -> None:
    sys.stdout.write(json.dumps(obj, ensure_ascii=False))
    sys.stdout.flush()


def _safe_conv_id(conv_id: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]", "_", conv_id)[:120] or "unknown"


def _state_dir(conv_id: str) -> Path:
    d = STATE_ROOT / _safe_conv_id(conv_id)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _read_json(path: Path, default: Any) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return default


def _atomic_write_json(path: Path, data: Any) -> None:
    tmp = path.with_suffix(path.suffix + f".{os.getpid()}.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def _worker_running(sdir: Path) -> bool:
    lock_path = sdir / "worker.lock"
    if not lock_path.exists():
        return False
    lock = _read_json(lock_path, {})
    pid = int(lock.get("pid", 0) or 0)
    started = float(lock.get("started_at", 0) or 0)
    if (time.time() - started) > STALE_LOCK_SECONDS or not _pid_alive(pid):
        try:
            lock_path.unlink(missing_ok=True)
        except OSError:
            pass
        return False
    return True


def _count_planner_steps(transcript_path: Path) -> int:
    """Count completed main-agent PLANNER_RESPONSE lines in transcript.jsonl."""
    count = 0
    try:
        with transcript_path.open("r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if '"PLANNER_RESPONSE"' in line:
                    count += 1
    except OSError:
        return 0
    return count


def _render_user_markdown(note: dict[str, Any]) -> str:
    tag = note.get("tag", "Heads up").strip()
    if tag not in ("Heads up", "You should know"):
        tag = "Heads up"
    title = note.get("title", "").strip()
    body = note.get("body", "").strip()
    body_lines = "\n".join(f"> {ln}" if ln.strip() else ">" for ln in body.splitlines())
    return (
        f"> **✦ {tag} · {title}**\n"
        f">\n"
        f"{body_lines}\n"
        f">\n"
        f"> <sub>旁路合规巡检员（`{OBSERVER_MODEL}` · `{OBSERVER_EFFORT}` · 仅对你可见，未注入主对话）</sub>"
    )


def _pop_pending_note(sdir: Path) -> dict[str, Any] | None:
    pending_path = sdir / "pending.json"
    if not pending_path.exists():
        return None
    note = _read_json(pending_path, None)
    try:
        pending_path.unlink(missing_ok=True)
    except OSError:
        pass
    if not isinstance(note, dict) or not note.get("title") or not note.get("body"):
        return None
    return note


def _spawn_worker(
    sdir: Path,
    conv_id: str,
    transcript_path: Path,
    from_planner_idx: int,
    to_planner_idx: int,
) -> None:
    env = os.environ.copy()
    env["AGY_HEADS_UP_DISABLE"] = "1"
    cmd = [
        sys.executable,
        str(Path(__file__).resolve()),
        "--worker",
        str(sdir),
        conv_id,
        str(transcript_path),
        str(from_planner_idx),
        str(to_planner_idx),
    ]
    subprocess.Popen(
        cmd,
        cwd="/tmp",
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        close_fds=True,
        start_new_session=True,
    )


def _should_skip_session(payload: dict[str, Any]) -> bool:
    if os.environ.get("AGY_HEADS_UP_DISABLE") == "1":
        return True
    tpath = str(payload.get("transcriptPath") or "")
    if not tpath:
        return True
    # Skip headless CLI sessions (e.g., consult-council agy -p calls)
    if "/antigravity-cli/" in tpath.replace("\\", "/"):
        return True
    return False


def handle_hook() -> None:
    raw = sys.stdin.read()
    try:
        payload = json.loads(raw) if raw.strip() else {}
    except Exception:
        payload = {}

    event = str(payload.get("hookEventName") or "")

    def _noop() -> None:
        if event == "Stop":
            _emit({"decision": "allow"})
        else:
            _emit({})

    if _should_skip_session(payload):
        _noop()
        return

    conv_id = str(payload.get("conversationId") or "")
    transcript_path = Path(str(payload.get("transcriptPath") or ""))
    if not conv_id or not transcript_path.is_file():
        _noop()
        return

    sdir = _state_dir(conv_id)

    # 1. PreInvocation: deliver any ready user-only Heads-up card (0ms)
    if event == "PreInvocation":
        note = _pop_pending_note(sdir)
        if note:
            _emit(
                {
                    "injectSteps": [
                        {
                            "systemMessage": {
                                "systemMessage": "",
                                "metadata": {
                                    "user_markdown": _render_user_markdown(note)
                                },
                            }
                        }
                    ]
                }
            )
            return
        _emit({})
        return

    # 2. PostInvocation: deliver ready card if any, AND maybe spawn async observer
    if event == "PostInvocation":
        out: dict[str, Any] = {}
        note = _pop_pending_note(sdir)
        if note:
            out["injectSteps"] = [
                {
                    "systemMessage": {
                        "systemMessage": "",
                        "metadata": {
                            "user_markdown": _render_user_markdown(note)
                        },
                    }
                }
            ]

        state_path = sdir / "state.json"
        state = _read_json(
            state_path,
            {"last_checked_step": 0, "last_spawn_ts": 0.0, "seen_hashes": [], "recent_topics": []},
        )
        total_steps = _count_planner_steps(transcript_path)
        last_checked = int(state.get("last_checked_step", 0) or 0)
        last_spawn = float(state.get("last_spawn_ts", 0.0) or 0.0)
        now = time.time()

        pending_exists = (sdir / "pending.json").exists()
        if (
            total_steps >= STEP_INTERVAL
            and (total_steps - last_checked) >= STEP_INTERVAL
            and (now - last_spawn) >= COOLDOWN_SECONDS
            and not pending_exists
            and not _worker_running(sdir)
        ):
            state["last_checked_step"] = total_steps
            state["last_spawn_ts"] = now
            _atomic_write_json(state_path, state)
            _spawn_worker(sdir, conv_id, transcript_path, last_checked, total_steps)

        _emit(out)
        return

    # 3. Stop: never block stop; optionally trigger background tail scan for next turn
    if event == "Stop":
        state_path = sdir / "state.json"
        state = _read_json(
            state_path,
            {"last_checked_step": 0, "last_spawn_ts": 0.0, "seen_hashes": [], "recent_topics": []},
        )
        total_steps = _count_planner_steps(transcript_path)
        last_checked = int(state.get("last_checked_step", 0) or 0)
        last_spawn = float(state.get("last_spawn_ts", 0.0) or 0.0)
        now = time.time()
        pending_exists = (sdir / "pending.json").exists()

        if (
            total_steps >= STEP_INTERVAL
            and (total_steps - last_checked) >= STOP_MIN_RESIDUAL
            and (now - last_spawn) >= COOLDOWN_SECONDS
            and not pending_exists
            and not _worker_running(sdir)
        ):
            state["last_checked_step"] = total_steps
            state["last_spawn_ts"] = now
            _atomic_write_json(state_path, state)
            _spawn_worker(sdir, conv_id, transcript_path, last_checked, total_steps)

        _emit({"decision": "allow"})
        return

    _noop()


# ---------------------------------------------------------------------------
# Detached background worker
# ---------------------------------------------------------------------------

def _clean_user_text(text: str) -> str:
    text = re.sub(r"<ADDITIONAL_METADATA>.*?</ADDITIONAL_METADATA>", "", text, flags=re.S)
    text = re.sub(r"<USER_SETTINGS_CHANGE>.*?</USER_SETTINGS_CHANGE>", "", text, flags=re.S)
    text = re.sub(r"</?USER_REQUEST>", "", text)
    return text.strip()


def _truncate(text: str, limit: int) -> str:
    text = text.strip()
    if len(text) <= limit:
        return text
    return text[:limit] + "... [truncated]"


def _build_digest(transcript_path: Path, from_planner_idx: int) -> str:
    """Build a compact, high-signal digest of user anchors + recent agent trajectory."""
    user_anchors: list[str] = []
    recent_events: list[str] = []
    planner_seen = 0
    window_start = max(1, from_planner_idx - 1)  # keep 2 prior planner steps for continuity

    with transcript_path.open("r", encoding="utf-8", errors="replace") as f:
        for raw_line in f:
            raw_line = raw_line.strip()
            if not raw_line:
                continue
            try:
                rec = json.loads(raw_line)
            except Exception:
                continue

            rtype = rec.get("type", "")
            source = rec.get("source", "")
            step_idx = rec.get("step_index", "?")

            if rtype == "USER_INPUT" and source == "USER_EXPLICIT":
                cleaned = _clean_user_text(str(rec.get("content") or ""))
                if cleaned:
                    user_anchors.append(f"[step {step_idx}] USER: {_truncate(cleaned, 700)}")
                continue

            if rtype == "PLANNER_RESPONSE":
                planner_seen += 1
                if planner_seen < window_start:
                    continue
                parts = [f"[step {step_idx} | planner #{planner_seen}]"]
                thinking = str(rec.get("thinking") or "").strip()
                if thinking:
                    parts.append(f"thinking: {_truncate(thinking, 320)}")
                tool_calls = rec.get("tool_calls") or []
                if tool_calls:
                    tc_strs = []
                    for tc in tool_calls[:6]:
                        name = tc.get("name", "?")
                        args = tc.get("args", {})
                        tc_strs.append(f"{name}({_truncate(json.dumps(args, ensure_ascii=False), 160)})")
                    parts.append("tools: " + "; ".join(tc_strs))
                resp = str(rec.get("response") or rec.get("content") or "").strip()
                if resp:
                    parts.append(f"reply: {_truncate(resp, 500)}")
                recent_events.append("\n".join(parts))
                continue

            if planner_seen >= window_start and rtype == "GENERIC":
                status = rec.get("status", "")
                err = str(rec.get("error") or "").strip()
                content = str(rec.get("content") or "").strip()
                if status == "ERROR" or err:
                    recent_events.append(
                        f"[step {step_idx}] TOOL_ERROR: {_truncate(err or content, 360)}"
                    )
                elif content:
                    recent_events.append(
                        f"[step {step_idx}] TOOL_OUT: {_truncate(content, 200)}"
                    )

    # Bound total digest size to ~14,000 chars
    anchors_block = "\n\n".join(user_anchors[-12:])
    events_block = "\n\n".join(recent_events[-28:])
    digest = (
        "## USER EXPLICIT MESSAGES (Ground-Truth Constraints & Intent)\n"
        f"{_truncate(anchors_block, 5500)}\n\n"
        f"## RECENT AGENT ACTIVITY (from planner step #{window_start} onward)\n"
        f"{_truncate(events_block, 8500)}\n"
    )
    return digest


def _resolve_codex() -> str | None:
    found = shutil.which("codex")
    if found:
        return found
    if Path(CODEX_FALLBACK).is_file():
        return CODEX_FALLBACK
    return None


def _parse_observer_output(text: str) -> dict[str, str] | None:
    stripped = text.strip()
    if not stripped or stripped.upper().startswith("NONE") or re.search(r"^\s*VERDICT\s*:\s*NONE\b", stripped, re.I | re.M):
        return None

    tag_m = re.search(r"^\s*TAG\s*:\s*(Heads up|You should know)\s*$", stripped, re.I | re.M)
    title_m = re.search(r"^\s*TITLE\s*:\s*(.+?)\s*$", stripped, re.I | re.M)
    body_m = re.search(r"^\s*BODY\s*:\s*(.+)", stripped, re.I | re.M | re.S)
    if not tag_m or not title_m or not body_m:
        return None

    tag_raw = tag_m.group(1).strip().lower()
    tag = "Heads up" if tag_raw == "heads up" else "You should know"
    title = title_m.group(1).strip().strip("`*\"'")
    body = body_m.group(1).strip()
    if not title or not body or title.upper() == "NONE":
        return None
    return {"tag": tag, "title": title[:80], "body": body[:900]}


def run_worker(sdir: Path, conv_id: str, transcript_path: Path, from_planner_idx: int, to_planner_idx: int) -> None:
    lock_path = sdir / "worker.lock"
    log_path = sdir / "worker.log"
    t0 = time.time()

    def _log(msg: str) -> None:
        try:
            with log_path.open("a", encoding="utf-8") as lf:
                lf.write(f"[{time.strftime('%Y-%m-%d %H:%M:%S')}] {msg}\n")
        except OSError:
            pass

    _atomic_write_json(lock_path, {"pid": os.getpid(), "started_at": t0})
    try:
        codex_bin = _resolve_codex()
        if not codex_bin:
            _log("ERROR: codex binary not found")
            return

        state_path = sdir / "state.json"
        state = _read_json(
            state_path,
            {"last_checked_step": to_planner_idx, "last_spawn_ts": t0, "seen_hashes": [], "recent_topics": []},
        )
        recent_topics = list(state.get("recent_topics") or [])[-8:]
        seen_hashes = set(state.get("seen_hashes") or [])

        digest = _build_digest(transcript_path, from_planner_idx)
        brief_path = sdir / "observer-brief.md"
        out_path = sdir / "observer-out.txt"

        already_block = "\n".join(f"- {t}" for t in recent_topics) if recent_topics else "(none)"
        prompt = f"""You are a silent background observer watching a coding-agent session (inspired by Claude Code's "You should know / Heads up" observer).

STRICT RULES:
1. Do NOT run any shell commands, do NOT inspect external files, do NOT edit anything. Analyze ONLY the transcript digest below.
2. Most of the time there is NOTHING worth interrupting the human for. If nothing rises to a high-signal interruption, output literally one word:
NONE
3. Choose AT MOST ONE topic only if it genuinely warrants interrupting the human's attention:
   - TAG: Heads up — immediate session-specific risk:
     * The agent missed or violated an explicit user constraint;
     * The agent treated a casual user example as a hard final requirement;
     * The agent quietly made an unstated/unapproved architectural or business tradeoff;
     * An anomalous tool result or unverified assumption is being glossed over.
   - TAG: You should know — a high-value underlying system/architecture/design mechanism the user likely hasn't noticed yet and that materially improves their understanding of what is being built.
4. NEVER repeat or paraphrase any topic already surfaced below:
{already_block}
5. Keep output concise, direct, and in Chinese.

REQUIRED OUTPUT FORMAT (either NONE, or exact 3 fields below with no markdown fence):
TAG: Heads up | You should know
TITLE: <concise Chinese title, <= 20 chars>
BODY: <2-4 concise Chinese sentences citing the concrete step/constraint/tradeoff>

---
{digest}
"""
        brief_path.write_text(prompt, encoding="utf-8")
        out_path.unlink(missing_ok=True)

        cmd = [codex_bin, "exec", "-m", OBSERVER_MODEL]
        if OBSERVER_EFFORT and OBSERVER_EFFORT != "-":
            cmd.extend(["-c", f'model_reasoning_effort="{OBSERVER_EFFORT}"'])
        cmd.extend([
            "--sandbox",
            "read-only",
            "--skip-git-repo-check",
            "-o",
            str(out_path),
            f"Read {brief_path} and follow its instructions strictly. Do not run commands or read other files.",
        ])
        proc = subprocess.run(
            cmd,
            cwd="/tmp",
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=CODEX_TIMEOUT_SECONDS,
        )
        elapsed = time.time() - t0
        if proc.returncode != 0 or not out_path.is_file():
            _log(f"codex failed rc={proc.returncode} elapsed={elapsed:.1f}s stderr={_truncate(proc.stderr, 300)}")
            return

        raw_out = out_path.read_text(encoding="utf-8", errors="replace")
        parsed = _parse_observer_output(raw_out)
        if not parsed:
            _log(f"step {from_planner_idx}->{to_planner_idx} verdict=NONE elapsed={elapsed:.1f}s")
            return

        norm_key = re.sub(r"\s+", "", f"{parsed['tag']}:{parsed['title']}".lower())
        h = hashlib.sha256(norm_key.encode("utf-8")).hexdigest()[:16]
        if h in seen_hashes:
            _log(f"dedup skipped title={parsed['title']!r} elapsed={elapsed:.1f}s")
            return

        seen_hashes.add(h)
        recent_topics.append(f"[{parsed['tag']}] {parsed['title']}")
        state["seen_hashes"] = list(seen_hashes)[-50:]
        state["recent_topics"] = recent_topics[-12:]
        _atomic_write_json(state_path, state)

        parsed["hash"] = h
        parsed["created_at"] = time.time()
        _atomic_write_json(sdir / "pending.json", parsed)
        _log(f"step {from_planner_idx}->{to_planner_idx} surfaced [{parsed['tag']}] {parsed['title']} elapsed={elapsed:.1f}s")
    except subprocess.TimeoutExpired:
        _log(f"codex timeout after {CODEX_TIMEOUT_SECONDS}s")
    except Exception as exc:
        _log(f"worker exception: {exc!r}")
    finally:
        try:
            lock_path.unlink(missing_ok=True)
        except OSError:
            pass


def main() -> None:
    if len(sys.argv) >= 7 and sys.argv[1] == "--worker":
        run_worker(
            Path(sys.argv[2]),
            sys.argv[3],
            Path(sys.argv[4]),
            int(sys.argv[5]),
            int(sys.argv[6]),
        )
        return
    handle_hook()


if __name__ == "__main__":
    main()

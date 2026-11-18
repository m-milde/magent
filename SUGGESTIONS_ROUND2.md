# mAgent — Review Round 2: Remaining Gaps

> Review date: 2026-11-17. Follow-up to `SUGGESTIONS.md`, after its fixes were applied.
> **Status pass:** 2026-11-17 (evening) — code re-read against this doc; see [Verified status](#verified-status-2026-11-17) below.
> Scope: safety layer, file/shell/git tools, main loop, session code, config. Interface code, web-smoke code and the project analyzer were only partly read. mAgent was not run against a live LM Studio.
> This is an AI-generated review — a developer should verify findings before acting on them or using them in a client-facing or release decision.

---

## Verified status (2026-11-17)

### Overstated or stale in the original Round 2 text

| Claim in review | Reality in code now |
|-----------------|---------------------|
| Web-smoke **reuses the verify gate retry counter** | Counters were already separate (`web_smoke_gate_retries` vs `verify_gate_retries`). They briefly shared only the **max** constant `VERIFY_GATE_MAX_RETRIES`; that is split to `WEB_SMOKE_GATE_MAX_RETRIES`. |
| Work-claim and target-file gates **share one counter** | Was true; now `target_file_gate_retries` is separate from `work_claim_retries` (same `MAX_WORK_CLAIM_RETRIES` limit per gate). |
| `git_commit` runs **`git add -A`** | **Overstated** — `tools/git.py` stages paths from `git status --porcelain` only (still can include `.env` if tracked/changed; 200-path cap remains). |
| “No logging at all” | Fixed: `core/agent_log.py` → `APP_DIR/logs/magent.log`. |
| Round 1 “already fixed” not re-checked | Re-verified: `core/shell_runtime.py` + `run_terminal`, unique backup stamps, atomic `edit_file` / writes, `repair_orphan_tool_calls` on cancel/error/trim, `LLM_TIMEOUT_SEC` on OpenAI client, duplicate-tool stop, try/except around `run_turn` in `main.py` and `interface/textual_app.py`. |

### Fixed in follow-up (items 1–2–3–5–6; item 4 deferred)

1. Protected paths, rename/move checks, tests (`tests/test_protected_paths.py`).
2. Process-group kill, wider env stripping, cancel during tools / shell poll.
3. Created-file backup markers; `edit_file` backup only after validated write.
5. Logging, atomic session save, pinned first user message in trim.
6. Verify FULL in `try/finally`; untrusted tool/file note in system prompt.

### Still open (after second pass)

- **Non-UTF-8 files** — text tools use `tools/text_encoding.py` (strict decode, binary reject); edge encodings beyond UTF-8 / cp1252 / Latin-1 still fail closed.
- **Search** — substring only (symlinks skipped; paths re-checked under workspace).
- **`git_commit`** — skips protected paths; porcelain paths with spaces / rename ` -> ` edge cases remain.
- **`verify.yaml`** — hooks use `tool_run_terminal` (block list + sanitized env); no per-hook confirm beyond gate Allow.
- **Dangerous-command patterns** — heuristic regex, not allowlist-first; some variants still slip through.
- **`run_turn` size** — still one large function; syntax gate has its own counter (OK).
- **Hygiene** — CI, `pyproject.toml`, `run.sh`, pinned deps, license review, stale `IMPROVEMENTS.md` intro.

---

## 1. Real bugs (historical findings)

1. **Protected files are not actually protected** (`security/protected_paths.py`). — **Fixed** (see above).
2. **Backups of newly created files do not survive a restart** — **Fixed** (`.created` marker + `record_created_file`).
3. **Stuck/cancelled shell can hang the app** — **Mostly fixed** (process tree kill + cancel poll); verify hooks still separate path.
4. **`--resume` silently restores FULL access** — **Fixed** (`core/resume_safety.py`; classic + Textual).
5. **Temporary FULL not always restored (verify path)** — **Fixed** (`try/finally`).

## 2. Safety gaps (historical)

- Secret stripping widened; still pattern-based, not exhaustive.
- Dangerous-command checks tightened (`rm`, `curl|bash`); still regex heuristics.
- `verify.yaml` arbitrary commands — **Open**.
- `git_commit` porcelain staging — **not `git add -A`**; staging `.env` if changed still possible.
- `edit_file` whole-file rewrite fallback — **Fixed** (refuse; use `write_file`).
- Search `.local-agent` — **Fixed** (skipped in `search_in_files`; `project_tree` already skipped).
- Untrusted tool output in prompt — **Fixed** (one system-prompt line).

## 3. Reliability gaps (historical)

- Sessions atomic load/save — **Fixed** (best-effort corrupt session → `None`).
- Pin user task in trim — **Fixed**.
- Logging — **Fixed**.
- Startup “port 1234” when host overridden — **Fixed** in `core/startup.py` error string (docs/HTML may still say 1234).
- Gate counters — **Fixed** (web vs verify max split; target vs work-claim counters split).

## 4. Tests and project hygiene

- Environment missing `openai` / `pyyaml` — environment issue; install from `requirements.txt`.
- Added: protected paths, backups created-file reload, context pin test assert.
- Still thin: shell, confirm regex, git edge cases, loop integration tests.
- ~~No CI / `pyproject.toml`~~ — **minimal** `pyproject.toml` + `.github/workflows/test.yml` (unittest on Ubuntu); no `run.sh` yet.

---

## Suggested order (original)

1. ~~Protected paths, rename/move, tests.~~
2. ~~Shell tree kill, secrets, cancel.~~
3. ~~Created-file backups, edit backup timing.~~
4. ~~FULL on `--resume`~~; ~~wrap verify FULL elevation~~.
5. ~~Logging, sessions, pinned user message.~~

**Next recommended:** item **4** (startup FULL warning), then verify.yaml sandboxing, then engineering hygiene.
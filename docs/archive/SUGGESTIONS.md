# mAgent — Review Report & Suggestions

> Review date: 2026-11-17. Scope: agent loop, safety layer, file/shell/git tools, context handling, LM Studio and session code, config.
> UI, vision, web-smoke and memory-analyzer files were only partly read. mAgent was not run against a live LM Studio.
> This is an AI-generated review — a developer should verify findings before acting on them or using them in a client-facing or release decision.

**Implementation status:** Many Phase 1 items below are **done** in code (platform shell, turn catch-all, orphan repair, backups, atomic edits, `LLM_TIMEOUT_SEC`, protected paths, logging, session atomic save). For what was **overstated or still open** in the follow-up review, see **`SUGGESTIONS_ROUND2.md` → Verified status**.

**Goal:** make mAgent a stable, reliable, trusted and professional local AI agent.

**Summary:** The foundation is good (completion gates, backups, confirmation dialogs, ask/plan/act modes). Remaining work is mostly trust hardening (verify hooks, resume FULL), hygiene (CI, docs), and tests.

---

## 1. Not OK — can lose work, crash, or break trust

1. **Shell tool doesn't work on macOS.**
   - `tools/terminal.py` hard-codes `powershell`.
   - Tool description (`core/tool_registry.py`) and system prompt (`core/conversation.py`) say PowerShell.
   - Block list and risky-command list are Windows-flavoured.
   - Result: the shell tool and `verify.yaml` checks cannot run on a Mac.
2. **One unexpected error can crash the whole app.**
   - `_run_line` in `interface/textual_app.py` has no catch-all; neither does `run_turn`.
   - A malformed LM Studio reply or a tool bug can close the app and lose the prompt queue.
3. **A cancel at the wrong moment can permanently break a chat session.**
   - The loop stores the model's tool request before tools run.
   - If a cancel/error lands in between, history holds a tool call with no answer, and LM Studio rejects every later message.
   - No repair step exists.
4. **Backups can overwrite each other** (`security/backups.py`).
   - Backup folders are named by the second; two edits to one file in the same second overwrite the original backup.
   - Newly created files have no backup, so they cannot be undone.
   - Only the latest backup per file is restorable; no "undo this whole turn".
   - No retention/cleanup — backups grow forever.
5. **`edit_file` silently changes more than asked** (`tools/filesystem.py`).
   - Converts the whole file's line endings from Windows to Unix.
   - Whitespace-tolerant fallback strips trailing spaces from every line (breaks Markdown line breaks, noisy git diffs).
   - If the snippet matches several places, edits the first one without warning.
   - Reads with "replace bad characters", so non-UTF-8 files are permanently corrupted on save.
   - When the snippet doesn't match, it can fall back to overwriting the whole file.
   - Writes are not atomic — a crash mid-write can leave a half-written file.
6. **Shell safety is text-pattern guesswork** (`security/confirm.py`, `tools/terminal.py`).
   - `rm -r -f` and similar variants slip past; harmless commands are blocked (`\bformat\b` blocks `git log --format` and Python `.format(`).
   - Commands can reach outside the workspace.
   - The command inherits all environment variables, including API keys.
   - stdin is not closed — interactive commands can hang or grab keystrokes from the UI.
   - Child processes are not killed on timeout or cancel.
   - Temporary FULL elevation in `core/execution_loop.py` (~L624) is not restored in a `finally`, so an interruption can leave FULL on.
7. **Resuming a session silently restores its old permission** (`core/startup.py`). A past FULL session reopens as FULL with no prompt.
8. **The agent can edit things that control its own safety.**
   - Nothing protects `.git/`, `.env` or `.local-agent/verify.yaml` from writes.
   - `git_commit` runs `git add -A`, which can commit secrets.
   - File contents and tool output are fed to the model as trustworthy, so a malicious README could steer it. Confirmation dialogs are the main defence.

## 2. Reliability and quality problems

- **Core loop is hard to trust.**
  - `run_turn` is ~670 lines in one function; plan-mode turn duplicates part of it.
  - ~~Retry counter shared between web-smoke and verify gate.~~ Separate counters and max limits (`WEB_SMOKE_GATE_MAX_RETRIES` / `VERIFY_GATE_MAX_RETRIES`); work-claim vs target-file counters split too.
  - Gate logic relies on English-only phrase matching.
  - Loop detection only catches the same call three times in a row; A-B-A-B loops run until step 30.
  - Unused variable `gate_blocked`.
- ~~**The user's task can be trimmed away.**~~ First user message is pinned during trim; mid-turn long tasks can still lose middle context.
- **Context limit lookups are chatty and fragile.**
  - `model_context_tokens` makes an HTTP call on every trim (many per turn), plus three more model-list calls per turn.
  - On a 3 s timeout it silently falls back to 120k chars, which may exceed the real window.
- **No retry/backoff for LM Studio errors** (timeouts use `LLM_TIMEOUT_SEC`; no exponential backoff).
- **Sessions:** atomic save + safer `--resume` load; transcripts still plain text, no retention policy.
- **Logging:** `APP_DIR/logs/magent.log` for errors/failed turns (not a full tool audit).
- **Search and tools are basic.**
  - `search_in_files` is substring-only; `.local-agent` skipped; symlinks can still reach outside the workspace.
  - Missing: find-files, delete-folder (with backup), to-do tool, regex search (already listed in `IMPROVEMENTS.md`).
- ~~**Startup message** says "port 1234"~~ — `core/startup.py` unreachable message uses `LM_STUDIO_HOST` (setup HTML may still mention 1234).

## 3. Engineering hygiene

- **Tests:** 31 tests ran: 1 failure, 4 files could not load.
  - Cause here: `openai` and `pyyaml` not installed in system Python (environment issue, not necessarily a code bug).
  - `requirements.txt` uses `>=` (no pinning); no `pyproject.toml`; no CI.
  - Untested: agent loop, shell tool, confirmation logic, git, tool registry, UI.
- **Repo clutter / stale docs.**
  - `IMPROVEMENTS.md` still says it's a Cursor hand-off and that "no code was changed".
  - Generated `SETUP_GUIDE.html` and two logo images are committed.
  - A personal email address appears in every file header.
- **License:** "Free use; no sale, rebrand, or profit" is not a standard license — pick a recognised one or have it reviewed.
- **macOS/Linux:** no `run.sh`; setup guide is Windows-first.

---

## 4. Action plan

### Phase 1 — Stop the bleeding (highest value, ~1 week)
1. Pick the shell by platform; inject its real name into prompt and tool description; close stdin; kill child processes on timeout/cancel; strip secrets from the environment.
2. Wrap the turn and the UI worker in a catch-all that reports the error and keeps the app alive; add a history-repair step giving every orphan tool call a "cancelled" answer.
3. Fix backups: unique names (milliseconds + counter), record "file was created" so undo can delete it, add `/undo` for a whole turn, add a retention limit.
4. Make `edit_file` safe: keep line endings, never strip whitespace file-wide, refuse ambiguous matches unless `replace_all`, preserve encoding, write atomically (temp file then replace).

### Phase 2 — Safety and trust
5. Protected-paths list (`.git`, `.env`, `verify.yaml`) requiring confirmation to write; commit only named files.
6. Prompt before restoring FULL on resume; ask for FULL again.
7. Mark tool output as untrusted data in the prompt; move shell checks from text patterns to allowlist-first.
8. Audit log of every tool call and approval; real logging with rotation.
9. Pin the task message so trimming never drops it; cache the model's context length; retry with backoff on LM Studio errors; wire `LLM_TIMEOUT_SEC`.

### Phase 3 — Professional polish
10. Split `run_turn` into small steps (call model, run tools, run gates); run gates as a list with their own counters; test with a scripted fake model.
11. CI plus `pyproject.toml` with pinned versions; add `run.sh` and a macOS section in docs.
12. Clean the repo: update or remove `IMPROVEMENTS.md`, remove personal emails from headers, choose a license.
13. Add missing tools: regex search, find files, delete folder (with backup), to-do list for small models.
14. Publish a model-compatibility list (which LM Studio models handle tool calls reliably).

**Recommended start:** items 1–4 — they remove the real data-loss and crash risks.

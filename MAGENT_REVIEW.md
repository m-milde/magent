# mAgent — Senior Review & Stabilization Plan (Nov 2026)

> Hand-off for Cursor AI. Static code review of the whole repo (~29.6k lines, 214 tracked files).
> Goal stated by the owner: mAgent should behave like a **senior coder on local mid-size projects**
> (inspect, edit, fix, create files, write large code blocks) and be **stable, reliable, predictable**.
>
> **Rules for Cursor while working through this file**
> 1. One numbered task per commit. Run `python -m pytest tests/` before and after each task.
> 2. Write a failing test first for every bug listed under "Confirmed bugs".
> 3. Do not make permissions / confirmations **less** safe.
> 4. Items marked **(verify)** were inferred from reading code, not reproduced — confirm before fixing.
> 5. Prefer deleting special cases over adding new ones (see §2).

---

## 1. Overall opinion

**What is genuinely good (keep it):**

- **Safe file I/O** — `tools/filesystem.py` writes atomically (temp file + `os.replace`), preserves encoding, BOM,
  CRLF and file mode. Better than many hobby agents.
- **Workspace guard + protected paths + backups + `/undo`** — solid safety foundation.
- **Trust gates** (syntax, delivery, read-before-edit, work-claim) — the right idea for weak local models:
  check the disk, not the model's prose.
- **Tool-call JSON repair** (`core/context_manager.py`, `core/turn_repair.py`) — fixes a real llama/LM Studio crash class.
- **Tests exist** (~70 test files), FakeLLM harness, CI on Ubuntu + Windows.

**The main problem:** the agent has grown by adding a new heuristic for every failure seen in testing, mostly on
**static HTML/CSS sites with a dark-mode toggle**. The result:

- `core/execution_loop.py::run_turn` is a single ~1,250-line function with ~25 local state variables and 8 gates.
- `core/intent_signals.py` (661 lines of regex) classifies each prompt into ~10 turn types
  (read-only, vision QA, vision fix, smoke-fixup, web-repair, scoped, minimal, contrast, file-scope, default),
  each with **different tool sets, step budgets and prompt suffixes**.
- Many config flags interact (`config.py` has ~90 settings).

This is exactly what makes behavior **unpredictable**: the same request phrased slightly differently gets a
different tool set, budget and rules. And it is tuned for web pages, not for mid-size Python/TS/backend projects.

**Direction:** fewer modes, one clear pipeline, stronger *generic* coding tools, and an evaluation suite that
measures success rate on real tasks. The harness can't make a small model "senior", but it can stop it from
getting lost, losing context, or breaking files.

---

## 2. Priority 0 — Confirmed bugs / high-risk behavior

### P0-1 Context trim pins the wrong user message
`core/context_manager.py::_drop_oldest` pins `_first_user_turn(rest)` = the **oldest** user message in the whole
session. In a long session it keeps an old, finished task and can drop the **current** task's user message
when the current turn has many tool calls. The model then works without seeing what the user asked.
- Fix: pin the **latest** user message (the current turn's task), not the first. Optionally also keep a short
  "task summary" system note.
- Test: 3 user turns, many tool messages in the last one, trim to a small limit → latest user message must remain.

### P0-2 Trim can leave orphaned `tool` messages at the head (verify)
`_drop_oldest` removes `assistant` + **one** `tool` message as a pair. An assistant message with N>1 tool calls
has N tool replies, so N-1 orphaned `tool` messages can remain. `repair_orphan_tool_calls` runs **before**
the drop, not after.
- Fix: drop whole "tool groups" (assistant + all its tool replies), and run `repair_orphan_tool_calls` +
  `sanitize_tool_history` again **after** dropping.
- Test: assistant with 3 tool calls at the head of `rest`, trimmed → no leading `tool` role message.

### P0-3 `git_commit` porcelain parsing
`tools/git.py::tool_git_commit` parses `git status --porcelain` with `line[3:]`:
- paths with spaces/unicode come back **quoted** → `git add "\"my file.txt\""` fails;
- for renames only the new path is staged, the old path deletion is not.
- `FUTURE_IMPROVEMENTS_PLAN.md` says T1-5 (`status -z`) is done — the code does not use `-z`.
- Fix: `git status --porcelain=v1 -z --untracked-files=all`, split on `\0`, handle `R`/`C` entries
  (two paths), use `git add -A -- <paths>` so deletions are staged.

### P0-4 `write_file` can silently destroy large files
Local models often emit `// ... rest of the code unchanged ...` or stop mid-file (max_tokens). `write_file`
overwrites the existing file with whatever arrives.
- Add a guard in `tool_write_file` for **existing** files:
  - reject if content contains placeholder markers (`... existing code ...`, `rest of (the )?file`,
    `// ...`, `# ...` on a line by itself, `<!-- ... -->` etc.) → error tells model to use `apply_patch`/`edit_file`;
  - reject (or require confirmation) if the new content is < 50% of the old size and the file is > 2 KB.
- Tests for both.

### P0-5 Output-length truncation is not handled for big writes (verify)
`LLM_MAX_TOKENS=8192`. A large `write_file` whose JSON is cut off by `finish_reason == "length"` becomes invalid
JSON → `repair_tool_arguments` replaces it with `{"_invalid_arguments": true}` → the content is lost, and the model
may not understand why.
- Check `core/llm_chat.py` for `finish_reason` handling. If `length` + tool call:
  return a clear tool error: "Output was cut at N tokens. Write the file in parts: write_file the first part,
  then `append_to_file` for the rest (each part < ~300 lines)."
- Add an `append_to_file` tool (or `write_file` with `mode: "append"`) so large files can be built in chunks.

### P0-6 Re-read nudge fights large-file reading
`TOOL_READ_FILE_MAX_CHARS=4000` (very small — ~100 lines) forces several `read_file` calls on any normal source
file, but `READ_SAME_PATH_WARN=3` then tells the model "Edit with apply_patch or edit_file now, or finish" — before
it has seen the part it needs to change.
- Count repeated reads by **(path, start_line, end_line)** window, not by path.
- Raise default read budget to ~12–16k chars (or make it a fraction of the real context window).

### P0-7 `from config import X` freezes settings
Many modules do `from config import TOOL_READ_FILE_MAX_CHARS, MAX_WORK_CLAIM_RETRIES, ...`. `/settings` changes made
at runtime are not seen by those modules (same issue T3-11 fixed only for `textual_app`).
- Replace with a single `settings` object (`config.settings.read_file_max_chars`) or always use `config.X` at call time.
- Also: `config.py` runs `apply_kit_environment()` as an import side effect — move to `main.py` startup.

### P0-8 Generic exception swallowing in `execute_tool`
`core/tool_registry.py::execute_tool` does `except Exception as e: return {"error": str(e)}` — no traceback logged.
- Log the full traceback to `magent.log` (`log_event(..., exc_info=True)`), keep the short message for the model.

---

## 3. Priority 1 — Make behavior predictable

### P1-1 Collapse turn "modes"
Replace the ~10 regex-detected turn types with **3 explicit modes** the user controls (already exist):
`/plan`, `/ask`, `/act`. In `/act`:
- one tool set (all tools allowed by permission),
- one step budget (`MAX_AGENT_ITERATIONS`),
- no regex-driven prompt suffixes.

Keep regex intent detection only as **soft hints** shown to the user ("Looks like a question — switch to /ask?"),
never as silent changes to tools/budget. Keep `vision_qa` routing (it is clear-cut).

Concretely in `run_turn`: remove branching on `smoke_fixup_turn`, `web_repair_turn`, `scoped_edit_turn`,
`minimal_edit_turn`, `contrast_edit_turn`, `file_scope_turn` for budgets/tool sets. If needed, keep file-scope only
when the user explicitly writes `/scope css,js` (explicit command, not regex).

Danger to fix right away: `user_read_only_intent` can strip **all edit tools** when a prompt contains
"explain/why/how" (e.g. "explain why login fails and fix it") **(verify with a test)**.

### P1-2 Split `run_turn` into a pipeline
Target structure (each file < 300 lines):

```
core/turn/state.py        # @dataclass TurnState: touched_paths, reads, counters, flags, trust report
core/turn/llm_step.py     # one model call (stream → fallback non-stream), cancel, usage
core/turn/tool_step.py    # pre-checks (confirm, read-before-edit, scope, preview) → execute → post-hooks
core/turn/gates.py        # ordered list of Gate objects; run_all(state) -> Continue | Retry(nudge) | Fail
core/turn/runner.py       # while loop: llm_step → tool_step | gates → finish
```

- Every gate implements the same interface: `check(state) -> GateResult`.
- One **global gate-retry budget per turn** (e.g. 6) instead of 8 independent counters with up to 4 retries each
  (today the worst case is dozens of nudge loops).
- Call `trim_context` once per iteration (before the LLM call), not after every nudge.

### P1-3 Turn report = single source of truth
At the end of each turn show one structured summary: files changed (+/- lines), gates passed/failed,
commands run, steps used / budget, and **which mode/rules applied**. Persist it in the session JSON.
This makes failures debuggable and the agent predictable for the user.

### P1-4 Make web QA a plugin, not the default
Move Playwright smoke, contrast audit, `#theme-toggle`, dark-mode CSS checks, delivery "page task needs index.html"
logic behind a **project profile** (`core/project_profile.py` already detects static vs Vite).
For non-web projects none of these code paths, prompts or nudges should run. Remove web rules from the system
prompt unless the profile is `static-web`.

### P1-5 Deterministic settings for tool calling
- Record the exact sampling params (temperature, top_p, top_k, seed) per session in the session JSON.
- Allow `MAGENT_SEED` for reproducible runs during evaluation.

---

## 4. Priority 2 — Senior-coder capabilities for mid-size projects

### P2-1 Better search
`search_in_files` is plain substring, max 40 files, 5 hits/file, no context lines, no `.gitignore`, walks `dist/`,
`build/`, `.next/`, `target/`, `coverage/`.
- New `grep` tool: `pattern` (regex), `glob` (e.g. `**/*.py`), `case_sensitive`, `context_lines` (0–3),
  `max_results`. Use `rg` (ripgrep) when installed, Python fallback otherwise.
- New `find_files` tool: glob by name.
- Respect `.gitignore` everywhere (`project_tree`, search, project analyzer) — `git ls-files` when in a repo.
- Add `dist build out .next .nuxt target coverage .pytest_cache .mypy_cache` to default skip lists.

### P2-2 Repo map (biggest quality win for mid-size repos)
Aider-style compact "repo map": per file, the top-level symbols (classes, functions, exports) with line numbers.
- Python via `ast`, JS/TS via regex (or tree-sitter if acceptable), CSS selectors / HTML ids already in `outline_file`.
- Build once at turn start (cache by mtime), include a token-budgeted slice in the system prompt, or expose as
  `repo_map(path?)` tool.
- Extend `outline_file` to Python/TS (currently HTML/CSS/JS only).

### P2-3 Task list tool
`todo_write` / `todo_read` (stored in session, shown in sidebar). System prompt: "For tasks touching > 2 files,
write a todo list first; tick items as you go; do not finish while items are open." Add a gate: open todos →
nudge once.

### P2-4 Run-tests tool + test gate
- `run_tests` tool: detects `pytest` / `npm test` / `vitest` / `go test` from project files, or uses
  `.local-agent/verify.yaml`. Returns pass/fail + failing test names + first N lines of each failure.
- Optional gate: if the project has tests and code files were touched, run the relevant tests before finishing
  (needs FULL or a one-time approval).

### P2-5 Edits on large code blocks
- `apply_patch`: already fuzzy — good. Add **multi-file** patches (a standard `--- a/x +++ b/x` diff with several
  files), atomically: all hunks validated first, then written, rollback on failure.
- `edit_file` relaxed match: when the multi-line match succeeds but indentation differs, **re-indent** `new_string`
  by the indentation delta of the matched block (today it inserts `new_lines` as-is → Python IndentationError).
- New `replace_lines(path, start_line, end_line, content)` tool — the most reliable edit for small models after a
  `read_file` with line numbers. Guard: must have read that window this turn; reject if file changed since read
  (compare mtime/hash).
- After any edit, return a **5-line context window** around the change so the model can confirm without re-reading.

### P2-6 Stale-read protection
Store a hash per file on `read_file`; on `edit_file`/`apply_patch`, if the file changed on disk since the read
(user edited it in Cursor meanwhile), fail with "file changed since you read it — read again".

### P2-7 Accurate token counting
`chars / 4` underestimates code tokens (code is often ~3 chars/token). llama-server has `POST /tokenize`.
Calibrate once per session (tokenize the system prompt, compute ratio) and use that ratio in
`estimate_message_chars` / context sizing.

### P2-8 Summarize instead of dropping
When trimming would drop messages, first replace the dropped block with a short **turn summary** generated by
code (not the model): files read, files changed, commands run + exit codes, open errors. Cheap and keeps facts.

### P2-9 Parallel read-only tools
When the model returns several read-only tool calls (`read_file`, `grep`, `outline_file`) in one message, run them
concurrently (thread pool). Writes stay sequential.

### P2-10 `delete_directory` / move-to-trash
Delete into `backups/<hash>/trash/<timestamp>/` instead of `unlink`, so `/undo` can restore deletions of
directories too.

---

## 5. Priority 3 — Reliability, safety, platform

- **macOS/Linux:** the owner now develops on macOS. Add `run.sh` (venv, `pip install -r requirements.txt`,
  `playwright install chromium`, `python main.py "$@"`), and an `install-cli.sh` that links a `magent` command.
  Check `core/terminal_env.py` and `core/llama_server.py` on macOS (paths, `.exe` assumptions, Metal `-ngl`).
- **Shell:** regex blocklist is easy to bypass (documented in `docs/SHELL_SAFETY.md` — good). Add best-effort
  "absolute path outside workspace" detection (open TODO in `IMPROVEMENTS.md`). Never auto-add commands with
  `&&`, `;`, `|` to the session allowlist.
- **Permission escalation:** `run_terminal` and the verify gate temporarily switch `self.permission` to FULL. Make
  that a context manager (`with temporary_permission(session, FULL):`) so it is always restored, and never mutate
  the session-level permission — pass a per-call `ToolContext` instead.
- **Session file locking:** one agent per workspace is assumed; add a simple lock file in `.local-agent/` with PID to
  warn when a second instance opens the same workspace.
- **Logging:** add a per-turn trace file (`.local-agent/traces/<session>/<turn>.jsonl`) with every LLM request
  size, tool call, result size, gate decision. Needed for the eval suite (P4).

---

## 6. Priority 4 — Measure it (the key to "predictable")

Create `evals/` with ~20 small fixture projects and task files, run against the real local model:

| Kind | Examples |
|------|----------|
| Python | fix a failing pytest; add a function + test; rename a function across 5 files |
| TS/React (Vite) | add a prop to a component and use it; fix a type error |
| Static web | add a section; fix a broken link to css |
| Large file | edit one function inside a 1,500-line file; create a 600-line file |
| Read-only | "explain how module X works" → no files changed |

Each task has an automatic checker (tests pass / file contains X / no other files changed).
`python scripts/run_evals.py --model <alias> --repeat 3` → success rate, avg steps, avg tokens, gate retries.

**Run it before and after every Priority 0–2 change.** Without this, every new heuristic is a guess.
(`scripts/agent_e2e_run.py` and `tests/harness/fake_llm.py` are a good starting point.)

---

## 7. Priority 5 — Repo hygiene

- **One plan document.** `IMPROVEMENTS.md`, `docs/ROADMAP.md`, `docs/FUTURE_IMPROVEMENTS_PLAN.md`, `docs/archive/*`
  overlap and contradict each other (e.g. IMPROVEMENTS says the loop is 929 lines and there is no CI; it is now
  1,895 lines and CI exists). Keep `docs/ROADMAP.md` + this file; move the rest to `docs/archive/`.
- File headers still say "local LM Studio coding agent" — update to current positioning.
- Add `ruff` (lint + format) to `pyproject.toml` and CI.
- Add type checking (`mypy` or `pyright`) on `core/`, `tools/`, `security/` at least in non-strict mode.
- `magent.png` / `magent.jpg` / `magent-web/assets/magent.png` duplicates — keep one source.
- Tests: when run without dependencies installed, 21 test modules fail at import (openai/rich missing). That's
  expected, but add a `conftest.py` skip or a clear `make test` / `run_tests.sh` that uses the venv.
  In a dependency-less run, two tests also failed and should be checked in the proper venv:
  `test_image_ref_paths::test_resolve_imports_copy_into_workspace` and
  `test_verify_prompt::test_prompt_lists_matching_hooks` (may be missing PyYAML or macOS path differences — **verify**).

---

## 8. Suggested order

1. P0-1 → P0-8 (bugs, each with a test).
2. P4 eval suite skeleton (5 tasks first) — baseline numbers.
3. P1-2 split `run_turn` (pure refactor, no behavior change, tests green).
4. P1-1 collapse modes + P1-4 web QA as profile plugin → re-run evals.
5. P2-1 search, P2-2 repo map, P2-5 edit tools, P2-6 stale-read → re-run evals.
6. P2-3 todo, P2-4 run_tests, P2-7/P2-8 context → re-run evals.
7. P3 platform/safety, P5 hygiene.

**Success criteria:** on the eval suite, ≥ 80% task success with the target Qwen Coder model, zero
"file destroyed" incidents, and the same task giving the same outcome in ≥ 2 of 3 runs.

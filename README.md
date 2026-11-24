<!--
  Copyright (c) 2026 M.Milde <m.milde@gmail.com>
  mAgent — local LM Studio coding agent — See LICENSE.
-->

<p align="center">
  <img src="magent.png" alt="mAgent — local LM Studio coding agent" width="320">
</p>

# mAgent

Fully local coding agent: **LM Studio → tools → your project files**. No cloud APIs.

**LM Studio models (GGUF, etc.) are not part of this repo** — download and load them in LM Studio on your machine.

## Prerequisites

1. [LM Studio](https://lmstudio.ai/) server on `http://127.0.0.1:1234`
2. Python 3.11+
3. A chat model with **tool / function calling** (Qwen Coder, Gemma with tools, etc.)

**Qwen Coder without LM Studio:** mAgent can start **llama-server** for the coding model (one terminal, reliable tool calling) — see [docs/LLAMA_SERVER.md](docs/LLAMA_SERVER.md).

**Screenshots with a text-only coder:** set **`MAGENT_VISION_LLAMA_MODEL`** (e.g. Qwen2.5-VL-3B + `mmproj`) and mAgent starts a **second** llama-server on **:8081**, describes images as text for the coder on **:8080**. Same `magent` launch from your **project folder** (not only from the install dir).

**Setup guide (HTML):** open [`SETUP_GUIDE.html`](SETUP_GUIDE.html) in a browser, or `OPEN_SETUP_GUIDE.bat` on Windows.

## Quick start

Use a **path without spaces** (e.g. `C:\tools\magent`).

```powershell
git clone https://github.com/mmilde-tech/magent.git
cd magent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\run.bat -w "C:\path\to\your\project"
```

### Run `magent` from any terminal (like other CLIs)

**One-time (recommended):** from the mAgent repo folder, double-click or run:

```powershell
.\install-cli.bat
```

Open a **new** terminal. Then:

```powershell
magent -w "C:\path\to\your\project"
magent --no-analyze -w "C:\path\to\another\project"
```

This adds the mAgent folder to your **user** `PATH` and uses `magent.cmd` (same as `run.bat`).

**Alternative (venv only):** after `pip install -r requirements.txt`:

**Windows:** see [docs/QUICKSTART.md](docs/QUICKSTART.md) (`run.bat`, Ctrl+Shift+Q quit).

```powershell
.\.venv\Scripts\pip install -e .
.\.venv\Scripts\activate
magent -w "C:\path\to\project"
```

| Flag | Effect |
|------|--------|
| `--classic` | Rich inline UI instead of Textual |
| `--no-analyze` | Skip auto project memory on startup |
| `--analyze` | Force re-scan project memory |
| `--resume ID` | Restore session |

## Features

- **Textual UI** — sidebar, status bar + chat log (`Ctrl+Shift+A` copy all, drag-select + `Ctrl+C`); log **does not yank scroll** when you read older lines — scroll to bottom or **End** to follow live output; `Ctrl+Shift+Q` quit
- **PLAN / ASK / ACT** — `/plan` outline without tools; `/ask` read-only exploration; `/act` edit and run full tools
- **Screenshots / vision bridge** — `Ctrl+Shift+V`, **F2**, or `/attach` (Windows clipboard). Text-only coders use a **VLM sidecar** (auto llama on :8081 or LM Studio); **describe image** vs **fix bug from screenshot** are detected separately (fix turns keep edit tools)
- **Model control** — `/model`, `/model sync` aligns agent with LM Studio loads
- **Package install prompts** — explicit Allow/Deny before `pip` / `npm` / etc.
- **Project memory** — scans manifests/README into `<workspace>/.local-agent/project_memory/`
- **Permissions** (`/permissions`): read-only → edit → full (shell needs **full**)
- **`/settings`** — list/toggle trust gates and smoke options (saved in `.local-agent/ui_settings.json`; no sidebar clutter)
- **Syntax gate (Phase A)** + **validators (Phase B)** — universal lint, py/js/css/html, React TS via `tsc`/esbuild; `/status` shows toolchain. See [docs/TRUST_AND_VERIFICATION.md](docs/TRUST_AND_VERIFICATION.md) for Phases C–E.
- **Edit diffs** — after `write_file` / `edit_file` / `apply_patch`, colored unified diff in chat (`path +N -M`); `/diff path` anytime
- **`apply_patch`** — unified-diff hunks with **fuzzy locate** (wrong `@@` lines, blank context, tab/space); gate nudges to `read_file` + `edit_file` when context fails; **`outline_file`** for quick HTML/CSS/JS structure; project rules from `.local-agent/rules.md` or `AGENTS.md`
- **Browser smoke** — optional Playwright QA; scoped fix rules so the agent does not invent contrast/transparency bugs; subjective VLM smoke notes are **advisory** — use `/settings` (`smoke_vision_on_edit`, `smoke_contrast`, …)
- **ESLint in syntax gate** — when the repo has eslint config, touched `.js`/`.ts` files are linted at gate time (`MAGENT_ESLINT_GATE=0` to disable)
- **Edit preview** — optional `MAGENT_EDIT_PREVIEW=1`: unified diff + Apply/Reject before each write/edit/patch
- **Trust gates** — blocks “done” when syntax still fails, when the model claims a fix without a tool write, or when named files are still invalid on disk (`core/turn_integrity.py`)
- **Context trim** — shrinks old tool output, sizes limit from LM Studio when possible; warns in status when full
- **Backups log** — file backups + `backups/…/changes.jsonl` so `/history` works after restart; **`/undo`** reverts the last turn
- **FULL shell** — confirm each new command (allow once → skip repeats this session); see [docs/SHELL_SAFETY.md](docs/SHELL_SAFETY.md)

Sessions, backups, git tools — type `/help` in the app.

## Sessions, save, and restart

Session files live in **`magent/sessions/<id>.json`** (inside the mAgent install, not your project). They store the **model conversation** (messages, tools), workspace path, model, and permission.

**When it saves:** after each **finished** agent turn, and when you **`/exit`** or **`Ctrl+Q`**. There is no `/save` command — quit cleanly if you want the latest chat on disk.

**After restart:** a plain `run.bat -w "…"` starts a **new** session. To continue the old chat with the model:

```powershell
.\run.bat -w "C:\path\to\project" --resume YOUR_SESSION_ID
```

Or run mAgent and use **`/resume YOUR_SESSION_ID`** (id from **`/sessions`** or the sidebar).

| After resume | |
|--------------|---|
| **Yes** | Model context (prior messages), workspace/model/permission, **file edits on disk** in your project |
| **No** | On-screen chat log replay, a **stuck mid-turn** (not saved until the turn ends), in-window **`/history`** list (new process), PLAN mode / pending images |

Use **`/diff path`** after resume before more destructive edits. One active agent per workspace is safest.

## VS Code / Cursor

Open the **mAgent** repo as the workspace (so `main.py` and `.venv` resolve). **Terminal → Run Task…** and pick e.g. **mAgent: Classic UI (IDE terminal)** or **mAgent: Textual UI** — you’ll be prompted for the project path (`-w`); default is the opened folder.

Tasks live in [`.vscode/tasks.json`](.vscode/tasks.json). LM Studio must be running first.

## Configuration (`config.py`)

| Variable | Default | Purpose |
|----------|---------|---------|
| `SYNTAX_GATE_ENABLED` | `True` | Require `validate_syntax` pass on edited files before turn ends |
| `SYNTAX_GATE_MAX_RETRIES` | `4` | Auto-nudges when syntax gate fails |
| `SYNTAX_GATE_STRICT_UNKNOWN` | `False` | Treat `valid: null` (missing Node/tsc) as blocking |
| `SHOW_EDIT_DIFF_ON_SAVE` | `True` | Show colored diff after saves |
| `MAX_EDIT_DIFF_LINES` | `100` | Truncate large diffs in chat |
| `WORK_CLAIM_GATE_ENABLED` | `True` | Block chat-only “fixed” without `edit_file`/`write_file` |
| `TARGET_FILE_GATE_ENABLED` | `True` | Block while paths in the task still fail syntax on disk |
| `MAX_WORK_CLAIM_RETRIES` | `4` | Retries for work-claim / target-file gates |
| `SHELL_CONFIRM_EVERY` | `True` | Prompt before each `run_terminal` in FULL (session allowlist on Allow) |
| `CONTEXT_LIMIT_CHARS` | `120000` | Chat history cap before trim (tool blobs shrunk first) |
| `CONTEXT_LIMIT_TOKENS` | `None` | Optional fixed token cap (overrides LM Studio sizing) |
| `SYSTEM_PROMPT_WEB_RULES` | `True` | Extra HTML/smoke rules only if workspace has `index.html` |

**Environment (optional):** `MAGENT_LLAMA_SERVER` + `MAGENT_LLAMA_MODEL` (coder llama-server, see [docs/LLAMA_SERVER.md](docs/LLAMA_SERVER.md)), `MAGENT_VISION_LLAMA_MODEL` (+ optional `MAGENT_VISION_MMPROJ`, `MAGENT_VISION_LLAMA_ARGS`), `MAGENT_LLAMA_ARGS`, `MAGENT_LM_STUDIO_HOST`, `MAGENT_MAX_AGENT_ITERATIONS`, `MAGENT_POWER_PROFILE`, `MAGENT_CONTEXT_LIMIT_*`, `MAGENT_SHELL_CONFIRM_EVERY=0` to disable per-command shell confirm.

**Tools:** `read_file` accepts `start_line`, `end_line`, `line_numbers` for large files.

## Contributing & CI

**Use a project venv** (recommended). `run.bat` creates `.venv` on first launch and installs `requirements.txt` + Playwright Chromium there — day-to-day runs should not rely on a global `pip install`.

**Local checks** (same as [GitHub Actions](.github/workflows/test.yml)):

```powershell
cd magent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m unittest discover -s tests -v
```

If you already use `run.bat`, activate the same env first: `.\.venv\Scripts\Activate.ps1`, then run the tests above. Python **3.11+**. Runtime deps: `requirements.txt`; `pyproject.toml` is metadata only. Optional: `requirements-dev.txt` (pytest).

**CI:** On push/PR to `main`/`master`, Actions installs `requirements.txt` and runs the unittest suite on Ubuntu (no LM Studio, no live browser smoke).

Pull requests should keep tests green; add or update tests under `tests/` when behavior changes.

See [docs/TRUST_AND_VERIFICATION.md](docs/TRUST_AND_VERIFICATION.md) for behavior and future phases (C–E).

## Layout

```
main.py                 # Entry
interface/textual_app.py
core/execution_loop.py    # Agent + LM Studio + trust gates
core/turn_integrity.py    # Work-claim / target-file gates
tools/                    # Filesystem, git, shell, verification
tools/validator_capabilities.py  # Node/tsc/esbuild probe
security/                 # Workspace guard, confirms, diff_format
memory/                   # Sessions + project memory
docs/TRUST_AND_VERIFICATION.md  # Trust roadmap (Phases A–E)
docs/ROADMAP.md                 # Feature tiers + what's done / next
docs/RELIABLE_STATIC_WEB.md     # Static HTML/CSS/JS on small GPU + LM Studio
docs/LLAMA_SERVER.md            # llama-server + optional dual VLM on :8081
```

## License

mAgent — Free Use License v1.0 — see [LICENSE](LICENSE).

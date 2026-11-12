<!--
  Copyright (c) 2026 M.Milde <m.milde@gmail.com>
  mAgent — local LM Studio coding agent — See LICENSE.
-->

# mAgent

Fully local coding agent: **LM Studio → tools → your project files**. No cloud APIs.

Repository: [https://github.com/mmilde-tech/magent](https://github.com/mmilde-tech/magent)

**LM Studio models (GGUF, etc.) are not part of this repo** — download and load them in LM Studio on your machine.

## Prerequisites

1. [LM Studio](https://lmstudio.ai/) server on `http://127.0.0.1:1234`
2. Python 3.11+
3. A chat model with **tool / function calling** (Qwen Coder, Gemma with tools, etc.)

**Setup guide (HTML):** open [`SETUP_GUIDE.html`](SETUP_GUIDE.html) in a browser, or `OPEN_SETUP_GUIDE.bat` on Windows.

## Quick start

```powershell
git clone https://github.com/mmilde-tech/magent.git
cd magent
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
.\run.bat -w "C:\path\to\your\project"
```

| Flag | Effect |
|------|--------|
| `--classic` | Rich inline UI instead of Textual |
| `--no-analyze` | Skip auto project memory on startup |
| `--analyze` | Force re-scan project memory |
| `--resume ID` | Restore session |

## Features

- **Textual UI** — sidebar, chat log, activity panel (F2), `Ctrl+Q` quit, confirm modals
- **PLAN / ACT** — `/plan` outline without tools; `/act` run with tools
- **Screenshots** — `/attach clipboard` or `Ctrl+Shift+V` (Windows; needs a VLM in LM Studio)
- **Model control** — `/model`, `/model sync` aligns agent with LM Studio loads
- **Package install prompts** — explicit Allow/Deny before `pip` / `npm` / etc.
- **Project memory** — scans manifests/README into `<workspace>/.local-agent/project_memory/`
- **Permissions** (`/permissions`): read-only → edit → full (PowerShell)
- **Syntax gate (Phase A)** + **validators (Phase B)** — universal lint, py/js/css/html, React TS via `tsc`/esbuild; `/status` shows toolchain. See [docs/TRUST_AND_VERIFICATION.md](docs/TRUST_AND_VERIFICATION.md) for Phases C–E.
- **Edit diffs** — after each `write_file` / `edit_file`, colored unified diff in chat (`path +N -M`); `/diff path` anytime
- **Trust gates** — blocks “done” when syntax still fails, when the model claims a fix without a tool write, or when named files are still invalid on disk (`core/turn_integrity.py`)

Sessions, backups, git tools — type `/help` in the app.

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
```

## License

mAgent — Free Use License v1.0 — see [LICENSE](LICENSE).

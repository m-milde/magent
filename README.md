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

Sessions, backups, git tools — type `/help` in the app.

## Layout

```
main.py                 # Entry
interface/textual_app.py
core/execution_loop.py    # Agent + LM Studio
tools/                    # Filesystem, git, shell
security/                 # Workspace guard, confirms
memory/                   # Sessions + project memory
```

## License

mAgent — Free Use License v1.0 — see [LICENSE](LICENSE).

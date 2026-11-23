# mAgent quick start (Windows)

Matches the repo **`run.bat`** launcher and the Textual UI defaults.

## Run

```bat
cd C:\tools\magent
run.bat
```

Or from a project folder (sets `MAGENT_START_DIR` to that folder):

```bat
C:\tools\magent\run.bat
```

`run.bat` creates `.venv`, installs `requirements.txt`, and installs Playwright Chromium once.

## First launch

1. Start **LM Studio** and load a coding model (load context 8k–12k on 4 GB GPUs).
2. Pass workspace: `run.bat` uses `MAGENT_START_DIR` or start from the project directory.
3. **Auto project analyze** is off by default — use `/project analyze` when you want a memory refresh.

## Qwen Coder without LM Studio

Set `MAGENT_LLAMA_SERVER` (path to `llama-server.exe`) and `MAGENT_LLAMA_MODEL` (path to the `.gguf`) once. After that, `magent` starts the model by itself in the same window and stops it when you quit — no LM Studio needed. Step-by-step: [LLAMA_SERVER.md](LLAMA_SERVER.md).

## Keys (Textual UI)

| Action | Key |
|--------|-----|
| Quit | **Ctrl+Shift+Q** or `/exit` |
| Copy log | **Ctrl+Shift+A** |
| Attach clipboard image | **Ctrl+Shift+V** (VLM model) |
| Toggle sidebar | **F3** |

`Ctrl+Q` is often captured by VS Code / Cursor — use **Ctrl+Shift+Q**.

## After a turn

- **`/undo`** — revert all file changes from the **last** turn (backups stack).
- **`/rollback path`** — restore one file to its latest backup.
- **`/settings`** — toggle gates and smoke; saved in `magent/.local-agent/ui_settings.json`.

Long-form setup lives in [SETUP_GUIDE.html](../SETUP_GUIDE.html) (legacy HTML); this file tracks `run.bat` and current shortcuts.
# mAgent quick start (Windows)

Matches the repo **`run.bat`** / **`magent.cmd`** launcher and the Textual UI defaults.

**Default stack:** Qwen Coder via **llama-server** on **:8080**, optional **Qwen2.5-VL** on **:8081**. See [LLAMA_SERVER.md](LLAMA_SERVER.md).

## Run

From your **project folder** (recommended — that folder becomes the workspace):

```bat
cd C:\projects\my-site
C:\tools\magent\magent.cmd
```

Or:

```bat
C:\tools\magent\run.bat
```

`run.bat` / `magent.cmd` remember **`MAGENT_START_DIR`** (where you launched), then start mAgent from the install folder. You do **not** need to `cd` into the mAgent repo for daily work.

`run.bat` creates `.venv`, installs `requirements.txt`, and installs Playwright Chromium once.

## First launch

### A — Qwen Coder via llama-server (recommended)

One-time: set `MAGENT_LLAMA_SERVER` and `MAGENT_LLAMA_MODEL` ([LLAMA_SERVER.md](LLAMA_SERVER.md)).  
Run `magent` from the project folder — mAgent starts llama on **:8080** automatically.

### B — Coder + screenshots (dual llama)

Add the vision model path (same guide, **Coder + vision** section):

```powershell
setx MAGENT_VISION_LLAMA_MODEL "E:\models\Qwen2.5-VL-3B-Instruct-Q4_K_M.gguf"
```

Put **`mmproj-model-f16.gguf`** in the same folder. Open a **new** terminal, run `magent` — you should see **Coder model ready** and **Vision model ready**.

### C — LM Studio only (alternative)

1. Start **LM Studio** on `http://127.0.0.1:1234` and load a **tool-capable** coding model.
2. Do **not** set `MAGENT_LLAMA_SERVER` / `MAGENT_LLAMA_MODEL`.
3. Run `magent` from the project directory (or `magent -w "D:\path"`).

**Auto project analyze** is off by default — use `/project analyze` when you want a memory refresh.

## Keys (Textual UI)

| Action | Key |
|--------|-----|
| Quit | **Ctrl+Shift+Q** or `/exit` |
| Copy log (selection or all) | **Ctrl+C** on selection; **Ctrl+Shift+A** copy all |
| Follow latest log line | **End** / **Ctrl+End** in log (after scrolling up to read) |
| Attach clipboard image | **F2**, **Ctrl+Shift+V**, or `/attach` (Win+Shift+S → Copy first) |
| Toggle sidebar | **F3** |

`Ctrl+Q` is often captured by VS Code / Cursor — use **Ctrl+Shift+Q**.

Scrolling **up** in the log keeps your place; new lines only auto-scroll when you are already at the bottom.

## Screenshots (text-only coder)

1. Attach image (clipboard).
2. **Describe only** — e.g. “describe the image” → vision summary in text, no project scan.
3. **Fix from screenshot** — e.g. “accordion broken when collapsed — fix it” → vision summary + **edit tools**.

Check **`/status`** for `Vision bridge: … @ http://127.0.0.1:8081`.

## After a turn

- **`/undo`** — revert all file changes from the **last** turn (backups stack).
- **`/rollback path`** — restore one file to its latest backup.
- **`/settings`** — toggle gates and smoke; saved in `magent/.local-agent/ui_settings.json`.
- **`/serverlog`** — coder llama log; **`/serverlog vision`** — VLM llama log.

Long-form setup: [SETUP_GUIDE.html](../SETUP_GUIDE.html). Llama + vision detail: [LLAMA_SERVER.md](LLAMA_SERVER.md).
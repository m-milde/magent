# Browser smoke (mAgent-owned)

## Design

mAgent is **standalone**: browser checks use **Playwright installed in the mAgent virtualenv**, not in the user’s project folder.

| Layer | Location | Purpose |
|-------|----------|---------|
| **Built-in web smoke** | `tools/builtin_web_smoke.py` | After HTML/CSS/JS edits, serves `index.html` from the workspace and checks load errors, optional `#theme-toggle` behavior |
| **Optional hooks** | Workspace `.local-agent/verify.yaml` | Extra commands only when you need them (`npm test`, `pytest`, etc.) |
| **Legacy example** | `docs/examples/playwright-smoke/` | Old “copy into project” pattern — **not required** anymore |

## One-time setup (mAgent folder only)

```powershell
cd E:\work\magent
.\.venv\Scripts\pip install -r requirements.txt
.\.venv\Scripts\python -m playwright install chromium
```

`run.bat` creates the venv and installs Python deps; run the `playwright install` line once (or use `/doctor` — it reports if Chromium is missing).

## Config (`config.py`)

| Setting | Default | Meaning |
|---------|---------|---------|
| `BUILTIN_WEB_SMOKE_ENABLED` | `True` | Run smoke when web files were edited and `index.html` exists |
| `BUILTIN_WEB_SMOKE_SKIP_UNAVAILABLE` | `True` | Skip (don’t block) if Playwright/Chromium not installed yet |

## When it runs

After syntax + web coherence gates, if any touched file is `.html` / `.css` / `.js` and the workspace has `index.html`:

1. mAgent starts a tiny static server on a free localhost port.
2. Chromium (headless) loads the page.
3. Fails on HTTP error, JS `pageerror`, broken theme toggle (if `#theme-toggle` exists).

No `package.json` or `node_modules` in the user project.

## Optional `verify.yaml`

Use only for **extra** checks mAgent does not know about. You can remove `playwright-smoke` / `npm run test:smoke` from user repos that relied on the old template.

# Headless one-shot runs (smoke / regression)

Use **`scripts/agent_e2e_run.py`** to drive mAgent like a scripted user: one prompt, captured tool log, card/HTML checks, optional retry.

## Requirements

- LM Studio running with a **tool-capable** model (e.g. `qwen/qwen3.5-9b` on 4 GB GPU).
- Project path via **`-w`** (or launch from project folder so `MAGENT_START_DIR` is set).

## Example (static site with cards)

```powershell
cd C:\projects\my-site
python C:\tools\magent\scripts\agent_e2e_run.py `
  -w "C:\projects\my-site" `
  --model "qwen/qwen3.5-9b" `
  --expect-delta 2 `
  --auto-retry `
  "Add two more cards inside .card-container in index.html. read_file with line_numbers, then edit_file."
```

## Flags

| Flag | Meaning |
|------|---------|
| `--min-cards N` | Fail exit code if fewer than N `div.card` in `index.html` |
| `--expect-delta N` | Fail if card count did not increase by N |
| `--auto-retry` | One extra turn nudging `edit_file` if disk unchanged |
| `--auto-fix` | Last resort: insert placeholder cards (for CI only) |

Report written to **`<workspace>/.local-agent/e2e_last_run.json`**.

## Limits

- Still runs the **real** local LLM — slow on small GPUs (Gemma e4b often 5–15+ minutes per turn).
- This is **not** wired into the Textual UI; use it for automation/CI, not day-to-day chat.
- Auto-fix does **not** replace fixing the agent/model; it only unblocks scripted smoke tests.
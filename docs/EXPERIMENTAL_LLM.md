# LLM tuning (experimental)

All flags below are **off by default** except where noted. Override with environment variables or `/settings` (persists in `magent/.local-agent/ui_settings.json`).

| Env var | Default | Meaning |
|---------|---------|---------|
| `MAGENT_LLM_HTTP_RETRIES` | `3` | Transient HTTP retries (timeout, connection reset, 5xx) |
| `MAGENT_LLM_HTTP_RETRY_BASE_SEC` | `1.5` | Exponential backoff base (seconds) |
| `MAGENT_MODEL_PROFILES` | on (`1`) | Qwen/Gemma/DeepSeek prompt add-ons + optional temperature |
| `MAGENT_EDIT_FILE_RELAXED` | on (`1`) | Whitespace-tolerant `edit_file` when exact match fails |
| `MAGENT_LLM_JSON_TOOLS` | **off** (`0`) | Set `strict: true` on tool schemas (LM Studio support varies) |
| `MAGENT_SMOKE_DEV_SERVER` | **off** (`0`) | Vite/Next: `npm run dev` + Playwright probe (needs **FULL** shell + `npm` on PATH) |
| `MAGENT_SMOKE_DEV_TIMEOUT_SEC` | `50` | Wait for dev server URL before smoke |
| `MAGENT_AUDIT_LOG` | on (`1`) | JSONL audit at `magent/logs/magent-audit.jsonl` |

## JSON tools (item 6)

`MAGENT_LLM_JSON_TOOLS=1` enables **experimental** strict function schemas in `core/llm_tools_mode.py`. Some LM Studio builds/models ignore or reject this — if tool calls break, set it back to `0` or toggle **Strict tool JSON** off in `/settings`.

## Model profiles

Profiles live in `core/model_profiles.py`. Add a new entry or extend `_match_key()` — no changes to `execution_loop.py` required.
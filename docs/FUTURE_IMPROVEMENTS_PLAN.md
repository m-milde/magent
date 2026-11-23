# mAgent — future improvements plan (from Claude review + current state)

Source: [`Claude-suggestions.txt`](archive/Claude-suggestions.txt) (static review, Nov 2026), cross-checked against this repo.  
**Philosophy to keep:** prove changes on disk; gates over model prose; local-first on 4 GB GPUs.

---

## Already done (since that review — do not re-plan)

| Area | Status |
|------|--------|
| LM HTTP retries + early-cancel `progress` bug | `core/llm_retry.py`, `core/llm_chat.py` |
| Model prompt profiles (Qwen/Gemma/…) | `core/model_profiles.py` |
| Relaxed `edit_file` | `EDIT_FILE_RELAXED_MATCH` |
| Syntax/delivery/… gates extracted | `core/turn_gates.py` (+ web smoke + verify) |
| Project gate profiles (Tier 2) | `core/project_profile.py` — static vs Vite/Next delivery + smoke |
| `read_file` `next_start_line` + atomic `chmod` preserve | `tools/filesystem.py` |
| Web smoke / verify in `turn_gates` | `run_web_smoke_gate`, `run_verify_gate` |
| Missing `index.html` on page tasks | `delivery_gate_issues` |
| Smoke max-retry → soft complete (not hard error) | `execution_loop` |
| Auto-analyze on start | **Off** by default (`MAGENT_AUTO_ANALYZE`) |
| Modal UI (compact, theme buttons) | `ConfirmScreen` / `BusyPromptScreen` |
| **P0-1 `DeliveryGateReport` import** | Fixed (was `NameError` on successful edit turns) |
| Tier 0 (T0-1…T0-4) | Classic UI kwarg, vision default off, pytest CI, resume/read-only |
| Tier 1 (partial) | Context/max_tokens, syntax FP, think-strip persist, git commit, loop nudge, relaxed edit ambiguity, `core/openai_client` |

---

## Worth doing — prioritized tiers

### Tier 0 — Same day (stability / false failures)

**Goal:** nothing breaks after a good edit; CI and defaults match docs.

| ID | Item | Why | Effort |
|----|------|-----|--------|
| T0-1 | **Classic UI `llm_wait_start` signature** | `--classic` crashes on first LLM call (`context_tokens_est` kwarg) | S |
| T0-2 | **Default `BUILTIN_WEB_SMOKE_VISION_REQUIRED_ON_WEB_EDIT = False`** | Docs use Qwen text models; current default forces vision failure + modal every web edit | S |
| T0-3 | **CI: pytest** | Several tests use `tmp_path` / pytest — unittest discover skips them | S |
| T0-4 | **Resume + `--read-only`** | Stored session can override CLI read-only → accidental FULL | S |
| T0-5 | **Smoke complete UX** | Done; verify with one static-site test run | — |

**Acceptance:** `unittest` + `pytest` green; classic + textual start; one full edit turn completes without `Unexpected agent error`; HTML edit with Qwen no vision wall.

---

### Tier 1 — Week 1 (trustworthy gates)

**Goal:** fewer false gate retries on real projects; context fits 8k–12k LM Studio windows.

| ID | Item | Why | Effort |
|----|------|-----|--------|
| T1-1 | **Syntax gate false positives** | `---` in YAML/MD; naive `(` balance on Python; per-line HTML parser; `esbuild --bundle` on JSX; ESM `node --check` | L |
| T1-2 | **Context sizing for small ctx** | Use loaded context length from LM Studio; clamp `max_tokens` ≈ ctx/4; cache model metadata; trim to real window | M |
| T1-3 | **Strip think/reasoning before persist** | `</think>` blocks bloat history on Qwen-class models | M |
| T1-4 | **OpenAI client `max_retries=0`** | Avoid 2× OpenAI + 3× `llm_retry` × 900s hangs | S |
| T1-5 | **`git_commit` staging safety** | `git status -z`, quoted paths, no `dir/` porcelain traps; block `.env` | M |
| T1-6 | **Protected paths: one model** | Block vs confirm — align rename/move/delete with write tools | M |
| T1-7 | **Relaxed `edit_file` ambiguity** | Relaxed match should refuse multiple matches like exact mode | S |

**Acceptance:** Nebula/CSS project passes syntax without MD/YAML noise; 8k context model no overflow mid-turn; session JSON smaller after long Qwen runs.

---

### Tier 2 — Week 2–3 (predictable across project types)

**Goal:** not every repo treated as static `index.html` site.

| ID | Item | Why | Effort |
|----|------|-----|--------|
| T2-1 | **Project profiles (gates)** | **Done** — `core/project_profile.py` | L |
| T2-2 | **Web smoke scope** | **Done** — static skip + optional `MAGENT_SMOKE_DEV_SERVER=1` (`tools/web_smoke_dev.py`) | L |
| T2-3 | **Contrast / smoke fixtures** | **Done** — static-web only for `.card` contrast + `#theme-toggle` | M |
| T2-4 | **`read_file` pagination** | **Done** — `next_start_line` + mid-slice hint | M |
| T2-5 | **CRLF + file mode on atomic write** | **Done** — `chmod` preserve on replace | S |
| T2-6 | **Loop guard softening** | **Done** (stability batch) | S |
| T2-7 | **FakeLLM / loop harness** | **Done** — `tests/harness/` + delivery retry loop test | L |
| T2-8 | **Finish gate extraction** | **Done** — web smoke + verify in `turn_gates.py` | M |
| T2-9 | **UI protocol test** | **Done** — `interface/ui_protocol.py` + contract tests | S |

**Acceptance:** Vite task in a Vite project doesn’t demand root `index.html`; a static site still gets delivery + smoke; one automated loop test in CI.

---

### Tier 3 — Professional / hygiene (ongoing)

| ID | Item | Notes |
|----|------|--------|
| T3-1 | **CI Windows matrix** | **Done** — `ubuntu-latest` + `windows-latest` in test workflow |
| T3-2 | **Deps: pin + extras** | **Done** — `pyproject.toml` pins + `[web]` / `[dev]` extras |
| T3-3 | **Logging + audit** | **Done** — rotating `magent.log` + JSONL tool audit |
| T3-4 | **Repo cleanup** | **Done** — `SUGGESTIONS*.md` → `docs/archive/`, `.gitignore` egg-info |
| T3-5 | **Docs drift** | **Done** — [QUICKSTART.md](QUICKSTART.md) tracks `run.bat` + Ctrl+Shift+Q |
| T3-6 | **`.local-agent/.gitignore`** | **Done** — `ensure_project_memory` writes `*`; repairs weak files |
| T3-7 | **Secrets in read/search** | **Done** — `read_file` blocks `.env*` |
| T3-8 | **Offline npx** | **Done** — `npx --no-install` for tsc/esbuild/eslint |
| T3-9 | **`/undo` turn** | **Done** — `/undo` + `BackupStore.undo_changes_from` |
| T3-10 | **Project memory paths** | **Done** — `last_turn_touched` in history |
| T3-11 | **Settings import drift** | **Done** — `textual_app` reads `config` at use time |
| T3-12 | **i18n gate heuristics** | **Done** — `core/intent_signals.py` (paths, HTML/DOM snippets, EN+EU+BG cues) |

---

## Defer or skip (low ROI for your focus)

| Suggestion | Decision |
|------------|----------|
| Cloud fallback, IDE extension, embeddings | Already on ROADMAP “deferred” |
| Docker/WSL sandbox for shell | Document FULL risk only unless you need enterprise |
| License change | Product decision, not engineering |
| Text tool-call fallback parser | Only if Qwen `<tool_call>` text mode becomes default |
| Workspace lock file | Nice when running two agents; not urgent solo |
| macOS `run.sh` | When you actually ship cross-platform |

---

## Suggested execution order (4-week sketch)

```mermaid
gantt
    title mAgent improvements (indicative)
    dateFormat  YYYY-MM-DD
    section Tier0
    Classic UI + defaults + pytest CI     :t0, 2026-11-24, 2d
    section Tier1
    Syntax gate + context sizing          :t1, after t0, 5d
    History strip + git hardening           :t1b, after t0, 3d
    section Tier2
    Project profiles + smoke scope        :t2, after t1, 7d
    FakeLLM tests + gate extraction       :t2b, after t1, 5d
    section Tier3
    CI Windows + deps + docs              :t3, after t2, 7d
```

**Your immediate focus (static site, 4 GB, Qwen):** Tier 0 + T1-2 + T2-1 (static profile explicit) + T0-2.

---

## How to use this doc

1. Pick a tier; implement top to bottom within the tier.  
2. Update [ROADMAP.md](ROADMAP.md) “Done” when a tier item ships.  
3. Re-read `archive/Claude-suggestions.txt` only for detail on a specific bullet — some claims are stale (see “Already done” table).

---

## Quick verification checklist (before Tier 1)

- [ ] Edit turn completes (no `DeliveryGateReport` error) — **fixed in code; restart mAgent**
- [ ] `python -m pytest tests/` (after T0-3)
- [ ] `run.bat` from a static-site project folder — UI without analyze
- [ ] Design-system prompt → `index.html` + smoke Allow/Deny with themed modal
# mAgent improvement roadmap (trust + local-first)

Positioning: **local LM Studio agent that proves disk changes** — not a Cursor IDE clone.

## Done (this program)

| Item | Notes |
|------|--------|
| Delivery gate | Named paths, index.html, byte hash |
| Read-before-edit | Block blind `edit_file` |
| HTML / DOM smoke | Multi-page, lint, flex orphans |
| Completion panel | Files + gate status + path cross-check |
| Vision policy | Config for small GPU |
| [RELIABLE_STATIC_WEB.md](RELIABLE_STATIC_WEB.md) | 4 GB playbook |
| **`apply_patch` tool** | Unified-diff style surgical edits |
| **Project rules** | `.local-agent/rules.md`, `AGENTS.md`, `.cursorrules` in system prompt |
| **`/status` v2** | Vision hint, trust gates flags, web smoke |
| **Typecheck gate** | `tsc --noEmit` when TS/TSX touched + tsconfig |
| **`outline_file` tool** | Lightweight symbols (HTML/CSS/JS) — no component catalog |
| **Turn budget warnings** | Activity note when iterations run low |
| **Golden trust tests** | Patch + delivery fixtures |
| **ESLint in syntax gate** | Touched `.js`/`.ts` when project has eslint config |
| **Edit preview (opt-in)** | `MAGENT_EDIT_PREVIEW=1` — diff + Apply/Reject before disk write |
| **Chat `/settings`** | List/toggle options; persists `ui_settings.json` (sidebar UI reverted) |
| **LM HTTP retries** | Transient LM Studio errors — `core/llm_retry.py` |
| **Model profiles** | Per-family prompt/temperature — `core/model_profiles.py` |
| **Relaxed edit_file** | `MAGENT_EDIT_FILE_RELAXED` — whitespace-tolerant matches |
| **Turn gates module** | Syntax/delivery/… — `core/turn_gates.py` |
| **Missing index.html delivery** | Page tasks cannot pass on css/js only |
| **Experimental strict tools** | `MAGENT_LLM_JSON_TOOLS=0` default — see [EXPERIMENTAL_LLM.md](EXPERIMENTAL_LLM.md) |

## Next (not in this batch — intentional)

| Item | Why deferred |
|------|----------------|
| Optional cloud fallback | Needs API keys, billing, security review |
| VS Code / Cursor extension | Separate repo, large surface |
| Local embeddings index | VRAM + dependency weight on 4 GB |
| Full IDE-style diff viewer | Basic preview done via `MAGENT_EDIT_PREVIEW` |
| Session replay export | Nice-to-have after status v2 stabilizes |
| Planner → executor split | Two-model flow; needs UX design |

## Principles

1. Verify **paths and bytes**, not widget names.
2. Prefer **patches** over whole-file `edit_file`.
3. **read → patch/edit → gate → completion** every turn.
4. Document honest limits (model size, no built-in IDE).

See [TRUST_AND_VERIFICATION.md](TRUST_AND_VERIFICATION.md).
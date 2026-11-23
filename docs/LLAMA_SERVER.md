# Qwen Coder without LM Studio (one window)

This is a second way to run mAgent. Instead of LM Studio, mAgent starts the model itself with a small program called **llama-server** (part of llama.cpp). You open **one** terminal, type `magent`, and that is it.

**Why use it?** Qwen **Coder** models write their tool calls in a format LM Studio often does not understand, so mAgent cannot edit files with them. llama-server understands that format.

**LM Studio is still useful** — but only to **download** the model file. You do not need it running while you work.

---

## What you need

- A PC with **at least 24 GB of RAM** (32 GB is better) for Qwen3-Coder-30B. With 16 GB, use a smaller model such as Qwen2.5-Coder-7B.
- About **18 GB of free disk space** for the model file.
- mAgent already installed (see [QUICKSTART.md](QUICKSTART.md)).

---

## One-time setup

### Step 1 — Download llama.cpp

1. Open <https://github.com/ggml-org/llama.cpp/releases> and click the newest release.
2. Under **Assets**, download **both** files:
   - `llama-…-bin-win-cuda-12.4-x64.zip`
   - `cudart-llama-bin-win-cuda-12.4-x64.zip`

   No NVIDIA graphics card? Download `llama-…-bin-win-vulkan-x64.zip` instead.

   Older NVIDIA cards (GTX 10xx, e.g. 1050 Ti) need the **cuda-12.x** files — the **cuda-13** files do not support them. Do **not** take the plain `…-bin-win-cpu-x64.zip`: it never uses the graphics card.
3. Unzip **both** into the **same** folder, for example `C:\llama`.
4. Check that it works. Open PowerShell and type:

   ```powershell
   C:\llama\llama-server.exe --version
   ```

   You should see a version number. Then check that it sees your graphics card:

   ```powershell
   C:\llama\llama-server.exe --list-devices
   ```

   It should list `CUDA0` (or `Vulkan0`) with your card's name. `(none)` means you have the CPU-only files — download the CUDA zips again.

### Step 2 — Download the model in LM Studio

1. Open LM Studio and search for **Qwen3-Coder-30B-A3B-Instruct-GGUF**.
2. Pick the one from **unsloth** and download the **Q4_K_S** (or **Q4_K_M**) version.
3. When the download is finished, **close LM Studio**. It would otherwise use memory the model needs.

> Do not delete the model in LM Studio later — mAgent reads the same file.

### Step 3 — Find where the model file is

Copy this into PowerShell and press Enter:

```powershell
Get-ChildItem -Recurse -Filter "*Coder*.gguf" "$env:USERPROFILE\.lmstudio\models" | Select-Object FullName
```

It prints the full path of the file. It usually looks like this:

```
C:\Users\YOUR-NAME\.lmstudio\models\unsloth\Qwen3-Coder-30B-A3B-Instruct-GGUF\Qwen3-Coder-30B-A3B-Instruct-Q4_K_S.gguf
```

Nothing printed? Open LM Studio → **My Models** to see which folder it uses.

### Step 4 — Tell mAgent where the two files are

Run these two lines in PowerShell. Replace the paths with **your** paths from Step 1 and Step 3:

```powershell
setx MAGENT_LLAMA_SERVER "C:\llama\llama-server.exe"
setx MAGENT_LLAMA_MODEL "C:\Users\YOUR-NAME\.lmstudio\models\unsloth\Qwen3-Coder-30B-A3B-Instruct-GGUF\Qwen3-Coder-30B-A3B-Instruct-Q4_K_S.gguf"
```

Then **close every PowerShell window** and open a new one. Windows only gives new windows the new settings.

---

## Every day

1. Open **one** PowerShell window in your project folder.
2. Type `magent` (or `C:\tools\magent\run.bat -w "C:\projects\my-site"`).
3. Wait a few seconds. You will see:

   ```
   [mAgent] Starting llama-server with Qwen3-Coder-30B-A3B-Instruct-Q4_K_S.gguf …
   [mAgent] Loading the model (first start can take a minute) …
   [mAgent] Model ready.
   ```

4. mAgent opens. The sidebar says **Connection: llama-server online** and the model name contains **qwen3-coder**.
5. Work as usual. While the model works, the status bar shows what it is doing:
   - **Reading prompt 45% (3.1k/6.9k tok)** — the model is reading your task and the project context (like "Processing prompt" in LM Studio).
   - **~120 out · 9.5 tok/s** — the model is writing its answer.
   - When it finishes, a line like `llama-server — 312 tok · 41.0s · 9.4 tok/s · TTFT 8.2s · prompt 180 tok/s` shows the exact speeds.
   - Type **`/serverlog`** (or `/serverlog 80`) to see the server's own log, even while the model is busy.
6. Quit with **Ctrl+Shift+Q** (or `/exit`). The model stops too and your memory is free again. Closing the window with the **X** also stops it.

That is all — no LM Studio, no second window.

---

## If something goes wrong

| What you see | What to do |
|--------------|------------|
| `llama-server not found` | The path in Step 4 is wrong. Run Step 4 again with the correct path to `llama-server.exe`. |
| `Model file not found` | The model path is wrong, or the model was deleted in LM Studio. Redo Step 3 and Step 4. |
| `llama-server stopped while loading` | mAgent shows the last lines of the log. "out of memory" means the model does not fit — close other programs, or lower the context (see below). |
| It starts, but answers are very slow | Normal for the first answer. If it stays slow, see "Make it faster" below. |
| Still uses the old model from LM Studio | You did not open a **new** window after Step 4. Close all PowerShell windows and try again. |
| Want to read the full server log | Open `.local-agent\llama-server.log` inside the mAgent folder, or type `/serverlog` in mAgent. |

### Make it faster or use less memory

mAgent starts llama-server with these settings by default:

```
--jinja --load-mode none -c 16384 -ngl 99 --n-cpu-moe 48 --top-p 0.8 --top-k 20 --repeat-penalty 1.05
```

To change them, set `MAGENT_LLAMA_ARGS` with **all** settings you want (it replaces the whole line, so always keep `--jinja` and `--load-mode none`):

```powershell
setx MAGENT_LLAMA_ARGS "--jinja --load-mode none -c 8192 -ngl 99 --n-cpu-moe 44 --top-p 0.8 --top-k 20 --repeat-penalty 1.05"
```

- **`--load-mode none`** loads the model into memory once. Without it, this model can take up the RAM **twice** and Windows starts swapping to disk, which makes everything very slow.

- **`-c`** is how much text the model can remember at once. Lower (8192) = less memory. Default **16384** is a reasonable balance on 32 GB RAM; **24576** can help long edit sessions if VRAM/RAM stay stable (watch Task Manager).
- **`--n-cpu-moe`** is how much of the model stays in normal RAM instead of the graphics card. Lower = more on the graphics card = faster, but too low gives "out of memory". On a 4 GB card, try 44, then 40.

Open a new window after changing it.

### mAgent chat context (separate from `-c`)

mAgent sizes how much conversation + tool output it keeps from the server’s **n_ctx** (read from llama-server `/props`). On **16k** context you should see about **~11k tokens** of chat budget after defaults (was ~8k).

To push further without changing the model file:

```powershell
setx MAGENT_PROMPT_BUDGET_TOKENS 12000
```

Or raise the server window and mAgent together:

```powershell
setx MAGENT_LLAMA_ARGS "--jinja --load-mode none -c 24576 -ngl 99 --n-cpu-moe 48 --top-p 0.8 --top-k 20 --repeat-penalty 1.05"
setx MAGENT_PROMPT_BUDGET_TOKENS 18000
```

Restart the terminal and mAgent. If steps get slower or llama-server crashes, lower `-c` or the budget. **`/clear`** still trims a huge session instantly.

---

## Go back to LM Studio

Remove the two settings and open a new window:

```powershell
[Environment]::SetEnvironmentVariable("MAGENT_LLAMA_SERVER", $null, "User")
[Environment]::SetEnvironmentVariable("MAGENT_LLAMA_MODEL", $null, "User")
```

mAgent then uses LM Studio on `http://127.0.0.1:1234` again, like before.

---

## For advanced users

- If llama-server is **already running** on the same address, mAgent uses it and does not start or stop it. That way you can still run it by hand in a separate window.
- All settings:

| Setting | Default | Meaning |
|---------|---------|---------|
| `MAGENT_LLAMA_SERVER` | — | Path to `llama-server.exe` (required for this mode) |
| `MAGENT_LLAMA_MODEL` | — | Path to the `.gguf` model file (required for this mode) |
| `MAGENT_LLAMA_ARGS` | see above | Extra llama-server options (replaces the defaults) |
| `MAGENT_LLAMA_START_TIMEOUT_SEC` | `300` | How long to wait for the model to load |
| `MAGENT_LM_STUDIO_HOST` | `http://127.0.0.1:8080` in this mode | Address mAgent talks to |

- The model name shown in mAgent is the file name in lower case. It must contain `qwen` and `coder` so mAgent uses its Qwen Coder prompt profile — the Unsloth file names already do.

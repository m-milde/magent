# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

"""One-off: inject mAgent content into SETUP_GUIDE.html (run from repo root)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent
html_path = ROOT / "SETUP_GUIDE.html"
text = html_path.read_text(encoding="utf-8")

head_fixes = [
    (
        '<meta name="description" content="Offline LM Studio + ComfyUI setup guide: images, sketches, site photos, and Wan 2.2 image-to-video.">',
        '<meta name="description" content="mAgent setup: LM Studio, Python agent, workspace tools, sessions, and full-screen Textual UI — fully local coding assistant.">',
    ),
    ("<title>Local AI Visual Studio — Setup Guide</title>", "<title>mAgent — Setup Guide</title>"),
    (
        "<span class=\"topbar-title\">Setup guide</span>",
        """<div class="topbar-brand">
    <img src="magent.png" alt="" class="topbar-logo" width="112" height="30" decoding="async">
    <span class="topbar-title">mAgent</span>
  </div>""",
    ),
]

hero_old = """<header class="hero">

  <h1>Local AI Visual Studio</h1>

  <p class="lead">LM Studio (Gemma) + ComfyUI on your PC: type an idea and get a PNG; attach a picture and get a real MP4 with <strong>Wan 2.2</strong> image-to-video. Fully offline after downloads.</p>

  <div class="flow" aria-label="Image pipeline">

    <span>Your idea</span><b>→</b>

    <span>Gemma</span><b>→</b>

    <span>ComfyUI</span><b>→</b>

    <span>PNG</span>

  </div>

  <div class="flow" style="margin-top:10px;" aria-label="Video pipeline">

    <span>Reference PNG</span><b>→</b>

    <span>Wan 2.2 I2V</span><b>→</b>

    <span>MP4</span>

  </div>

  <p class="guide-edition">Readable type refresh · E:\\work\\Visual generator · Ctrl+F5</p>

</header>"""

hero_new = """<header class="hero">

  <img src="magent.png" alt="mAgent — local LM Studio coding agent" class="hero-logo" width="320" height="86" decoding="async">
  <h1 class="sr-only">mAgent</h1>

  <p class="lead">Describe what you want in plain English. <strong>LM Studio</strong> drives a local agent that reads your project, edits files, runs PowerShell, and remembers context — no cloud APIs. Works alongside your existing <strong>ComfyUI</strong> image pipeline.</p>

  <div class="flow" aria-label="Agent pipeline">

    <span>Your task</span><b>→</b>

    <span>mAgent</span><b>→</b>

    <span>LM Studio</span><b>→</b>

    <span>Tools</span><b>→</b>

    <span>Your files</span>

  </div>

  <p class="guide-edition">Install root · your-clone/magent · Open this file in a browser · Ctrl+F5 to refresh</p>

</header>"""

toc_old_start = '    <nav class="toc-nav" id="toc-nav">'
toc_old_end = "    </nav>"
toc_new = """    <nav class="toc-nav" id="toc-nav">

      <a href="#overview">Overview</a>

      <div class="toc-group">
        <div class="toc-group-label">Setup (1–7)</div>
        <a href="#step-1" class="toc-indent">1. LM Studio</a>
        <a href="#step-2" class="toc-indent">2. Python &amp; venv</a>
        <a href="#step-3" class="toc-indent">3. Install agent</a>
        <a href="#step-4" class="toc-indent">4. Pick a model</a>
        <a href="#step-5" class="toc-indent">5. First run</a>
        <a href="#step-6" class="toc-indent">6. Workspace &amp; memory</a>
        <a href="#step-7" class="toc-indent">7. Backup folder</a>
      </div>

      <div class="toc-group">
        <div class="toc-group-label">Daily use</div>
        <a href="#daily">Every day</a>
        <a href="#ui-modes">UI modes</a>
        <a href="#commands">Slash commands</a>
        <a href="#permissions">Permissions</a>
      </div>

      <div class="toc-group">
        <div class="toc-group-label">Workflows</div>
        <a href="#agent-tasks">Example tasks</a>
        <a href="#packages">Package installs</a>
        <a href="#sessions">Sessions &amp; rollback</a>
        <a href="#git-memory">Git &amp; memory</a>
        <a href="#troubleshoot">Troubleshooting</a>
      </div>

    </nav>"""

main_new = r'''
  <div class="card" id="overview">

    <h2 class="card-title">What you need</h2>

    <p>Install root on this PC: <code>your-clone/magent</code> (no spaces in the path — e.g. <code>E:\work\magent</code>).</p>

    <div class="tools">
      <div class="tool"><b>Windows 10 / 11</b><small>64-bit · Windows Terminal recommended</small></div>
      <div class="tool"><b>Python 3.11+</b><small>3.12 tested · from python.org or Microsoft Store</small></div>
      <div class="tool"><b>LM Studio</b><small>Local server on port <code>1234</code></small></div>
      <div class="tool"><b>Tool-capable LLM</b><small>Qwen 2.5 Coder, etc. · Gemma may be weak on tools</small></div>
    </div>

    <h3>How this fits your other local AI</h3>
    <p class="muted">Your <code>E:\work\Visual generator</code> setup uses LM Studio + ComfyUI for images. <b>mAgent</b> reuses the same LM Studio server pattern but talks to your <b>source projects</b> (websites, apps, scripts) instead of ComfyUI.</p>

    <div class="table-wrap">
    <table>
      <thead><tr><th scope="col">Component</th><th scope="col">Role</th></tr></thead>
      <tbody>
      <tr><td><code>main.py</code></td><td>Starts the agent (Textual UI by default)</td></tr>
      <tr><td><code>run.bat</code></td><td>Creates venv if needed, then launches</td></tr>
      <tr><td><code>http://127.0.0.1:1234</code></td><td>LM Studio OpenAI-compatible API</td></tr>
      <tr><td>Your project folder</td><td>Workspace — all file tools stay inside it</td></tr>
      </tbody>
    </table>
    </div>

  </div>

  <section class="card step" id="step-1" data-step="1">
    <h2>1 — Install and start LM Studio</h2>
    <ol>
      <li>Install <a href="https://lmstudio.ai/" target="_blank" rel="noopener">LM Studio</a> if you do not already use it for ComfyUI prompts.</li>
      <li>Download a <b>chat</b> model that supports <b>function / tool calling</b> (try Qwen 2.5 Coder 7B or similar).</li>
      <li>Open LM Studio → <b>Local Server</b> tab → start the server (default <code>http://127.0.0.1:1234</code>).</li>
      <li>Load your chosen model in LM Studio so the first agent request is faster.</li>
    </ol>
    <h2 style="font-size:1.35rem;margin:0 0 12px">2 — Install and start LM Studio</h2>
    <div class="note">The agent never calls the cloud. If LM Studio is offline, the app exits with a clear error.</div>
    <a class="btn" href="https://lmstudio.ai/" target="_blank" rel="noopener">LM Studio ↗</a>
  </section>

  <section class="card step" id="step-2" data-step="2">
    <h2>2 — Python and virtual environment</h2>
    <ol>
      <li>Install Python 3.11+ and enable <b>Add python.exe to PATH</b> during setup.</li>
      <li>Open PowerShell and verify:</li>
    </ol>
    <div class="code"><button type="button" class="copy">Copy</button><pre>python --version</pre></div>
    <p>The repo includes a script that creates <code>.venv</code> on first run. You can also create it manually:</p>
    <div class="code"><button type="button" class="copy">Copy</button><pre>cd "your-clone/magent"
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt</pre></div>
    <div class="tip">If PowerShell blocks scripts: <code>Set-ExecutionPolicy -Scope CurrentUser RemoteSigned</code></div>
  </section>

  <section class="card step" id="step-3" data-step="3">
    <h2>3 — Install the mAgent</h2>
    <p>Project folder (already on this PC):</p>
    <div class="code"><button type="button" class="copy">Copy</button><pre>your-clone/magent</pre></div>
    <ol>
      <li>Activate the venv and install dependencies (if not done):</li>
    </ol>
    <div class="code"><button type="button" class="copy">Copy</button><pre>cd "your-clone/magent"
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt</pre></div>
    <p class="muted">Packages: <code>openai</code> (LM Studio client), <code>rich</code>, <code>prompt_toolkit</code>, <code>textual</code>.</p>
  </section>

  <section class="card step" id="step-4" data-step="4">
    <h2>4 — Choose a model</h2>
    <p>List models LM Studio exposes (same idea as <code>gemma_to_comfyui.py --list-llms</code>):</p>
    <div class="code"><button type="button" class="copy">Copy</button><pre>curl http://127.0.0.1:1234/v1/models</pre></div>
    <p>At runtime use <code>/model</code> in the agent, or pass <code>-m partial-name</code> when starting:</p>
    <div class="code"><button type="button" class="copy">Copy</button><pre>python main.py -m qwen -w "E:\work\MyProject"</pre></div>
    <div class="warn"><b>Tool calling required.</b> If the model only chats and never uses tools, switch to a coder model in LM Studio.</div>
  </section>

  <section class="card step" id="step-5" data-step="5">
    <h2>5 — First run</h2>
    <ol>
      <li>Start LM Studio server (port 1234).</li>
      <li>Run the agent pointing at a real project folder:</li>
    </ol>
    <div class="code"><button type="button" class="copy">Copy</button><pre>cd "your-clone/magent"
.\run.bat -w "E:\work\Local-AI-Test"</pre></div>
    <p>Or double-click <code>run.bat</code> after editing the workspace path inside a shortcut.</p>
    <p>On first open, the agent may print <code>Analyzing project memory…</code> and write files under <code>&lt;workspace&gt;\.local-agent\project_memory\</code>.</p>
    <h3>Smoke test</h3>
    <p>Type: <i>List the top-level files in this project and summarize what it is.</i></p>
    <div class="tip">You should see tool calls like <code>list_directory</code> or <code>project_tree</code> in the log — not invented file lists.</div>
  </section>

  <section class="card step" id="step-6" data-step="6">
    <h2>6 — Workspace and project memory</h2>
    <p><b>Workspace</b> = the only directory the agent may modify. Change it with:</p>
    <div class="code"><button type="button" class="copy">Copy</button><pre>/workspace E:\work\MyWebsite</pre></div>
    <p><b>Project memory</b> (per workspace):</p>
    <ul>
      <li><code>.local-agent/project_memory/overview.md</code> — purpose, stack</li>
      <li><code>architecture.md</code>, <code>conventions.md</code>, <code>dependencies.md</code>, <code>decisions.md</code></li>
    </ul>
    <p>Refresh anytime:</p>
    <div class="code"><button type="button" class="copy">Copy</button><pre>/project analyze</pre></div>
    <p><b>Global preferences</b> (all projects): <code>your-clone/magent\.local-agent\global_memory.md</code> — view with <code>/memory</code>.</p>
  </section>

  <section class="card step" id="step-7" data-step="7">
    <h2>7 — Keep a backup copy</h2>
    <p>Copy the whole <code>magent</code> folder to a USB or cloud drive after setup. Optional: zip <code>.venv</code> is large — backing up <code>requirements.txt</code> + source is enough; recreate venv with <code>pip install -r requirements.txt</code>.</p>
    <p>Per-edit file backups live in <code>your-clone/magent\backups\</code> (hashed by workspace). Use <code>/history</code>, <code>/diff path</code>, <code>/rollback path</code>.</p>
  </section>

  <h2 class="section-title" id="daily">Every day</h2>
  <div class="card">
    <ol>
      <li>Start <b>LM Studio</b> → enable local server.</li>
      <li>Open PowerShell → <code>cd "your-clone/magent"</code> → <code>.\run.bat -w "your project"</code></li>
      <li>Describe tasks in natural language or use slash commands (see below).</li>
      <li>Use <code>/permissions</code> to cycle modes before asking for shell commands.</li>
      <li><code>Ctrl+Q</code> quit (Textual UI) · session auto-saves under <code>sessions\</code>.</li>
    </ol>
    <div class="code"><button type="button" class="copy">Copy</button><pre>.\run.bat -w "E:\work\MySite"
python main.py --resume abc123def456</pre></div>
  </div>

  <h2 class="section-title" id="ui-modes">UI modes</h2>
  <div class="card">
    <div class="table-wrap"><table>
      <tr><th>Mode</th><th>How to launch</th><th>Best for</th></tr>
      <tr><td><b>Textual (default)</b></td><td><code>python main.py</code> or <code>run.bat</code></td><td>Full-screen: sidebar status, scrollable log, modals</td></tr>
      <tr><td><b>Classic Rich</b></td><td><code>python main.py --classic</code></td><td>Inline panels + <code>❯</code> prompt (like early builds)</td></tr>
    </table></div>
    <p><b>Textual keys:</b> <code>F1</code> help · <code>Ctrl+L</code> clear log · <code>Ctrl+Q</code> quit</p>
    <p><b>Flags:</b> <code>--no-analyze</code> skip startup scan · <code>--analyze</code> force memory rebuild · <code>--read-only</code> inspect only</p>
  </div>

  <h2 class="section-title" id="commands">Slash commands</h2>
  <div class="card">
    <div class="table-wrap"><table>
      <tr><th>Command</th><th>Action</th></tr>
      <tr><td><code>/help</code></td><td>Command list</td></tr>
      <tr><td><code>/model</code> · <code>/model 2</code></td><td>List or switch LM Studio model</td></tr>
      <tr><td><code>/workspace [path]</code></td><td>Show or change project root</td></tr>
      <tr><td><code>/permissions</code></td><td>Cycle read-only → edit → full</td></tr>
      <tr><td><code>/project analyze</code></td><td>Re-scan project memory</td></tr>
      <tr><td><code>/memory</code></td><td>Global + project memory preview</td></tr>
      <tr><td><code>/sessions</code> · <code>/resume id</code> · <code>/new</code></td><td>Session management</td></tr>
      <tr><td><code>/history</code> · <code>/diff</code> · <code>/rollback</code></td><td>Backups</td></tr>
      <tr><td><code>/doctor</code> · <code>/smoke</code></td><td>LM Studio, model hints, Playwright, toolchain</td></tr>
      <tr><td><code>/clear</code> · <code>/status</code> · <code>/exit</code></td><td>Chat / info / quit</td></tr>
    </table></div>
  </div>

  <h2 class="section-title" id="advanced">Advanced (optional)</h2>
  <div class="card">
    <p><b>Large files:</b> the agent can call <code>read_file</code> with <code>start_line</code> / <code>end_line</code> so context stays small.</p>
    <p><b>Context:</b> long chats are trimmed automatically (old tool output shrunk first). Status bar may warn when near the limit — use <code>/clear</code> if the model forgets earlier steps.</p>
    <p><b>LM Studio URL/key:</b> set <code>MAGENT_LM_STUDIO_HOST</code> or <code>MAGENT_LM_STUDIO_API_KEY</code> before <code>run.bat</code> if not using default <code>127.0.0.1:1234</code>.</p>
    <p><b>Developers:</b> <code>python -m unittest discover -s tests</code> · see <code>IMPROVEMENTS.md</code> for roadmap (macOS support deferred).</p>
  </div>

  <h2 class="section-title" id="permissions">Permissions</h2>
  <div class="card">
    <div class="table-wrap"><table>
      <tr><th>Mode</th><th>Files</th><th>Shell</th></tr>
      <tr><td>read_only</td><td>List, read, search, git read</td><td>No</td></tr>
      <tr><td>edit (default)</td><td>+ write, edit, create, delete (confirm)</td><td>No</td></tr>
      <tr><td>full</td><td>Same as edit</td><td>PowerShell in workspace via <code>run_terminal</code></td></tr>
    </table></div>
    <div class="warn">Deletes, <code>git commit</code>, risky shell, and <b>package installs</b> always show a confirmation prompt. In <b>full</b> mode, <b>each new</b> shell command also asks Allow/Deny (same exact command is remembered for this session). Set <code>MAGENT_SHELL_CONFIRM_EVERY=0</code> to turn that off — see <code>docs/SHELL_SAFETY.md</code>.</div>
  </div>

  <h2 class="section-title" id="agent-tasks">Example tasks</h2>
  <div class="card">
    <h3>Explore</h3>
    <div class="code"><button type="button" class="copy">Copy</button><pre>Explain this repo structure and main entry points.</pre></div>
    <h3>Edit</h3>
    <div class="code"><button type="button" class="copy">Copy</button><pre>Read index.html and improve the hero section accessibility (headings, alt text).</pre></div>
    <h3>Verify</h3>
    <div class="code"><button type="button" class="copy">Copy</button><pre>After your edits, validate syntax on the Python files you changed.</pre></div>
    <h3>Shell (full mode)</h3>
    <div class="code"><button type="button" class="copy">Copy</button><pre>/permissions
Run npm run build and report errors.</pre></div>
  </div>

  <h2 class="section-title" id="packages">Package install prompts</h2>
  <div class="card">
    <p>When the model runs <code>pip install</code>, <code>npm install</code>, <code>yarn add</code>, or <code>pnpm add</code>, you get a structured review:</p>
    <ul>
      <li>Package manager name</li>
      <li>Each package (or <code>-r requirements.txt</code>)</li>
      <li>Dev vs production · global vs project scope</li>
    </ul>
    <p>Approve with <b>Allow</b> (Textual) or <code>y</code> (classic). Deny stops the tool without breaking the session.</p>
    <div class="note">ComfyUI’s Python is separate (<code>Visual generator\python_embeded</code>). Install Python packages for <b>your app project</b> inside that project’s venv, not inside Comfy’s embed unless you know why.</div>
  </div>

  <h2 class="section-title" id="sessions">Sessions and rollback</h2>
  <div class="card">
    <p>Sessions stored in <code>your-clone/magent\sessions\*.json</code> — conversation + workspace path.</p>
    <div class="code"><button type="button" class="copy">Copy</button><pre>/sessions
/resume a1b2c3d4e5f6
/new</pre></div>
    <p>Before overwriting files, the agent copies prior content to <code>backups\</code> and logs changes in <code>changes.jsonl</code> (survives restart). Restore with <code>/rollback relative\path\file</code>.</p>
    <p><code>/model</code> or <code>/model sync</code> does <b>not</b> start a new task — press <b>Esc</b> if a turn is still running before switching models.</p>
  </div>

  <h2 class="section-title" id="git-memory">Git and memory</h2>
  <div class="card">
    <p>In a git repo the agent can call <code>git_status</code>, <code>git_diff</code>, <code>git_log</code>. <code>git_commit</code> requires your confirmation.</p>
    <p>Ask the agent: <i>Update dependencies.md after reading package.json</i> — it should write under <code>.local-agent/project_memory/</code>.</p>
  </div>

  <h2 class="section-title" id="troubleshoot">If something goes wrong</h2>
  <div class="card">
    <div class="table-wrap"><table>
      <tr><th>Problem</th><th>Fix</th></tr>
      <tr><td>Cannot reach LM Studio</td><td>Start local server in LM Studio; confirm <code>http://127.0.0.1:1234/v1/models</code> in browser.</td></tr>
      <tr><td>Model chats but never uses tools</td><td><code>/doctor</code> for hints · use Qwen2.5-Coder (or similar) · avoid generic “uncensored” chat models in Agent mode.</td></tr>
      <tr><td>Garbled status / schema spam</td><td>Model is not tool-calling — Esc, switch coder model, <code>/clear</code> if needed.</td></tr>
      <tr><td><code>Shell execution requires FULL ACCESS</code></td><td>Type <code>/permissions</code> until mode is <b>full</b>.</td></tr>
      <tr><td>Package install blocked</td><td>You denied the prompt, or command matched a blocked pattern — review and approve if intended.</td></tr>
      <tr><td>Path outside workspace</td><td>Pass paths relative to workspace; do not point tools at <code>C:\</code> outside project.</td></tr>
      <tr><td>Textual UI blank / errors</td><td>Run <code>pip install textual</code> · try <code>python main.py --classic</code>.</td></tr>
      <tr><td>Wrong project edited</td><td>Check sidebar workspace · <code>/workspace</code> · restart with <code>-w</code>.</td></tr>
      <tr><td>Resume session surprises you</td><td>Agent re-reads disk on resume; use <code>/diff</code> before continuing destructive work.</td></tr>
    </table></div>
    <p class="muted">Spec reference: <code>E:\work\Local-AI-Test\local-llm-code-tool.txt</code> · ComfyUI guide: <code>E:\work\Visual generator\SETUP_GUIDE.html</code></p>
  </div>
'''

footer_new = """<footer>

  mAgent · LM Studio · November 2026 ·

  <a href="README.md">README.md</a> ·

  <a href="file:///E:/work/Visual%20generator/SETUP_GUIDE.html">ComfyUI setup guide</a>

</footer>"""

for a, b in head_fixes:
    text = text.replace(a, b)
text = text.replace(hero_old, hero_new)

# Replace TOC nav block
i0 = text.index(toc_old_start)
i1 = text.index(toc_old_end, i0) + len(toc_old_end)
text = text[:i0] + toc_new + text[i1:]

# Replace main
m0 = text.index('  <main id="main-content" class="content">')
m1 = text.index("  </main>", m0)
text = text[:m0] + '  <main id="main-content" class="content">' + main_new + "\n\n  </main>" + text[m1 + len("  </main>") :]

# Replace footer
f0 = text.index("<footer>")
f1 = text.index("</footer>") + len("</footer>")
text = text[:f0] + footer_new + text[f1:]

# Fix duplicate h2 in step-1 (typo in main_new)
text = text.replace(
    '<h2 style="font-size:1.35rem;margin:0 0 12px">2 — Install and start LM Studio</h2>',
    "",
)

html_path.write_text(text, encoding="utf-8")
print("Wrote", html_path)

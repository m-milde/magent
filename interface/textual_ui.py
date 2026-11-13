# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import json
import threading
from datetime import datetime
from typing import TYPE_CHECKING

from rich.markup import escape

from config import ACTIVITY_HEARTBEAT_LOG_SEC

from security.package_install import PackageInstallRequest, format_package_install_prompt

if TYPE_CHECKING:
    from interface.textual_app import MAgentApp


class TextualAgentUI:
    """AgentUI adapter that renders into a Textual RichLog (safe from worker threads)."""

    def __init__(self, app: MAgentApp) -> None:
        self.app = app
        self._llm_elapsed = 0
        self._last_heartbeat_log = 0
        self._last_live_hint = ""
        self._last_logged_hint = ""
        self._last_nudge_bucket = 0

    def _write(self, markup: str) -> None:
        main_tid = getattr(self.app, "_thread_id", None)
        if main_tid is not None and threading.get_ident() == main_tid:
            self.app.write_log(markup)
        else:
            self.app.call_from_thread(self.app.write_log, markup)

    def show_splash(self, **_kwargs) -> None:
        pass  # Textual layout shows status in sidebar

    def user_input_echo(self, text: str) -> None:
        self._write(f"\n[bold cyan]You[/]\n{escape(text)}\n")

    def assistant_message(self, text: str) -> None:
        self._write(f"\n[bold magenta]Agent[/]\n{escape(text)}\n")

    def status(self, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self._write(f"[dim][{ts}] {escape(message)}[/]")

    def begin_turn_activity(self) -> None:
        self.app.call_from_thread(self.app.begin_turn_status)

    def end_turn_activity(self) -> None:
        self.app.call_from_thread(self.app.finish_activity_log)

    def llm_wait_start(self, step: int, model_id: str) -> None:
        self._llm_elapsed = 0
        self._last_heartbeat_log = 0
        self._last_live_hint = ""
        self._last_logged_hint = ""
        self._last_nudge_bucket = 0
        short = model_id if len(model_id) <= 40 else "…" + model_id[-37:]
        msg = f"[cyan]Step {step}[/] · [dim]Waiting for model[/] · {escape(short)}"
        self.app.call_from_thread(self.app.set_activity_busy, True, msg)
        self._activity_line(f"Step {step}: calling LM Studio ({short})")

    def llm_live_preview(self, hint: str, step: int, model_id: str) -> None:
        short = hint if len(hint) <= 100 else hint[:99] + "…"
        self._last_live_hint = short
        bar = f"[cyan]Step {step}[/] · [bold]{escape(short)}[/]"
        self.app.call_from_thread(self.app.set_activity_busy, True, bar)
        if short == self._last_logged_hint:
            return
        self._last_logged_hint = short
        line = self._format_stream_hint(short)
        if line:
            self._activity_line(line)

    def _format_stream_hint(self, hint: str) -> str | None:
        if hint.startswith("Preparing tool(s):"):
            tools = hint.split(":", 1)[-1].strip()
            return f"Model selected tool(s): {tools}"
        if hint == "Reasoning…":
            return "Model reasoning (hidden until complete)…"
        if hint in ("waiting for first tokens…", "Composing response…"):
            return None
        return f"Model output: {hint}"

    def _wait_nudge_line(
        self, elapsed_sec: int, step: int, model_id: str, hint: str
    ) -> str | None:
        """Occasional chat line during long waits — not the same text every 20s."""
        bucket = elapsed_sec // 45
        if bucket <= 0 or bucket == self._last_nudge_bucket:
            return None
        self._last_nudge_bucket = bucket
        tail = model_id.split("/")[-1] if model_id else "model"
        if elapsed_sec < 90:
            return (
                f"LM Studio ({tail}) — {elapsed_sec}s on step {step}; "
                "first token often slow with big context"
            )
        if elapsed_sec < 180:
            return (
                f"Still on step {step} ({elapsed_sec}s) — "
                f"{hint[:70]}{'…' if len(hint) > 70 else ''}"
            )
        return (
            f"Long run {elapsed_sec}s on step {step} — Ctrl+C to stop, "
            "/clear trims context if needed"
        )

    def llm_wait_tick(self, elapsed_sec: int, step: int, model_id: str) -> None:
        self._llm_elapsed = elapsed_sec
        hint = self._last_live_hint or "waiting for first tokens…"
        short = hint if len(hint) <= 80 else hint[:79] + "…"
        bar = f"[cyan]Step {step}[/] · {elapsed_sec}s · [bold]{escape(short)}[/]"
        self.app.call_from_thread(self.app.set_activity_busy, True, bar)
        if elapsed_sec - self._last_heartbeat_log < ACTIVITY_HEARTBEAT_LOG_SEC:
            return
        self._last_heartbeat_log = elapsed_sec
        nudge = self._wait_nudge_line(elapsed_sec, step, model_id, short)
        if nudge:
            self._activity_line(nudge)

    def llm_wait_end(self) -> None:
        if self._last_live_hint:
            self._activity_line(f"Model done — last: {self._last_live_hint}")
        else:
            self._activity_line("Model responded — processing output…")

    def activity_note(self, message: str) -> None:
        self._activity_line(message)

    def _activity_line(self, message: str) -> None:
        ts = datetime.now().strftime("%H:%M:%S")
        self.app.call_from_thread(self.app.append_activity_log, f"[dim][{ts}][/] {escape(message)}")

    def iteration_start(self, n: int) -> None:
        # Step banner is logged once in llm_wait_start (avoid duplicate "Step N…" lines).
        pass

    def tool_call(self, name: str, args: str) -> None:
        try:
            pretty = json.dumps(json.loads(args), indent=2, ensure_ascii=False)
        except json.JSONDecodeError:
            pretty = args
        self._write(f"\n[bold turquoise2]▸ {escape(name)}[/]\n[dim]{escape(pretty)}[/]")

    def tool_result(self, name: str, result: dict) -> None:
        ok = result.get("success", False)
        mark = "✓" if ok else "✗"
        preview = json.dumps(result, indent=2, ensure_ascii=False)
        if len(preview) > 900:
            preview = preview[:900] + "…"
        color = "green" if ok else "red"
        self._write(f"[{color}]{mark} {escape(name)}[/]\n[dim]{escape(preview)}[/]")
        check = result.get("syntax_check")
        if isinstance(check, dict) and check.get("path"):
            valid = check.get("valid")
            path = check.get("path", "")
            if valid is True:
                self._activity_line(f"syntax_check OK — {path}")
            elif valid is False:
                err = check.get("error") or "invalid"
                self._activity_line(f"syntax_check FAIL — {path}: {str(err)[:100]}")
            elif valid is None:
                self._activity_line(f"syntax_check UNKNOWN — {path} (no built-in validator)")

    def verify_gate_summary(self, report) -> None:
        if not hasattr(report, "activity_lines"):
            return
        for line in report.activity_lines():
            self._activity_line(line)

    def syntax_gate_summary(self, report) -> None:
        from tools.verification import SyntaxGateReport

        if not isinstance(report, SyntaxGateReport):
            return
        for line in report.activity_lines():
            self._activity_line(line)

    def stream_token(self, token: str) -> None:
        self._write(escape(token))

    def end_stream(self) -> None:
        self._write("\n")

    def confirm_action(self, reason: str) -> bool:
        return self.app.ask_confirm("Confirm", reason)

    def confirm_package_install(self, req: PackageInstallRequest, reason: str) -> bool:
        body = reason or format_package_install_prompt(req)
        if req.global_install:
            body += "\n\n⚠ GLOBAL / user-site install"
        return self.app.ask_confirm("Package install", body)

    def error(self, message: str) -> None:
        self._write(f"\n[bold red]Error[/] {escape(message)}\n")

    def models_table(self, llms, current: str | None) -> None:
        lines = []
        for i, m in enumerate(llms, 1):
            tags = []
            if m.loaded:
                tags.append("loaded")
            if current and m.id == current:
                tags.append("current")
            lines.append(f"  [{i}] {m.id} ({', '.join(tags)})" if tags else f"  [{i}] {m.id}")
        self._write("[bold]Models[/]\n" + escape("\n".join(lines)))

    def sessions_table(self, rows, current_id: str | None) -> None:
        if not rows:
            self.status("No saved sessions.")
            return
        lines = []
        for r in rows:
            mark = " ◀" if current_id and r.get("id") == current_id else ""
            lines.append(f"{r.get('id')}  {r.get('title','')[:36]}  {r.get('updated_at','')[:19]}{mark}")
        self._write(
            "[bold]Sessions[/] [dim](Ctrl+Shift+A copy log, then /resume id)[/]\n"
            + escape("\n".join(lines))
            + "\n"
        )

    def show_diff(self, text: str) -> None:
        self._write(f"[bold]Diff[/]\n[dim]{escape(text[:6000])}[/]")

    def show_edit_diff(self, info: dict) -> None:
        from config import MAX_EDIT_DIFF_LINES
        from security.diff_format import format_diff_markup, truncate_unified_diff

        path = info.get("path", "?")
        raw = info.get("diff", "")
        if raw in ("(no textual difference)", "(no backup — file was not modified via agent yet)"):
            self.status(f"{path} — {raw}")
            return
        added = int(info.get("lines_added", 0))
        removed = int(info.get("lines_removed", 0))
        body, truncated = truncate_unified_diff(raw, MAX_EDIT_DIFF_LINES, path=path)
        note = " [dim](truncated — use /diff)[/]" if truncated else ""
        header = (
            f"\n[bold turquoise2]{escape(path)}[/] "
            f"[green]+{added}[/] [red]-{removed}[/]{note}\n"
        )
        self._write(header + format_diff_markup(body) + "\n")
        self._activity_line(f"Diff {path} (+{added} -{removed})")

    def show_memory(self, title: str, body: str) -> None:
        preview = body if len(body) < 3500 else body[:3500] + "…"
        self._write(f"[bold]{escape(title)}[/]\n{escape(preview)}\n")

    def help_text(self) -> None:
        self._write(
            "\n[bold underline]Commands[/] (type at the prompt)\n\n"
            "[cyan]/help[/]  [cyan]/doctor[/]  [cyan]/verify[/]  [cyan]/status[/]  "
            "[cyan]/plan[/]  [cyan]/act[/]  "
            "[cyan]/attach[/]  [cyan]/model[/]  [cyan]/workspace[/]  [cyan]/permissions[/]\n"
            "[cyan]/clear[/]  [cyan]/new[/]  [cyan]/sessions[/]  [cyan]/resume[/]  "
            "[cyan]/history[/]\n"
            "[cyan]/diff[/]  [cyan]/rollback[/]  [cyan]/memory[/]  "
            "[cyan]/project[/]  [cyan]/project analyze[/]\n"
            "[cyan]/exit[/]\n\n"
            "[dim]PLAN = outline only; ACT = tools. Images: /attach path or /attach clipboard (VLM required). "
            "Ctrl+Shift+A copy output · F1 help[/]\n"
        )

# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path

from textual import events, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Container, Horizontal, Vertical, VerticalScroll
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import Button, RichLog, Select, Static, TextArea

from config import PermissionMode
from core.execution_loop import AgentSession
from interface.chat_palette import ACCENT, ERROR, FG_DIM, FG_MUTED, SUCCESS, WARN
from interface.commands import CommandResult, handle_slash_command
from interface.textual_ui import TextualAgentUI
from security.diff_format import plain_from_markup
from core.agent_mode import (
    MODE_SELECT_OPTIONS,
    current_mode_key,
    mode_status_line,
    set_agent_mode,
    sidebar_agent_mode_markup,
)
from security.permissions import mode_label


def _set_system_clipboard(text: str) -> None:
    """Best-effort OS clipboard (Windows clip / OSC 52 is separate)."""
    if sys.platform == "win32":
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-Command", "Set-Clipboard -Value $input"],
                input=text,
                text=True,
                timeout=8,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                check=False,
            )
            return
        except OSError:
            pass
    try:
        subprocess.run(
            ["clip"],
            input=text,
            text=True,
            timeout=5,
            shell=True,
            check=False,
        )
    except OSError:
        pass


class PromptTextArea(TextArea):
    """Multiline prompt with word wrap and standard copy/paste (TextArea)."""

    class Submitted(Message):
        """Posted when the user presses Enter (Shift+Enter inserts a newline)."""

        def __init__(self, text_area: "PromptTextArea") -> None:
            self.text_area = text_area
            super().__init__()

        @property
        def value(self) -> str:
            return self.text_area.text

        @property
        def control(self) -> "PromptTextArea":
            return self.text_area

    async def _on_key(self, event: events.Key) -> None:
        key = event.key
        if key == "ctrl+shift+v":
            event.stop()
            event.prevent_default()
            app = self.app
            if hasattr(app, "action_attach_clipboard"):
                app.action_attach_clipboard()
            return
        if key == "enter":
            event.stop()
            event.prevent_default()
            self.post_message(self.Submitted(self))
            return
        if key == "shift+enter":
            event.stop()
            event.prevent_default()
            start, end = self.selection
            self._replace_via_keyboard("\n", start, end)
            return
        await super()._on_key(event)


class ConfirmScreen(ModalScreen[bool]):
    CSS = """
    ConfirmScreen {
        align: center middle;
        background: rgba(0,0,0,0.6);
    }
    #confirm-dialog {
        width: 90%;
        max-width: 88;
        max-height: 75%;
        border: none;
        background: #27272a;
        padding: 1 2;
    }
    #confirm-body {
        height: auto;
        max-height: 18;
        overflow-y: auto;
        margin: 1 0;
        color: #e4e4e7;
    }
    #confirm-buttons {
        height: 3;
        align: center middle;
    }
    """

    def __init__(self, title: str, body: str) -> None:
        super().__init__()
        self._title = title
        self._body = body

    def compose(self) -> ComposeResult:
        with Container(id="confirm-dialog"):
            yield Static(f"[bold]{self._title}[/]", id="confirm-title")
            yield Static(self._body, id="confirm-body", markup=False)
            with Horizontal(id="confirm-buttons"):
                yield Button("Allow", variant="success", id="allow")
                yield Button("Deny", variant="error", id="deny")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.dismiss(event.button.id == "allow")


class MAgentApp(App[None]):
    """Full-screen Textual UI — sidebar + chat (no Unicode box borders)."""

    CSS = """
    Screen {
        background: #09090b;
    }
    Horizontal {
        height: 100%;
    }
    #sidebar {
        width: 40;
        min-width: 32;
        max-width: 48;
        border: none;
        background: #18181b;
        padding: 1 2;
    }
    #sidebar-title {
        text-style: bold;
        padding-bottom: 1;
    }
    #status-sidebar {
        color: #a1a1aa;
    }
    #main-pane {
        width: 1fr;
        height: 100%;
        border: none;
        background: #09090b;
    }
    #main-header {
        height: auto;
        min-height: 1;
        padding: 1 2 0 2;
        background: #18181b;
        color: #71717a;
        border: none;
        width: 100%;
    }
    #activity-status {
        width: 100%;
        padding: 0 2 1 2;
        color: #a1a1aa;
        background: #18181b;
    }
    #chat-stack {
        height: 1fr;
        width: 100%;
        border: none;
        background: #09090b;
        padding: 0 2 0 2;
    }
    #chat_log_rich {
        width: 1fr;
        height: 1fr;
        min-height: 8;
        border: none;
        background: #09090b;
        padding: 1 1;
        color: #d4d4d4;
    }
    #prompt-wrap {
        height: auto;
        width: 100%;
        border: none;
        background: #18181b;
        padding: 0 2 1 2;
        align: left bottom;
    }
    #prompt-input {
        border: none;
        background: #27272a;
        padding: 1 1;
        color: #fafafa;
        width: 1fr;
        height: auto;
        min-height: 3;
        max-height: 10;
        scrollbar-size-vertical: 1;
    }
    #mode-select {
        width: 14;
        min-width: 12;
        max-width: 18;
        height: auto;
        min-height: 3;
        margin: 0 0 0 1;
        border: none;
        background: #27272a;
    }
    #prompt-input:focus {
        border: none;
    }
    """

    BINDINGS = [
        Binding("ctrl+q", "quit", "Quit"),
        Binding("ctrl+c", "cancel_run", "Stop current task", show=True),
        Binding("escape", "cancel_run", "Stop current task", show=False),
        Binding("ctrl+l", "clear_log", "Clear log"),
        Binding("f1", "show_help", "Help"),
        Binding("ctrl+shift+v", "attach_clipboard", "Paste screenshot", show=True, priority=True),
        Binding("ctrl+shift+a", "copy_all_output", "Copy all output", show=True),
    ]

    TITLE = "mAgent"

    def __init__(
        self,
        session: AgentSession,
        *,
        model_id: str,
        workspace: Path,
        permission: PermissionMode,
        lm_online: bool,
    ) -> None:
        super().__init__()
        self.session = session
        self.model_id = model_id
        self.workspace = workspace
        self.permission = permission
        self.lm_online = lm_online
        self._ui = TextualAgentUI(self)
        self._confirm_event = threading.Event()
        self._confirm_result = False
        self._chat_plain = ""
        self._mode_select_guard = False

    def compose(self) -> ComposeResult:
        with Horizontal():
            with VerticalScroll(id="sidebar"):
                yield Static("[#3b82f6]m[/][#fafafa]Agent[/]", id="sidebar-title", markup=True)
                yield Static(id="status-sidebar")
            with Vertical(id="main-pane"):
                yield Static(id="main-header")
                yield Static("[dim]Idle[/]", id="activity-status", markup=True)
                with Vertical(id="chat-stack"):
                    yield RichLog(
                        id="chat_log_rich",
                        highlight=False,
                        markup=True,
                        wrap=True,
                        auto_scroll=True,
                    )
                with Horizontal(id="prompt-wrap"):
                    yield PromptTextArea(
                        "",
                        id="prompt-input",
                        compact=True,
                        soft_wrap=True,
                        highlight_cursor_line=False,
                        theme="css",
                        tab_behavior="focus",
                        placeholder="Task… Win+Shift+S then Ctrl+Shift+V for screenshot · Enter send",
                    )
                    yield Select(
                        MODE_SELECT_OPTIONS,
                        id="mode-select",
                        value=current_mode_key(self.session),
                        allow_blank=False,
                        prompt=False,
                    )

    def on_mount(self) -> None:
        self._refresh_chrome()
        self.query_one("#prompt-input", PromptTextArea).focus()

    def _sync_mode_select(self) -> None:
        sel = self.query_one("#mode-select", Select)
        key = current_mode_key(self.session)
        if sel.value == key:
            return
        self._mode_select_guard = True
        try:
            sel.value = key
        finally:
            self._mode_select_guard = False

    def on_select_changed(self, event: Select.Changed) -> None:
        if event.select.id != "mode-select" or self._mode_select_guard:
            return
        if event.value is Select.BLANK:
            return
        set_agent_mode(self.session, str(event.value))
        self.session.refresh_system_prompt()
        self._refresh_chrome()
        self._ui.status(mode_status_line(self.session))

    def _refresh_chrome(self) -> None:
        self._sync_mode_select()
        self._refresh_sidebar()
        sid = self.session.session_record.id if self.session.session_record else "—"
        ws = str(self.workspace)
        if len(ws) > 52:
            ws = "…" + ws[-49:]
        header = (
            f"[bold]{mode_label(self.permission)}[/]  ·  "
            f"{ws}  ·  session {sid[:8]}"
        )
        self.query_one("#main-header", Static).update(header)

    def _refresh_sidebar(self) -> None:
        sid = self.session.session_record.id if self.session.session_record else "—"
        lm = f"[{SUCCESS}]online[/]" if self.lm_online else f"[{ERROR}]offline[/]"
        body = (
            f"[bold]Connection[/]\nLM Studio {lm}\n\n"
            f"[bold]Model[/]\n{self.model_id}\n\n"
            f"[bold]Workspace[/]\n{self.workspace}\n\n"
            f"[bold]Permission[/]\n{mode_label(self.permission)}\n\n"
            f"[bold]Agent mode[/]\n"
            f"{sidebar_agent_mode_markup(self.session)}\n\n"
        )
        n_img = len(self.session.pending_images)
        if n_img:
            body += f"[bold]Attachments[/]\n{n_img} image(s) for next send\n\n"
        body += f"[bold]Session[/]\n{sid}\n"
        self.query_one("#status-sidebar", Static).update(body)

    def write_log(self, markup: str) -> None:
        self.query_one("#chat_log_rich", RichLog).write(markup)
        self._chat_plain += plain_from_markup(markup)

    def set_activity_busy(self, busy: bool, status: str) -> None:
        self.query_one("#activity-status", Static).update(status)

    def begin_turn_status(self) -> None:
        self.set_activity_busy(True, f"[{ACCENT}]Working…[/]")

    def append_activity_log(self, markup: str) -> None:
        """Progress lines go into the main chat log (no separate activity pane)."""
        self.write_log(markup + "\n")

    def finish_activity_log(self) -> None:
        self.set_activity_busy(False, "[dim]Idle — ready for next prompt[/]")

    def action_attach_clipboard(self) -> None:
        """Grab Windows clipboard image (after Win+Shift+S) — terminals cannot paste images with Ctrl+V."""
        before = len(self.session.pending_images)
        handle_slash_command("/attach clipboard", session=self.session, ui=self._ui)
        self._refresh_sidebar()
        after = len(self.session.pending_images)
        if after > before:
            name = self.session.pending_images[-1].name
            self.notify(
                f"Attached {name} — will send with your next message.",
                title="Screenshot",
                timeout=4,
            )
        else:
            self.notify(
                "No image on clipboard. Win+Shift+S → copy the snip, then try again.",
                title="Screenshot",
                severity="warning",
                timeout=6,
            )

    def _present_confirm(self, title: str, body: str) -> None:
        def _done(value: bool | None) -> None:
            self._confirm_result = bool(value)
            self._confirm_event.set()

        self.push_screen(ConfirmScreen(title, body), _done)

    def ask_confirm(self, title: str, body: str) -> bool:
        self._confirm_event.clear()
        self._confirm_result = False
        main_tid = getattr(self, "_thread_id", None)
        on_app_thread = main_tid is not None and threading.get_ident() == main_tid
        try:
            if on_app_thread:
                self._present_confirm(title, body)
            else:
                self.call_from_thread(self._present_confirm, title, body)
        except Exception as exc:
            self.write_log(f"[{ERROR}]Confirm failed ({exc}) — denied.[/]\n")
            return False
        if not self._confirm_event.wait(timeout=300):
            return False
        return self._confirm_result

    def action_clear_log(self) -> None:
        self.query_one("#chat_log_rich", RichLog).clear()
        self._chat_plain = ""

    def action_copy_all_output(self) -> None:
        if not self._chat_plain.strip():
            self.notify("Output is empty.", title="Copy")
            return
        self._push_selection_to_clipboard(self._chat_plain)

    def _push_selection_to_clipboard(self, text: str) -> None:
        self.copy_to_clipboard(text)
        _set_system_clipboard(text)
        self.notify("Copied to clipboard.", title="Output", timeout=2)

    def action_show_help(self) -> None:
        self._ui.help_text()

    def action_quit(self) -> None:
        self.session.signal_cancel()
        self.workers.cancel_group(self, "agent")
        self.session.persist()
        self.exit()

    def on_prompt_text_area_submitted(self, event: PromptTextArea.Submitted) -> None:
        if event.text_area.id != "prompt-input":
            return
        line = event.value.strip()
        event.text_area.clear()
        if not line:
            return
        if line.lower() in ("/exit", "/quit"):
            self.action_quit()
            return
        self._run_line(line)

    def action_cancel_run(self) -> None:
        """Stop the in-progress agent turn (between tool steps when possible)."""
        self.session.signal_cancel()
        cancelled = self.workers.cancel_group(self, "agent")
        if cancelled:
            self.write_log(
                f"\n[{WARN}]Stopped current task.[/] [{FG_DIM}]You can enter a new instruction.[/]\n"
            )
        else:
            self.write_log(
                "\n[dim]Nothing to stop — or still waiting on LM Studio (up to a few minutes). "
                "Try Ctrl+C again or close the window.[/]\n"
            )

    @work(thread=True, exclusive=True, group="agent")
    def _run_line(self, line: str) -> None:
        ui = self._ui
        if line.startswith("/"):
            result: CommandResult = handle_slash_command(line, session=self.session, ui=ui)
            if result.should_exit:
                self.call_from_thread(self.exit)
                return
            if any(
                line.startswith(p)
                for p in (
                    "/permissions",
                    "/workspace",
                    "/model",
                    "/plan",
                    "/ask",
                    "/act",
                    "/attach",
                )
            ):
                self.call_from_thread(self._sync_sidebar_from_session)
            return

        images = list(self.session.pending_images)
        self.session.pending_images.clear()
        if images:
            self.call_from_thread(self._sync_sidebar_from_session)
        ui.user_input_echo(line)
        run = self.session.run_turn(line, ui, image_paths=images)
        self.session.persist(last_user_preview=line)
        if run.error:
            ui.error(run.error)
        elif run.finished and not run.assistant_text:
            ui.status("Done (no text response).")
        self.call_from_thread(self._sync_sidebar_from_session)

    def _sync_sidebar_from_session(self) -> None:
        self.model_id = self.session.model_id
        self.workspace = self.session.workspace
        self.permission = self.session.permission
        self._refresh_chrome()


def run_textual_app(
    session: AgentSession,
    *,
    model_id: str,
    workspace: Path,
    permission: PermissionMode,
    lm_online: bool,
) -> None:
    os.environ.setdefault("PYTHONUTF8", "1")
    app = MAgentApp(
        session,
        model_id=model_id,
        workspace=workspace,
        permission=permission,
        lm_online=lm_online,
    )
    app.run()

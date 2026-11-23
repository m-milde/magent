# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import copy
import json
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import config
from config import (
    MAX_WORK_CLAIM_RETRIES,
    PermissionMode,
    TURN_BUDGET_WARN_RATIO,
    WEB_SMOKE_GATE_MAX_RETRIES,
)
from core.llm_chat import complete_chat
from core.openai_client import create_lm_studio_client
from core import lmstudio
from core.context_manager import estimate_message_chars, repair_tool_arguments, trim_context
from core.llm_errors import friendly_llm_error
from core.turn_repair import cap_tool_result, repair_orphan_tool_calls, sanitize_tool_history
from core.llm_stream_stats import SessionTokenTotals, StreamProgress, chars_to_token_estimate
from core.conversation import build_system_prompt_for_turn
from core.persist_ui import PersistResult
from core.read_before_edit import (
    ReadBeforeEditGateReport,
    read_before_edit_block_reason,
    record_path_read,
)
from core.turn_completion import (
    DeliveryGateReport,
    TurnTrustReport,
    assistant_disk_path_crosscheck,
)
from core.turn_gates import (
    DeliveryGateCounters,
    ReadBeforeEditGateCounters,
    SyntaxGateCounters,
    TargetFileGateCounters,
    TypecheckGateCounters,
    WorkClaimGateCounters,
    emit_gate_retry,
    run_delivery_gate,
    run_read_before_edit_gate,
    run_syntax_gate,
    run_target_file_gate,
    run_typecheck_gate,
    run_work_claim_gate,
)
from core.turn_guidance import push_guidance
from core.turn_integrity import (
    snapshot_file_digests_for_delivery,
    user_explore_read_intent,
    user_fix_intent,
    smoke_should_auto_retry,
    smoke_vision_skip_blocks_turn,
    touched_includes_web_surface,
    user_visual_qa_intent,
    work_claim_nudge,
    work_claim_without_disk_edit,
)
from core.vision import build_user_content, model_supports_vision
from core.tool_registry import ToolContext, execute_tool, openai_tool_schemas
from interface.terminal_ui import AgentUI
from memory.session_memory import SessionRecord
from security.backups import BackupStore
from security.confirm import tool_needs_confirmation
from tools.builtin_web_smoke import (
    apply_vision_review_to_smoke_report,
    builtin_web_smoke_nudge_message,
    format_smoke_user_choice_prompt,
    evaluate_builtin_web_smoke,
)
from tools.web_smoke_vision import review_smoke_screenshots
from tools.project_verify import (
    evaluate_verify_gate,
    format_verify_full_access_prompt,
    verify_gate_nudge_message,
)
from security.permissions import can_run_shell
from tools.verification import EDIT_TOUCH_TOOLS


from core.text_sanitize import is_reasoning_only_reply, strip_think_blocks  # noqa: E402


# Model promised work in prose but returned no tool_calls — common with some local LLMs.
_PROMISED_ACTION = re.compile(
    r"(?i)\b("
    r"i(?:'| a)?m (?:now )?(?:execut|attempt|trying|appl|updat|fix|remov|chang|work)|"
    r"i will (?:now )?(?:execut|attempt|try|appl|updat|fix|remov|chang|continu)|"
    r"(?:please )?stand by|"
    r"let me (?:try|fix|update|apply|remov)|"
    r"executing (?:this|the|that)|"
    r"attempting (?:to|one)|"
    r"proceeding (?:to|with)|"
    r"next,? i(?:'ll| will)|"
    r"one (?:more|last) (?:time|try|attempt)"
    r")\b"
)

_DONE_HINT = re.compile(
    r"(?i)\b("
    r"(?:task |work )?(?:is )?(?:done|complete|finished)|"
    r"all set|"
    r"no further (?:action|changes)|"
    r"let me know if"
    r")\b"
)

MAX_AUTO_CONTINUE = 4
# Third identical tool call in one turn is a loop, not progress.
MAX_IDENTICAL_TOOL_CALLS = 3
_IDENTICAL_TOOL_NUDGE_AT = 2

def tool_call_signature(name: str, arguments: str) -> str:
    try:
        parsed = json.loads(arguments) if arguments else {}
    except json.JSONDecodeError:
        parsed = arguments
    return json.dumps({"name": name, "arguments": parsed}, sort_keys=True, ensure_ascii=False)


def identical_tool_call_should_stop(seen_count: int) -> bool:
    return seen_count > MAX_IDENTICAL_TOOL_CALLS


def _last_assistant_raw(messages: list[dict[str, Any]]) -> str:
    for m in reversed(messages):
        if m.get("role") == "assistant":
            c = m.get("content")
            if isinstance(c, str):
                return c
    return ""


def _sanitize_messages_for_persist(messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Drop reasoning blocks from stored assistant text (smaller sessions, less re-sent noise)."""
    out: list[dict[str, Any]] = []
    for m in messages:
        if not isinstance(m, dict):
            continue
        m2 = dict(m)
        role = m2.get("role")
        content = m2.get("content")
        if role == "assistant" and isinstance(content, str) and content.strip():
            cleaned = strip_think_blocks(content)
            if cleaned.strip():
                m2["content"] = cleaned
        out.append(m2)
    return out


def assistant_promised_action_without_tools(text: str) -> bool:
    t = text.strip()
    if not t or len(t) < 12:
        return False
    if _DONE_HINT.search(t):
        return False
    return bool(_PROMISED_ACTION.search(t))


def empty_reply_should_auto_continue(
    *,
    iteration: int,
    user_text: str,
    ask_mode: bool,
) -> bool:
    """Local models sometimes return no tool_calls and no visible text after a tool step."""
    if ask_mode:
        return False
    if iteration > 1:
        return True
    return user_fix_intent(user_text)


@dataclass
class AgentRunResult:
    finished: bool
    assistant_text: str = ""
    iterations: int = 0
    error: str | None = None


@dataclass
class AgentSession:
    workspace: Path
    model_id: str
    permission: PermissionMode
    streaming: bool = True
    planning_mode: bool = False
    ask_mode: bool = False
    permission_stash: PermissionMode | None = None
    pending_images: list[Path] = field(default_factory=list)
    allowed_shell_commands: set[str] = field(default_factory=set)
    messages: list[dict[str, Any]] = field(default_factory=list)
    session_record: SessionRecord | None = None
    token_totals: SessionTokenTotals = field(default_factory=SessionTokenTotals)
    backups: BackupStore = field(init=False)
    client: OpenAI = field(init=False)
    cancel_event: threading.Event = field(init=False)
    _client_closed: bool = field(default=False, repr=False)
    _turn_messages_backup: list[dict[str, Any]] | None = field(default=None, repr=False)
    startup_notices: list[str] = field(default_factory=list)
    last_turn_trust: TurnTrustReport | None = None

    def __post_init__(self) -> None:
        self.client = create_lm_studio_client()
        self.cancel_event = threading.Event()
        self.backups = BackupStore(self.workspace)
        self._hydrate_token_totals()

    def _hydrate_token_totals(self) -> None:
        rec = self.session_record
        if not rec:
            return
        self.token_totals = SessionTokenTotals(
            prompt_in=rec.token_prompt_in,
            completion_out=rec.token_completion_out,
            llm_calls=rec.token_llm_calls,
            uses_estimates=rec.token_uses_estimates,
        )

    def record_llm_usage(self, progress: StreamProgress) -> None:
        self.token_totals.add(progress)
        if self.session_record:
            self.session_record.token_prompt_in = self.token_totals.prompt_in
            self.session_record.token_completion_out = self.token_totals.completion_out
            self.session_record.token_llm_calls = self.token_totals.llm_calls
            self.session_record.token_uses_estimates = self.token_totals.uses_estimates

    def _note_llm_usage(self, ui: AgentUI, progress: StreamProgress) -> None:
        self.record_llm_usage(progress)
        if hasattr(ui, "session_tokens_updated"):
            ui.session_tokens_updated()

    def signal_cancel(self) -> None:
        """Abort in-flight LM Studio HTTP stream (server stops when client disconnects)."""
        self.cancel_event.set()
        try:
            self.client.close()
        except Exception:
            pass
        self._client_closed = True

    def _ensure_client(self) -> None:
        if self._client_closed:
            self.client = create_lm_studio_client()
            self._client_closed = False
        if not self.messages:
            self.refresh_system_prompt()

    def refresh_system_prompt(self) -> None:
        prompt = build_system_prompt_for_turn(
            self.workspace,
            self.permission,
            planning=self.planning_mode,
            asking=self.ask_mode,
            model_id=self.model_id,
        )
        if self.messages and self.messages[0].get("role") == "system":
            self.messages[0] = {"role": "system", "content": prompt}
        else:
            self.messages.insert(0, {"role": "system", "content": prompt})

    def trim_messages(self, ui: AgentUI | None = None) -> None:
        def _warn(msg: str) -> None:
            if ui is not None:
                ui.status(msg)

        self.messages = trim_context(
            self.messages,
            model_id=self.model_id,
            on_warn=_warn,
        )

    def finish_successful_turn(
        self,
        ui: AgentUI,
        *,
        user_text: str,
        assistant_text: str,
        touched_paths: set[str],
        turn_trust: TurnTrustReport,
        iteration: int,
    ) -> AgentRunResult:
        explore = self.ask_mode or user_explore_read_intent(user_text)
        cross = assistant_disk_path_crosscheck(
            assistant_text,
            touched_paths,
            self.workspace,
            explore_read_turn=explore,
        )
        out_text = assistant_text
        if cross:
            out_text = (
                f"{assistant_text.rstrip()}\n\n{cross}"
                if assistant_text.strip()
                else cross
            )
        if turn_trust.read_before_edit == "passed":
            ui.read_before_edit_summary(ReadBeforeEditGateReport(passed=True))
        if turn_trust.delivery == "passed":
            ui.delivery_gate_summary(DeliveryGateReport(passed=True))
        modified = sorted({p.replace("\\", "/") for p in touched_paths})
        ui.turn_completion_summary(
            modified_paths=modified,
            trust=turn_trust,
            path_crosscheck=cross,
            explore_read_turn=explore,
        )
        self.last_turn_trust = turn_trust
        self.persist(last_user_preview=user_text)
        return AgentRunResult(True, assistant_text=out_text, iterations=iteration)

    def record_turn_to_project_memory(
        self, user_text: str, result: AgentRunResult
    ) -> None:
        from memory.project_history import TurnMemoryRecord, append_turn_memory

        sid = self.session_record.id if self.session_record else "local"
        if self.planning_mode:
            mode_label = "PLAN"
        elif self.ask_mode:
            mode_label = "ASK"
        else:
            mode_label = "ACT"
        paths = []
        seen: set[str] = set()
        for c in self.backups.recent_changes(15):
            p = str(c.get("path", "") or "").strip()
            if p and p not in seen:
                seen.add(p)
                paths.append(p)
        preview = (result.assistant_text or "").strip()
        if result.error and not preview:
            preview = result.error
        append_turn_memory(
            self.workspace,
            TurnMemoryRecord(
                session_id=sid,
                user_text=user_text,
                mode_label=mode_label,
                finished=result.finished,
                error=result.error,
                assistant_preview=preview,
                iterations=result.iterations,
                files_modified=paths,
            ),
        )

    @staticmethod
    def _non_system_message_count(messages: list[dict[str, Any]]) -> int:
        return sum(1 for m in messages if m.get("role") != "system")

    def _transcript_regressed(
        self, backup: list[dict[str, Any]], current: list[dict[str, Any]]
    ) -> bool:
        """True when failed-turn context shrank enough to risk wiping session history."""
        if len(backup) <= 1:
            return False
        if len(current) >= len(backup):
            return False
        b_ns = self._non_system_message_count(backup)
        c_ns = self._non_system_message_count(current)
        if b_ns > 0 and c_ns == 0:
            return True
        if len(backup) >= 6 and len(current) < len(backup) // 2:
            return True
        return len(current) < len(backup) - 2

    def persist(
        self,
        last_user_preview: str | None = None,
        *,
        run: AgentRunResult | None = None,
    ) -> PersistResult:
        """Save session; report via ``report_persist_to_ui`` when save or rollback matters."""
        if not self.session_record:
            return PersistResult()
        if last_user_preview:
            self.session_record.touch(last_user_preview)

        rolled_back = False
        backup = self._turn_messages_backup
        turn_failed = run is not None and (run.error is not None or not run.finished)
        if (
            turn_failed
            and backup
            and self._transcript_regressed(backup, self.messages)
        ):
            self.messages = copy.deepcopy(backup)
            rolled_back = True

        self.session_record.messages = _sanitize_messages_for_persist(self.messages)
        self.session_record.model_id = self.model_id
        self.session_record.permission = self.permission.value
        self.session_record.modified_files = [
            c.relative_path for c in self.backups.changes[-50:]
        ]
        self.session_record.token_prompt_in = self.token_totals.prompt_in
        self.session_record.token_completion_out = self.token_totals.completion_out
        self.session_record.token_llm_calls = self.token_totals.llm_calls
        self.session_record.token_uses_estimates = self.token_totals.uses_estimates
        try:
            self.session_record.save()
        except OSError as exc:
            from core.agent_log import log_event

            log_event(f"session persist failed: {exc}", level=40)
            return PersistResult(
                rolled_back=rolled_back, save_ok=False, save_error=str(exc)
            )
        if run is not None and (run.error is not None or not run.finished):
            from core.agent_log import log_event

            log_event(
                f"turn ended error={run.error!r} finished={run.finished} "
                f"session={self.session_record.id}"
            )
        self._turn_messages_backup = None
        return PersistResult(rolled_back=rolled_back)

    def run_turn(
        self,
        user_text: str,
        ui: AgentUI,
        *,
        image_paths: list[Path] | None = None,
    ) -> AgentRunResult:
        image_paths = list(image_paths or [])
        self.cancel_event.clear()
        self._ensure_client()
        if self.planning_mode:
            return self._run_plan_turn(user_text, ui, image_paths=image_paths)
        resolved_id, sync_note = lmstudio.reconcile_model_choice(self.model_id)
        if resolved_id != self.model_id:
            self.model_id = resolved_id
        if sync_note:
            ui.status(sync_note)
        try:
            lmstudio.ensure_model_loaded(self.model_id)
        except Exception as exc:
            return AgentRunResult(False, error=str(exc))

        vision_meta = lmstudio.llm_detail(self.model_id)
        use_vision = bool(image_paths) and model_supports_vision(
            self.model_id,
            kind=vision_meta.kind if vision_meta else None,
            capabilities=list(vision_meta.capabilities) if vision_meta else None,
        )
        if image_paths and not use_vision:
            ui.error(
                "Current model may not support images. Use a VLM (e.g. Gemma 4) or /attach only as reference text."
            )
            names = ", ".join(p.name for p in image_paths)
            user_text = f"{user_text}\n\n[Attached images not sent — vision unsupported: {names}]"
            image_paths = []

        user_content: str | list[dict[str, Any]] = (
            build_user_content(user_text, image_paths) if image_paths else user_text
        )
        self.messages.append({"role": "user", "content": user_content})
        self._turn_messages_backup = copy.deepcopy(self.messages)
        if image_paths:
            ui.status(f"Sent {len(image_paths)} image(s) with your message.")
        self.trim_messages(ui)
        tools = openai_tool_schemas(ask_only=self.ask_mode)
        effective_perm = (
            PermissionMode.READ_ONLY if self.ask_mode else self.permission
        )
        ctx = ToolContext(
            workspace=self.workspace,
            permission=effective_perm,
            backups=self.backups,
            ask_only=self.ask_mode,
        )
        if self.ask_mode:
            ui.activity_note("Ask mode — read-only tools (use /act to edit)")
        final_text = ""
        auto_continues = 0
        syntax_gate_ct = SyntaxGateCounters()
        typecheck_gate_ct = TypecheckGateCounters()
        delivery_gate_ct = DeliveryGateCounters()
        work_claim_gate_ct = WorkClaimGateCounters()
        target_file_gate_ct = TargetFileGateCounters()
        read_before_edit_gate_ct = ReadBeforeEditGateCounters()
        web_smoke_gate_retries = 0
        verify_gate_retries = 0
        paths_read_this_turn: set[str] = set()
        touched_paths: set[str] = set()
        successful_edits = 0
        failed_edits: list[dict[str, str]] = []
        file_digests_before = snapshot_file_digests_for_delivery(self.workspace, user_text)
        turn_trust = TurnTrustReport()
        last_tool_signature = ""
        repeat_streak = 0
        repeat_nudge_sent = False

        ui.begin_turn_activity()
        try:
            warn_at = max(1, int(config.MAX_AGENT_ITERATIONS * TURN_BUDGET_WARN_RATIO))
            for iteration in range(1, config.MAX_AGENT_ITERATIONS + 1):
                ui.iteration_start(iteration)
                if iteration >= warn_at:
                    ui.activity_note(
                        f"Turn budget {iteration}/{config.MAX_AGENT_ITERATIONS} — "
                        "finish or use smaller apply_patch/edit steps."
                    )
                ctx_est = chars_to_token_estimate(estimate_message_chars(self.messages))
                ui.llm_wait_start(iteration, self.model_id, context_tokens_est=ctx_est)
                stop_heartbeat = threading.Event()

                def _heartbeat(step: int = iteration) -> None:
                    elapsed = 0
                    while not stop_heartbeat.wait(4.0):
                        if stop_heartbeat.is_set() or self.cancel_event.is_set():
                            break
                        elapsed += 4
                        ui.llm_wait_tick(elapsed, step, self.model_id)

                pulse = threading.Thread(target=_heartbeat, daemon=True)
                pulse.start()
                try:
                    use_stream = bool(self.streaming and config.LLM_STREAM_RESPONSE)

                    def _on_live(hint: str, progress) -> None:
                        if hasattr(ui, "llm_live_preview"):
                            ui.llm_live_preview(
                                hint, iteration, self.model_id, progress=progress
                            )

                    message, llm_err, llm_progress = complete_chat(
                        self.client,
                        model=self.model_id,
                        messages=self.messages,
                        tools=tools,
                        stream=use_stream,
                        on_live=_on_live,
                        should_cancel=self.cancel_event.is_set,
                    )
                    if self.cancel_event.is_set():
                        self.messages = sanitize_tool_history(self.messages)
                        self.messages = repair_orphan_tool_calls(self.messages)
                        return AgentRunResult(
                            False,
                            assistant_text=final_text,
                            iterations=iteration,
                            error="Turn cancelled.",
                        )
                    if llm_err and use_stream:
                        ui.activity_note(
                            f"Streaming unavailable ({llm_err[:120]}) — using single response"
                        )
                        message, llm_err, llm_progress = complete_chat(
                            self.client,
                            model=self.model_id,
                            messages=self.messages,
                            tools=tools,
                            stream=False,
                            on_live=_on_live,
                            should_cancel=self.cancel_event.is_set,
                        )
                    if not llm_err and message is not None:
                        self._note_llm_usage(ui, llm_progress)
                    if self.cancel_event.is_set() or llm_err == "Cancelled":
                        self.messages = sanitize_tool_history(self.messages)
                        self.messages = repair_orphan_tool_calls(self.messages)
                        return AgentRunResult(
                            False,
                            assistant_text=final_text,
                            iterations=iteration,
                            error="Turn cancelled.",
                        )
                    if llm_err:
                        self.messages = sanitize_tool_history(self.messages)
                        self.messages = repair_orphan_tool_calls(self.messages)
                        return AgentRunResult(
                            False,
                            error=friendly_llm_error(llm_err),
                            iterations=iteration,
                        )
                finally:
                    stop_heartbeat.set()
                    ui.llm_wait_end()

                raw_assistant = message.content or ""
                assistant_content = strip_think_blocks(raw_assistant)
                tool_calls = message.tool_calls or []
                if raw_assistant.strip() and not assistant_content and not tool_calls:
                    ui.activity_note(
                        "Model reply was reasoning-only (no tools, no visible text)."
                    )

                assistant_msg: dict[str, Any] = {"role": "assistant", "content": message.content or ""}
                repaired_args: list[str] = []
                if tool_calls:
                    for tc in tool_calls:
                        raw_args = tc.function.arguments or "{}"
                        fixed = repair_tool_arguments(raw_args)
                        repaired_args.append(fixed)
                        if fixed != raw_args:
                            ui.activity_note(
                                "Repaired tool arguments so the next request stays valid JSON."
                            )
                    assistant_msg["tool_calls"] = [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": repaired_args[i],
                            },
                        }
                        for i, tc in enumerate(tool_calls)
                    ]
                self.messages.append(assistant_msg)

                if tool_calls:
                    if assistant_content:
                        ui.assistant_message(assistant_content)
                    ui.activity_note(f"Model returned {len(tool_calls)} tool call(s)")
                    repeated_name = ""
                    for i, tc in enumerate(tool_calls):
                        name = tc.function.name
                        args = repaired_args[i]
                        ui.tool_call(name, args)
                        signature = tool_call_signature(name, args)
                        if signature == last_tool_signature:
                            repeat_streak += 1
                        else:
                            last_tool_signature = signature
                            repeat_streak = 1
                            repeat_nudge_sent = False
                        if repeat_streak == _IDENTICAL_TOOL_NUDGE_AT and not repeat_nudge_sent:
                            repeat_nudge_sent = True
                            ui.activity_note(
                                "Identical tool call repeated — change arguments or finish."
                            )
                            push_guidance(
                                self.messages,
                                "You called the same tool with the same arguments again. "
                                "Use a different tool, change arguments after read_file, "
                                "or finish the task.",
                            )
                            self.trim_messages(ui)
                        if identical_tool_call_should_stop(repeat_streak):
                            repeated_name = name
                            result = {
                                "success": False,
                                "error": (
                                    f"Stopped: {name} already ran with these same arguments. "
                                    "Change the call or finish the task."
                                ),
                            }
                            ui.activity_note(f"Stopped repeating {name}.")
                            ui.tool_result(name, result)
                            self.messages.append(
                                {
                                    "role": "tool",
                                    "tool_call_id": tc.id,
                                    "content": json.dumps(result, ensure_ascii=False),
                                }
                            )
                            continue
                        needs, reason, pkg_req = tool_needs_confirmation(
                            name,
                            args,
                            permission=ctx.permission,
                            allowed_shell_commands=self.allowed_shell_commands,
                        )
                        if needs:
                            if pkg_req is not None and hasattr(ui, "confirm_package_install"):
                                allowed = ui.confirm_package_install(pkg_req, reason)
                            else:
                                allowed = ui.confirm_action(reason)
                        else:
                            allowed = True
                        if needs and not allowed:
                            result = {"success": False, "error": "Cancelled by user."}
                        else:
                            if allowed and name == "run_terminal":
                                try:
                                    cmd_ok = str(json.loads(args).get("command", "")).strip()
                                    if cmd_ok:
                                        self.allowed_shell_commands.add(cmd_ok)
                                except json.JSONDecodeError:
                                    pass
                            tool_path = ""
                            try:
                                tool_path = str(json.loads(args).get("path", "") or "").strip()
                            except json.JSONDecodeError:
                                pass
                            run_label = f"Running {name}"
                            if tool_path:
                                run_label += f" → {tool_path}"
                            ui.activity_note(f"{run_label}…")
                            result: dict[str, Any]
                            blocked: str | None = None
                            if (
                                config.READ_BEFORE_EDIT_ENABLED
                                and name in ("edit_file", "write_file", "apply_patch")
                                and tool_path
                            ):
                                blocked = read_before_edit_block_reason(
                                    self.workspace,
                                    tool_path,
                                    paths_read_this_turn,
                                    tool=name,
                                    allow_create_without_read=config.READ_BEFORE_EDIT_ALLOW_CREATE,
                                )
                            if blocked:
                                ui.activity_note(
                                    f"Read-before-edit: blocked {name} → {tool_path}"
                                )
                                result = {
                                    "success": False,
                                    "error": blocked,
                                    "read_before_edit": True,
                                    "path": tool_path,
                                }
                            else:
                                preview_ok = True
                                if (
                                    config.EDIT_PREVIEW_ENABLED
                                    and name in ("write_file", "edit_file", "apply_patch")
                                    and tool_path
                                    and hasattr(ui, "confirm_action")
                                ):
                                    from tools.edit_preview import (
                                        build_edit_preview,
                                        format_preview_confirm_body,
                                    )

                                    try:
                                        arg_dict = json.loads(args)
                                    except json.JSONDecodeError:
                                        arg_dict = {}
                                    preview = build_edit_preview(
                                        self.workspace, name, arg_dict
                                    )
                                    if preview.get("success"):
                                        ui.show_edit_diff(preview)
                                        ui.activity_note(
                                            f"Edit preview {name} → {tool_path} "
                                            f"({preview.get('summary', '')})"
                                        )
                                        preview_ok = ui.confirm_action(
                                            format_preview_confirm_body(preview)
                                        )
                                    elif blocked is None:
                                        ui.activity_note(
                                            f"Edit preview skipped: {preview.get('error', '?')}"
                                        )
                                if not preview_ok:
                                    result = {
                                        "success": False,
                                        "error": "Edit preview rejected by user.",
                                        "preview_rejected": True,
                                        "path": tool_path,
                                    }
                                else:
                                    result = cap_tool_result(
                                        name, execute_tool(name, args, ctx)
                                    )
                            if name == "read_file" and result.get("success"):
                                record_path_read(paths_read_this_turn, tool_path)
                            if (
                                name == "run_terminal"
                                and config.PROMPT_FOR_FULL_SHELL
                                and not result.get("success")
                                and not can_run_shell(ctx.permission)
                                and "FULL ACCESS" in str(result.get("error", ""))
                                and hasattr(ui, "confirm_action")
                            ):
                                cmd = ""
                                try:
                                    cmd = str(json.loads(args).get("command", "") or "")
                                except json.JSONDecodeError:
                                    pass
                                body = (
                                    "SHELL COMMAND (needs FULL ACCESS)\n"
                                    "────────────────────────────\n"
                                    f"{cmd[:500]}\n\n"
                                    "Allow to run once in your workspace?"
                                )
                                ui.activity_note("Shell blocked — waiting for your FULL approval…")
                                saved_perm = self.permission
                                try:
                                    if ui.confirm_action(body):
                                        self.permission = PermissionMode.FULL
                                        self.refresh_system_prompt()
                                        full_ctx = ToolContext(
                                            workspace=self.workspace,
                                            permission=PermissionMode.FULL,
                                            backups=self.backups,
                                            ask_only=self.ask_mode,
                                        )
                                        result = cap_tool_result(
                                            name, execute_tool(name, args, full_ctx)
                                        )
                                        ui.activity_note(
                                            "Shell command finished (permission restored)."
                                        )
                                    else:
                                        result = {
                                            "success": False,
                                            "error": "Shell denied — FULL access not approved.",
                                        }
                                finally:
                                    self.permission = saved_perm
                                    self.refresh_system_prompt()
                        if name in EDIT_TOUCH_TOOLS:
                            rel_path = None
                            try:
                                rel_path = json.loads(args).get("path")
                            except json.JSONDecodeError:
                                pass
                            if isinstance(rel_path, str) and rel_path.strip():
                                if result.get("success"):
                                    touched_paths.add(rel_path.strip())
                                    successful_edits += 1
                                else:
                                    failed_edits.append(
                                        {
                                            "path": rel_path.strip(),
                                            "error": str(
                                                result.get("error")
                                                or result.get("context_excerpt", "edit failed")
                                            )[:500],
                                        }
                                    )
                        ui.tool_result(name, result)
                        if (
                            config.SHOW_EDIT_DIFF_ON_SAVE
                            and name in EDIT_TOUCH_TOOLS
                            and result.get("success")
                        ):
                            rel = None
                            try:
                                rel = json.loads(args).get("path")
                            except json.JSONDecodeError:
                                pass
                            if isinstance(rel, str) and rel.strip() and ctx.backups:
                                diff_info = ctx.backups.diff_against_backup(
                                    rel.strip(),
                                    compare_empty_if_no_backup=not result.get("backup"),
                                )
                                if diff_info.get("success"):
                                    ui.show_edit_diff(diff_info)
                        self.messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tc.id,
                                "content": json.dumps(result, ensure_ascii=False),
                            }
                        )
                    self.trim_messages(ui)
                    if repeated_name:
                        self.persist(last_user_preview=user_text)
                        return AgentRunResult(
                            False,
                            assistant_text=final_text,
                            iterations=iteration,
                            error=(
                                f"Stopped because {repeated_name} was called again with the same arguments. "
                                "That loop was burning steps without new work."
                            ),
                        )
                    continue

                if assistant_content:
                    ui.assistant_message(assistant_content)
                final_text = assistant_content

                syn_step = run_syntax_gate(
                    workspace=self.workspace,
                    touched_paths=touched_paths,
                    counters=syntax_gate_ct,
                    turn_trust=turn_trust,
                    ui=ui,
                )
                if syn_step.action == "fail":
                    self.persist(last_user_preview=user_text)
                    return AgentRunResult(
                        False,
                        assistant_text=final_text,
                        iterations=iteration,
                        error=syn_step.error or "Syntax gate failed.",
                    )
                if emit_gate_retry(syn_step, self.messages, ui, self.trim_messages):
                    continue

                tc_step = run_typecheck_gate(
                    workspace=self.workspace,
                    touched_paths=touched_paths,
                    counters=typecheck_gate_ct,
                    ui=ui,
                )
                if tc_step.action == "fail":
                    self.persist(last_user_preview=user_text)
                    return AgentRunResult(
                        False,
                        assistant_text=final_text,
                        iterations=iteration,
                        error=tc_step.error or "Typecheck gate failed.",
                    )
                if emit_gate_retry(tc_step, self.messages, ui, self.trim_messages):
                    continue

                if config.BUILTIN_WEB_SMOKE_ENABLED and touched_paths:
                    web_smoke = evaluate_builtin_web_smoke(
                        self.workspace,
                        touched_paths,
                        skip_if_unavailable=config.BUILTIN_WEB_SMOKE_SKIP_UNAVAILABLE,
                    )
                    if (
                        web_smoke.passed
                        and config.BUILTIN_WEB_SMOKE_VISION_REVIEW
                        and web_smoke.artifacts
                        and (
                            user_visual_qa_intent(user_text)
                            or (
                                config.BUILTIN_WEB_SMOKE_VISION_ON_WEB_EDIT
                                and touched_includes_web_surface(touched_paths)
                            )
                        )
                    ):
                        ui.activity_note("Reviewing smoke screenshots (vision model)…")
                        vision = review_smoke_screenshots(
                            self.client,
                            self.model_id,
                            self.workspace,
                            web_smoke.artifacts,
                        )
                        if vision.get("skipped"):
                            ui.activity_note(
                                f"Smoke vision skipped: {vision.get('reason', 'not a VLM')}"
                            )
                        apply_vision_review_to_smoke_report(web_smoke, vision)
                        web_touched = touched_includes_web_surface(touched_paths)
                        if smoke_vision_skip_blocks_turn(
                            vision,
                            skip_non_vlm=config.BUILTIN_WEB_SMOKE_VISION_SKIP_NON_VLM,
                            require_vision_on_web_edit=(
                                config.BUILTIN_WEB_SMOKE_VISION_REQUIRED_ON_WEB_EDIT
                                and config.BUILTIN_WEB_SMOKE_VISION_ON_WEB_EDIT
                            ),
                            web_surface_touched=web_touched,
                        ):
                            hint = (
                                "Load a vision-capable model in LM Studio for HTML/CSS work, "
                                "or set config.BUILTIN_WEB_SMOKE_VISION_REQUIRED_ON_WEB_EDIT=False in mAgent config."
                            )
                            web_smoke.passed = False
                            web_smoke.failures.append(
                                {
                                    "name": "web smoke vision review",
                                    "error": f"{vision.get('reason', 'vision required')}. {hint}",
                                }
                            )
                    if (
                        web_smoke.hooks_run
                        or web_smoke.failures
                        or web_smoke.skipped
                        or web_smoke.artifacts
                    ):
                        ui.verify_gate_summary(web_smoke)
                    if not web_smoke.passed:
                        scoped_retry = smoke_should_auto_retry(user_text)
                        confirm = getattr(ui, "confirm_action", None)
                        user_fix = False
                        if config.SMOKE_GATE_ASK_BEFORE_FIX and confirm:
                            ui.status(
                                "Browser check found issues — Allow/Deny to fix or finish."
                            )
                            ui.activity_note(
                                "Smoke/contrast: click Allow to fix now, Deny to finish your task."
                            )
                            user_fix = bool(
                                confirm(format_smoke_user_choice_prompt(web_smoke))
                            )
                        elif (
                            not config.SMOKE_GATE_ASK_BEFORE_FIX
                            and not config.SMOKE_GATE_SCOPE_STRICT
                        ) or (
                            not config.SMOKE_GATE_ASK_BEFORE_FIX and scoped_retry
                        ):
                            user_fix = True
                        if user_fix and web_smoke_gate_retries < WEB_SMOKE_GATE_MAX_RETRIES:
                            web_smoke_gate_retries += 1
                            ui.status(
                                "Web smoke — asking model to fix reported issues…"
                            )
                            ui.activity_note(
                                f"Web smoke retry {web_smoke_gate_retries}/{WEB_SMOKE_GATE_MAX_RETRIES}"
                            )
                            push_guidance(
                                self.messages, builtin_web_smoke_nudge_message(web_smoke)
                            )
                            self.trim_messages(ui)
                            continue
                        elif (
                            user_fix
                            and web_smoke_gate_retries >= WEB_SMOKE_GATE_MAX_RETRIES
                        ):
                            turn_trust.web_smoke = "failed"
                            ui.status(
                                "Browser smoke still failing after "
                                f"{WEB_SMOKE_GATE_MAX_RETRIES} fix loops — "
                                "completing turn; your edits are on disk. Run /smoke or tweak CSS."
                            )
                            ui.activity_note(
                                "Web smoke max retries — turn will finish (not a hard stop)."
                            )
                        elif not user_fix:
                            ui.status(
                                "Task finished — browser issues left for later (/smoke)."
                            )
                    if web_smoke.passed:
                        turn_trust.web_smoke = "passed"
                    elif web_smoke.skipped:
                        turn_trust.web_smoke = "skipped"
                    elif not web_smoke.passed and turn_trust.web_smoke != "failed":
                        turn_trust.web_smoke = "failed"

                if config.VERIFY_GATE_ENABLED and touched_paths:
                    verify_perm = self.permission
                    saved_perm = self.permission
                    verify_elevated = False
                    if (
                        config.PROMPT_FOR_FULL_SHELL
                        and not can_run_shell(self.permission)
                    ):
                        prompt_body = format_verify_full_access_prompt(
                            self.workspace, touched_paths
                        )
                        confirm = getattr(ui, "confirm_full_shell", None) or getattr(
                            ui, "confirm_action", None
                        )
                        if prompt_body and confirm:
                            ui.status(
                                "verify.yaml needs shell — Allow/Deny to run project hooks…"
                            )
                            ui.activity_note(
                                "verify.yaml: click Allow or Deny in the dialog (center of screen)."
                            )
                            if confirm(prompt_body):
                                verify_perm = PermissionMode.FULL
                                self.permission = PermissionMode.FULL
                                verify_elevated = True
                                self.refresh_system_prompt()
                                ui.activity_note(
                                    "FULL approved — running verify.yaml hooks."
                                )
                            else:
                                ui.activity_note(
                                    "verify.yaml skipped — FULL not approved."
                                )
                    try:
                        verify_report = evaluate_verify_gate(
                            self.workspace,
                            touched_paths,
                            permission=verify_perm,
                            skip_without_full=config.VERIFY_GATE_SKIP_WITHOUT_FULL,
                        )
                    finally:
                        if verify_elevated:
                            self.permission = saved_perm
                            self.refresh_system_prompt()
                    if verify_report.config_path and (
                        verify_report.hooks_run
                        or verify_report.failures
                        or verify_report.skipped
                    ):
                        ui.verify_gate_summary(verify_report)
                    if not verify_report.passed:
                        if verify_gate_retries < config.VERIFY_GATE_MAX_RETRIES:
                            verify_gate_retries += 1
                            ui.status(
                                "Verify gate blocked completion — asking model to fix or explain…"
                            )
                            ui.activity_note(
                                f"Verify gate retry {verify_gate_retries}/{config.VERIFY_GATE_MAX_RETRIES}"
                            )
                            push_guidance(
                                self.messages, verify_gate_nudge_message(verify_report)
                            )
                            self.trim_messages(ui)
                            continue
                        self.persist(last_user_preview=user_text)
                        return AgentRunResult(
                            False,
                            assistant_text=final_text,
                            iterations=iteration,
                            error=(
                                "Project verify.yaml hooks still failing after "
                                f"{config.VERIFY_GATE_MAX_RETRIES} retries. See /verify or fix commands."
                            ),
                        )
                    if verify_report.passed:
                        turn_trust.verify = "passed"
                    elif verify_report.skipped:
                        turn_trust.verify = "skipped"

                rb_step = run_read_before_edit_gate(
                    workspace=self.workspace,
                    touched_paths=touched_paths,
                    paths_read_this_turn=paths_read_this_turn,
                    successful_edits=successful_edits,
                    ask_mode=self.ask_mode,
                    counters=read_before_edit_gate_ct,
                    turn_trust=turn_trust,
                    ui=ui,
                )
                if rb_step.action == "fail":
                    self.persist(last_user_preview=user_text)
                    return AgentRunResult(
                        False,
                        assistant_text=final_text,
                        iterations=iteration,
                        error=rb_step.error or "Read-before-edit gate failed.",
                    )
                if emit_gate_retry(rb_step, self.messages, ui, self.trim_messages):
                    continue

                del_step = run_delivery_gate(
                    user_text=user_text,
                    assistant_text=final_text,
                    touched_paths=touched_paths,
                    workspace=self.workspace,
                    file_digests_before=file_digests_before,
                    successful_edits=successful_edits,
                    ask_mode=self.ask_mode,
                    counters=delivery_gate_ct,
                    turn_trust=turn_trust,
                    ui=ui,
                )
                if del_step.action == "fail":
                    self.persist(last_user_preview=user_text)
                    return AgentRunResult(
                        False,
                        assistant_text=final_text,
                        iterations=iteration,
                        error=del_step.error or "Delivery gate failed.",
                    )
                if emit_gate_retry(del_step, self.messages, ui, self.trim_messages):
                    continue

                wc_step = run_work_claim_gate(
                    user_text=user_text,
                    assistant_text=final_text,
                    successful_edits=successful_edits,
                    failed_edits=failed_edits,
                    ask_mode=self.ask_mode,
                    counters=work_claim_gate_ct,
                    ui=ui,
                )
                if wc_step.action == "fail":
                    self.persist(last_user_preview=user_text)
                    return AgentRunResult(
                        False,
                        assistant_text=final_text,
                        iterations=iteration,
                        error=wc_step.error or "Work-claim gate failed.",
                    )
                if emit_gate_retry(wc_step, self.messages, ui, self.trim_messages):
                    continue

                tgt_step = run_target_file_gate(
                    user_text=user_text,
                    assistant_text=final_text,
                    touched_paths=touched_paths,
                    workspace=self.workspace,
                    done_hint_re=_DONE_HINT,
                    counters=target_file_gate_ct,
                    ask_mode=self.ask_mode,
                    ui=ui,
                )
                if tgt_step.action == "fail":
                    self.persist(last_user_preview=user_text)
                    return AgentRunResult(
                        False,
                        assistant_text=final_text,
                        iterations=iteration,
                        error=tgt_step.error or "Target-file gate failed.",
                    )
                if emit_gate_retry(tgt_step, self.messages, ui, self.trim_messages):
                    continue

                empty_no_tools = not tool_calls and not assistant_content.strip()
                if (
                    empty_no_tools
                    and auto_continues < MAX_AUTO_CONTINUE
                    and empty_reply_should_auto_continue(
                        iteration=iteration,
                        user_text=user_text,
                        ask_mode=self.ask_mode,
                    )
                ):
                    auto_continues += 1
                    ui.status(
                        "Model returned no tools and no usable text — continuing automatically…"
                    )
                    ui.activity_note("Auto-continue (empty model reply)")
                    push_guidance(
                        self.messages,
                        (
                            "Your last assistant message was empty (no tool calls). "
                            "Continue the same user task now: call the tools you need "
                            "(e.g. edit_file after read_file), or say clearly that you are done."
                        ),
                    )
                    self.trim_messages(ui)
                    continue

                if (
                    not self.ask_mode
                    and assistant_promised_action_without_tools(assistant_content)
                    and auto_continues < MAX_AUTO_CONTINUE
                ):
                    auto_continues += 1
                    ui.status(
                        "Model replied without tools but described more work — "
                        "continuing automatically…"
                    )
                    ui.activity_note("Auto-continue (no tool_calls in last reply)")
                    push_guidance(
                        self.messages,
                        (
                            "Continue the same task now: use the appropriate tools "
                            "immediately to do what you just described. Do not only "
                            "describe — call tools in this turn, or say clearly that "
                            "the task is finished."
                        ),
                    )
                    self.trim_messages(ui)
                    continue

                if (
                    not self.ask_mode
                    and not final_text.strip()
                    and empty_reply_should_auto_continue(
                        iteration=iteration,
                        user_text=user_text,
                        ask_mode=self.ask_mode,
                    )
                ):
                    self.persist(last_user_preview=user_text)
                    return AgentRunResult(
                        False,
                        assistant_text=final_text,
                        iterations=iteration,
                        error=(
                            "Model stopped with an empty reply before finishing the task. "
                            "Resend your instruction, try /clear if context is huge, or switch model."
                        ),
                    )

                return self.finish_successful_turn(
                    ui,
                    user_text=user_text,
                    assistant_text=final_text,
                    touched_paths=touched_paths,
                    turn_trust=turn_trust,
                    iteration=iteration,
                )

            last_raw = _last_assistant_raw(self.messages)
            if successful_edits > 0:
                ui.activity_note(
                    "Edits and trust gates passed; accepting finish without chat summary."
                )
                detail = (
                    "reasoning-only (hidden tags)"
                    if is_reasoning_only_reply(last_raw)
                    else "empty"
                )
                return self.finish_successful_turn(
                    ui,
                    user_text=user_text,
                    assistant_text=(
                        "Task finished — files were updated on disk and verification "
                        f"passed. The model's last reply was {detail}; see edit diffs above."
                    ),
                    touched_paths=touched_paths,
                    turn_trust=turn_trust,
                    iteration=iteration,
                )
            self.persist(last_user_preview=user_text)
            return AgentRunResult(
                False,
                assistant_text=final_text,
                iterations=config.MAX_AGENT_ITERATIONS,
                error=f"Stopped after {config.MAX_AGENT_ITERATIONS} tool steps (safety limit).",
            )
        finally:
            ui.end_turn_activity()

    def _run_plan_turn(
        self,
        user_text: str,
        ui: AgentUI,
        *,
        image_paths: list[Path] | None = None,
    ) -> AgentRunResult:
        image_paths = list(image_paths or [])
        resolved_id, sync_note = lmstudio.reconcile_model_choice(self.model_id)
        if resolved_id != self.model_id:
            self.model_id = resolved_id
        if sync_note:
            ui.status(sync_note)
        try:
            lmstudio.ensure_model_loaded(self.model_id)
        except Exception as exc:
            return AgentRunResult(False, error=str(exc))

        vision_meta = lmstudio.llm_detail(self.model_id)
        use_vision = bool(image_paths) and model_supports_vision(
            self.model_id,
            kind=vision_meta.kind if vision_meta else None,
            capabilities=list(vision_meta.capabilities) if vision_meta else None,
        )
        if image_paths and not use_vision:
            ui.error("Images need a VLM model (e.g. Gemma 4). Names attached as text only.")
            user_text = f"{user_text}\n\n[Images: {', '.join(p.name for p in image_paths)}]"
            image_paths = []

        user_content: str | list[dict[str, Any]] = (
            build_user_content(user_text, image_paths) if image_paths else user_text
        )
        self.messages.append({"role": "user", "content": user_content})
        self._turn_messages_backup = copy.deepcopy(self.messages)
        self.trim_messages(ui)

        plan_messages = list(self.messages)
        sys_prompt = build_system_prompt_for_turn(
            self.workspace, self.permission, planning=True, model_id=self.model_id
        )
        if plan_messages and plan_messages[0].get("role") == "system":
            plan_messages[0] = {"role": "system", "content": sys_prompt}
        else:
            plan_messages.insert(0, {"role": "system", "content": sys_prompt})

        ui.begin_turn_activity()
        ui.activity_note("Plan mode — no tools, waiting for model…")
        try:
            ctx_est = chars_to_token_estimate(estimate_message_chars(plan_messages))
            ui.llm_wait_start(1, self.model_id, context_tokens_est=ctx_est)
            use_stream = bool(self.streaming and config.LLM_STREAM_RESPONSE)

            def _plan_live(hint: str, progress) -> None:
                if hasattr(ui, "llm_live_preview"):
                    ui.llm_live_preview(hint, 1, self.model_id, progress=progress)

            message, llm_err, llm_progress = complete_chat(
                self.client,
                model=self.model_id,
                messages=plan_messages,
                tools=None,
                stream=use_stream,
                on_live=_plan_live,
                should_cancel=self.cancel_event.is_set,
            )
            if llm_err and use_stream:
                message, llm_err, llm_progress = complete_chat(
                    self.client,
                    model=self.model_id,
                    messages=plan_messages,
                    tools=None,
                    stream=False,
                    on_live=_plan_live,
                    should_cancel=self.cancel_event.is_set,
                )
            if not llm_err and message is not None:
                self._note_llm_usage(ui, llm_progress)
            if self.cancel_event.is_set() or llm_err == "Cancelled":
                return AgentRunResult(False, error="Turn cancelled.", iterations=1)
            if llm_err:
                self.messages = repair_orphan_tool_calls(self.messages)
                return AgentRunResult(
                    False, error=friendly_llm_error(llm_err), iterations=1
                )
        finally:
            ui.llm_wait_end()
            ui.end_turn_activity()

        assistant_content = strip_think_blocks(message.content or "")
        self.messages.append({"role": "assistant", "content": message.content or ""})
        if assistant_content:
            ui.assistant_message(assistant_content)
        self.persist(last_user_preview=user_text)
        ui.status("Plan ready. Use `/act` then ask to execute the plan (with tools).")
        return AgentRunResult(True, assistant_text=assistant_content, iterations=1)

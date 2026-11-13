# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import json
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from openai import OpenAI

from config import (
    LM_STUDIO_API_KEY,
    LM_STUDIO_BASE_URL,
    MAX_AGENT_ITERATIONS,
    PermissionMode,
    SYNTAX_GATE_ENABLED,
    SYNTAX_GATE_MAX_RETRIES,
    MAX_WORK_CLAIM_RETRIES,
    SHOW_EDIT_DIFF_ON_SAVE,
    SYNTAX_GATE_STRICT_UNKNOWN,
    TARGET_FILE_GATE_ENABLED,
    LLM_STREAM_RESPONSE,
    BUILTIN_WEB_SMOKE_ENABLED,
    BUILTIN_WEB_SMOKE_SKIP_UNAVAILABLE,
    VERIFY_GATE_ENABLED,
    VERIFY_GATE_MAX_RETRIES,
    VERIFY_GATE_SKIP_WITHOUT_FULL,
    WORK_CLAIM_GATE_ENABLED,
)
from core.llm_chat import complete_chat
from core import lmstudio
from core.context_manager import trim_context
from core.conversation import build_system_prompt_for_turn
from core.turn_integrity import (
    collect_target_paths,
    failing_targets,
    target_file_nudge,
    user_fix_intent,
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
    builtin_web_smoke_nudge_message,
    evaluate_builtin_web_smoke,
)
from tools.project_verify import evaluate_verify_gate, verify_gate_nudge_message
from tools.verification import (
    EDIT_TOUCH_TOOLS,
    evaluate_syntax_gate,
    syntax_gate_nudge_message,
)


from core.text_sanitize import strip_think_blocks  # noqa: E402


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


def assistant_promised_action_without_tools(text: str) -> bool:
    t = text.strip()
    if not t or len(t) < 12:
        return False
    if _DONE_HINT.search(t):
        return False
    return bool(_PROMISED_ACTION.search(t))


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
    messages: list[dict[str, Any]] = field(default_factory=list)
    session_record: SessionRecord | None = None
    backups: BackupStore = field(init=False)
    client: OpenAI = field(init=False)
    cancel_event: threading.Event = field(init=False)
    _client_closed: bool = field(default=False, repr=False)

    def __post_init__(self) -> None:
        self.client = OpenAI(base_url=LM_STUDIO_BASE_URL, api_key=LM_STUDIO_API_KEY, timeout=600)
        self.cancel_event = threading.Event()
        self.backups = BackupStore(self.workspace)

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
            self.client = OpenAI(
                base_url=LM_STUDIO_BASE_URL, api_key=LM_STUDIO_API_KEY, timeout=600
            )
            self._client_closed = False
        if not self.messages:
            self.refresh_system_prompt()

    def refresh_system_prompt(self) -> None:
        prompt = build_system_prompt_for_turn(
            self.workspace,
            self.permission,
            planning=self.planning_mode,
            asking=self.ask_mode,
        )
        if self.messages and self.messages[0].get("role") == "system":
            self.messages[0] = {"role": "system", "content": prompt}
        else:
            self.messages.insert(0, {"role": "system", "content": prompt})

    def persist(self, last_user_preview: str | None = None) -> None:
        if not self.session_record:
            return
        if last_user_preview:
            self.session_record.touch(last_user_preview)
        self.session_record.messages = self.messages
        self.session_record.model_id = self.model_id
        self.session_record.permission = self.permission.value
        self.session_record.modified_files = [c.relative_path for c in self.backups.changes[-50:]]
        self.session_record.save()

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
        if image_paths:
            ui.status(f"Sent {len(image_paths)} image(s) with your message.")
        self.messages = trim_context(self.messages)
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
        syntax_gate_retries = 0
        verify_gate_retries = 0
        work_claim_retries = 0
        touched_paths: set[str] = set()
        successful_edits = 0
        failed_edits: list[dict[str, str]] = []

        ui.begin_turn_activity()
        try:
            for iteration in range(1, MAX_AGENT_ITERATIONS + 1):
                ui.iteration_start(iteration)
                ui.llm_wait_start(iteration, self.model_id)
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
                    use_stream = bool(self.streaming and LLM_STREAM_RESPONSE)

                    def _on_live(hint: str) -> None:
                        if hasattr(ui, "llm_live_preview"):
                            ui.llm_live_preview(hint, iteration, self.model_id)

                    message, llm_err = complete_chat(
                        self.client,
                        model=self.model_id,
                        messages=self.messages,
                        tools=tools,
                        stream=use_stream,
                        on_live=_on_live if use_stream else None,
                        should_cancel=self.cancel_event.is_set,
                    )
                    if self.cancel_event.is_set():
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
                        message, llm_err = complete_chat(
                            self.client,
                            model=self.model_id,
                            messages=self.messages,
                            tools=tools,
                            stream=False,
                            should_cancel=self.cancel_event.is_set,
                        )
                    if self.cancel_event.is_set() or llm_err == "Cancelled":
                        return AgentRunResult(
                            False,
                            assistant_text=final_text,
                            iterations=iteration,
                            error="Turn cancelled.",
                        )
                    if llm_err:
                        return AgentRunResult(False, error=llm_err, iterations=iteration)
                finally:
                    stop_heartbeat.set()
                    ui.llm_wait_end()

                assistant_content = strip_think_blocks(message.content or "")
                tool_calls = message.tool_calls or []

                assistant_msg: dict[str, Any] = {"role": "assistant", "content": message.content or ""}
                if tool_calls:
                    assistant_msg["tool_calls"] = [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments or "{}",
                            },
                        }
                        for tc in tool_calls
                    ]
                self.messages.append(assistant_msg)

                if tool_calls:
                    if assistant_content:
                        ui.assistant_message(assistant_content)
                    ui.activity_note(f"Model returned {len(tool_calls)} tool call(s)")
                    for tc in tool_calls:
                        name = tc.function.name
                        args = tc.function.arguments or "{}"
                        ui.tool_call(name, args)
                        needs, reason, pkg_req = tool_needs_confirmation(name, args)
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
                            tool_path = ""
                            try:
                                tool_path = str(json.loads(args).get("path", "") or "").strip()
                            except json.JSONDecodeError:
                                pass
                            run_label = f"Running {name}"
                            if tool_path:
                                run_label += f" → {tool_path}"
                            ui.activity_note(f"{run_label}…")
                            result = execute_tool(name, args, ctx)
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
                            SHOW_EDIT_DIFF_ON_SAVE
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
                    self.messages = trim_context(self.messages)
                    continue

                if assistant_content:
                    ui.assistant_message(assistant_content)
                final_text = assistant_content

                if SYNTAX_GATE_ENABLED and touched_paths:
                    gate_report = evaluate_syntax_gate(
                        self.workspace,
                        touched_paths,
                        strict_unknown=SYNTAX_GATE_STRICT_UNKNOWN,
                    )
                    ui.syntax_gate_summary(gate_report)
                    if not gate_report.passed:
                        gate_blocked = True
                        if syntax_gate_retries < SYNTAX_GATE_MAX_RETRIES:
                            syntax_gate_retries += 1
                            ui.status(
                                "Syntax gate blocked completion — asking model to fix errors…"
                            )
                            ui.activity_note(
                                f"Syntax gate retry {syntax_gate_retries}/{SYNTAX_GATE_MAX_RETRIES}"
                            )
                            self.messages.append(
                                {
                                    "role": "user",
                                    "content": syntax_gate_nudge_message(gate_report),
                                }
                            )
                            self.messages = trim_context(self.messages)
                            continue
                        self.persist(last_user_preview=user_text)
                        return AgentRunResult(
                            False,
                            assistant_text=final_text,
                            iterations=iteration,
                            error=(
                                "Syntax verification still failing on edited files after "
                                f"{SYNTAX_GATE_MAX_RETRIES} retries. Open the files or run validate_syntax."
                            ),
                        )

                if BUILTIN_WEB_SMOKE_ENABLED and touched_paths:
                    web_smoke = evaluate_builtin_web_smoke(
                        self.workspace,
                        touched_paths,
                        skip_if_unavailable=BUILTIN_WEB_SMOKE_SKIP_UNAVAILABLE,
                    )
                    if (
                        web_smoke.hooks_run
                        or web_smoke.failures
                        or web_smoke.skipped
                    ):
                        ui.verify_gate_summary(web_smoke)
                    if not web_smoke.passed:
                        if verify_gate_retries < VERIFY_GATE_MAX_RETRIES:
                            verify_gate_retries += 1
                            ui.status(
                                "Web smoke gate blocked completion — asking model to fix…"
                            )
                            ui.activity_note(
                                f"Web smoke retry {verify_gate_retries}/{VERIFY_GATE_MAX_RETRIES}"
                            )
                            self.messages.append(
                                {
                                    "role": "user",
                                    "content": builtin_web_smoke_nudge_message(web_smoke),
                                }
                            )
                            self.messages = trim_context(self.messages)
                            continue
                        self.persist(last_user_preview=user_text)
                        return AgentRunResult(
                            False,
                            assistant_text=final_text,
                            iterations=iteration,
                            error=(
                                "Built-in browser smoke still failing after "
                                f"{VERIFY_GATE_MAX_RETRIES} retries. Run /doctor in mAgent."
                            ),
                        )

                if VERIFY_GATE_ENABLED and touched_paths:
                    verify_report = evaluate_verify_gate(
                        self.workspace,
                        touched_paths,
                        permission=self.permission,
                        skip_without_full=VERIFY_GATE_SKIP_WITHOUT_FULL,
                    )
                    if verify_report.config_path and (
                        verify_report.hooks_run
                        or verify_report.failures
                        or verify_report.skipped
                    ):
                        ui.verify_gate_summary(verify_report)
                    if not verify_report.passed:
                        if verify_gate_retries < VERIFY_GATE_MAX_RETRIES:
                            verify_gate_retries += 1
                            ui.status(
                                "Verify gate blocked completion — asking model to fix or explain…"
                            )
                            ui.activity_note(
                                f"Verify gate retry {verify_gate_retries}/{VERIFY_GATE_MAX_RETRIES}"
                            )
                            self.messages.append(
                                {
                                    "role": "user",
                                    "content": verify_gate_nudge_message(verify_report),
                                }
                            )
                            self.messages = trim_context(self.messages)
                            continue
                        self.persist(last_user_preview=user_text)
                        return AgentRunResult(
                            False,
                            assistant_text=final_text,
                            iterations=iteration,
                            error=(
                                "Project verify.yaml hooks still failing after "
                                f"{VERIFY_GATE_MAX_RETRIES} retries. See /verify or fix commands."
                            ),
                        )

                if (
                    not self.ask_mode
                    and WORK_CLAIM_GATE_ENABLED
                    and work_claim_without_disk_edit(
                        user_text,
                        final_text,
                        successful_edits=successful_edits,
                    )
                ):
                    if work_claim_retries < MAX_WORK_CLAIM_RETRIES:
                        work_claim_retries += 1
                        ui.status(
                            "Work-claim gate: chat described a fix but disk was not updated — continuing…"
                        )
                        ui.activity_note(f"Work-claim retry {work_claim_retries}/{MAX_WORK_CLAIM_RETRIES}")
                        self.messages.append(
                            {
                                "role": "user",
                                "content": work_claim_nudge(
                                    user_text=user_text,
                                    failed_edits=failed_edits,
                                ),
                            }
                        )
                        self.messages = trim_context(self.messages)
                        continue
                    self.persist(last_user_preview=user_text)
                    return AgentRunResult(
                        False,
                        assistant_text=final_text,
                        iterations=iteration,
                        error=(
                            "Agent described file changes without a successful edit_file/write_file. "
                            "Check the file on disk and retry."
                        ),
                    )

                if not self.ask_mode and TARGET_FILE_GATE_ENABLED and (
                    user_fix_intent(user_text) or touched_paths or _DONE_HINT.search(final_text)
                ):
                    targets = collect_target_paths(
                        user_text, final_text, self.workspace
                    )
                    targets |= touched_paths
                    target_failures = failing_targets(self.workspace, targets)
                    if target_failures:
                        if work_claim_retries < MAX_WORK_CLAIM_RETRIES:
                            work_claim_retries += 1
                            ui.status(
                                "Target-file gate: named files still invalid on disk — continuing…"
                            )
                            ui.activity_note(
                                f"Target-file gate retry {work_claim_retries}/{MAX_WORK_CLAIM_RETRIES}"
                            )
                            self.messages.append(
                                {
                                    "role": "user",
                                    "content": target_file_nudge(target_failures),
                                }
                            )
                            self.messages = trim_context(self.messages)
                            continue
                        self.persist(last_user_preview=user_text)
                        return AgentRunResult(
                            False,
                            assistant_text=final_text,
                            iterations=iteration,
                            error="Target file(s) still fail syntax on disk after retries.",
                        )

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
                    self.messages.append(
                        {
                            "role": "user",
                            "content": (
                                "Continue the same task now: use the appropriate tools "
                                "immediately to do what you just described. Do not only "
                                "describe — call tools in this turn, or say clearly that "
                                "the task is finished."
                            ),
                        }
                    )
                    self.messages = trim_context(self.messages)
                    continue

                self.persist(last_user_preview=user_text)
                return AgentRunResult(True, assistant_text=final_text, iterations=iteration)

            self.persist(last_user_preview=user_text)
            return AgentRunResult(
                False,
                assistant_text=final_text,
                iterations=MAX_AGENT_ITERATIONS,
                error=f"Stopped after {MAX_AGENT_ITERATIONS} tool steps (safety limit).",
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
        self.messages = trim_context(self.messages)

        plan_messages = list(self.messages)
        sys_prompt = build_system_prompt_for_turn(
            self.workspace, self.permission, planning=True
        )
        if plan_messages and plan_messages[0].get("role") == "system":
            plan_messages[0] = {"role": "system", "content": sys_prompt}
        else:
            plan_messages.insert(0, {"role": "system", "content": sys_prompt})

        ui.begin_turn_activity()
        ui.activity_note("Plan mode — no tools, waiting for model…")
        try:
            ui.llm_wait_start(1, self.model_id)
            use_stream = bool(self.streaming and LLM_STREAM_RESPONSE)

            def _plan_live(hint: str) -> None:
                if hasattr(ui, "llm_live_preview"):
                    ui.llm_live_preview(hint, 1, self.model_id)

            message, llm_err = complete_chat(
                self.client,
                model=self.model_id,
                messages=plan_messages,
                tools=None,
                stream=use_stream,
                on_live=_plan_live if use_stream else None,
                should_cancel=self.cancel_event.is_set,
            )
            if llm_err and use_stream:
                message, llm_err = complete_chat(
                    self.client,
                    model=self.model_id,
                    messages=plan_messages,
                    tools=None,
                    stream=False,
                    should_cancel=self.cancel_event.is_set,
                )
            if self.cancel_event.is_set() or llm_err == "Cancelled":
                return AgentRunResult(False, error="Turn cancelled.", iterations=1)
            if llm_err:
                return AgentRunResult(False, error=llm_err, iterations=1)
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

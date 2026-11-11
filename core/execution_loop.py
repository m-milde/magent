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
    LLM_MAX_TOKENS,
    LLM_TEMPERATURE,
    LM_STUDIO_API_KEY,
    LM_STUDIO_BASE_URL,
    MAX_AGENT_ITERATIONS,
    PermissionMode,
    THINK_TAG_PATTERN,
)
from core import lmstudio
from core.context_manager import trim_context
from core.conversation import build_system_prompt, build_system_prompt_for_turn
from core.vision import build_user_content, model_supports_vision
from core.tool_registry import ToolContext, execute_tool, openai_tool_schemas
from interface.terminal_ui import AgentUI
from memory.session_memory import SessionRecord
from security.backups import BackupStore
from security.confirm import tool_needs_confirmation


def strip_think_blocks(text: str) -> str:
    return re.sub(THINK_TAG_PATTERN, "", text, flags=re.S | re.I).strip()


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
    pending_images: list[Path] = field(default_factory=list)
    messages: list[dict[str, Any]] = field(default_factory=list)
    session_record: SessionRecord | None = None
    backups: BackupStore = field(init=False)
    client: OpenAI = field(init=False)

    def __post_init__(self) -> None:
        self.client = OpenAI(base_url=LM_STUDIO_BASE_URL, api_key=LM_STUDIO_API_KEY, timeout=600)
        self.backups = BackupStore(self.workspace)
        if not self.messages:
            self.refresh_system_prompt()

    def refresh_system_prompt(self) -> None:
        prompt = build_system_prompt(self.workspace, self.permission)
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
        tools = openai_tool_schemas()
        ctx = ToolContext(workspace=self.workspace, permission=self.permission, backups=self.backups)
        final_text = ""

        ui.begin_turn_activity()
        try:
            for iteration in range(1, MAX_AGENT_ITERATIONS + 1):
                ui.iteration_start(iteration)
                ui.llm_wait_start(iteration, self.model_id)
                stop_heartbeat = threading.Event()

                def _heartbeat(step: int = iteration) -> None:
                    elapsed = 0
                    while not stop_heartbeat.wait(4.0):
                        elapsed += 4
                        ui.llm_wait_tick(elapsed, step, self.model_id)

                pulse = threading.Thread(target=_heartbeat, daemon=True)
                pulse.start()
                try:
                    response = self.client.chat.completions.create(
                        model=self.model_id,
                        messages=self.messages,
                        tools=tools,
                        tool_choice="auto",
                        temperature=LLM_TEMPERATURE,
                        max_tokens=LLM_MAX_TOKENS,
                    )
                except Exception as e:
                    return AgentRunResult(False, error=str(e), iterations=iteration)
                finally:
                    stop_heartbeat.set()
                    ui.llm_wait_end()

                choice = response.choices[0]
                message = choice.message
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
                            ui.activity_note(f"Running {name}…")
                            result = execute_tool(name, args, ctx)
                        ui.tool_result(name, result)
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
            response = self.client.chat.completions.create(
                model=self.model_id,
                messages=plan_messages,
                temperature=LLM_TEMPERATURE,
                max_tokens=LLM_MAX_TOKENS,
            )
        except Exception as e:
            return AgentRunResult(False, error=str(e), iterations=1)
        finally:
            ui.llm_wait_end()
            ui.end_turn_activity()

        assistant_content = strip_think_blocks(response.choices[0].message.content or "")
        self.messages.append({"role": "assistant", "content": response.choices[0].message.content or ""})
        if assistant_content:
            ui.assistant_message(assistant_content)
        self.persist(last_user_preview=user_text)
        ui.status("Plan ready. Use `/act` then ask to execute the plan (with tools).")
        return AgentRunResult(True, assistant_text=assistant_content, iterations=1)

# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

"""Completion gates (syntax, delivery, …) extracted from execution_loop for clarity."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import config
from config import MAX_WORK_CLAIM_RETRIES
from core.read_before_edit import (
    ReadBeforeEditGateReport,
    read_before_edit_gate_issues,
    read_before_edit_nudge,
)
from core.turn_completion import DeliveryGateReport, TurnTrustReport
from core.turn_integrity import (
    collect_target_paths,
    delivery_gate_issues,
    delivery_gate_nudge,
    failing_targets,
    target_file_nudge,
    user_fix_intent,
    work_claim_nudge,
    work_claim_without_disk_edit,
)
from interface.terminal_ui import AgentUI
from tools.verification import evaluate_syntax_gate, syntax_gate_nudge_message

GateAction = Literal["proceed", "retry", "fail"]


@dataclass
class GateStepResult:
    action: GateAction
    error: str | None = None
    nudge: str | None = None
    status_line: str | None = None
    activity_line: str | None = None


@dataclass
class SyntaxGateCounters:
    retries: int = 0


@dataclass
class TypecheckGateCounters:
    retries: int = 0


@dataclass
class DeliveryGateCounters:
    retries: int = 0


@dataclass
class WorkClaimGateCounters:
    retries: int = 0


@dataclass
class TargetFileGateCounters:
    retries: int = 0


@dataclass
class ReadBeforeEditGateCounters:
    retries: int = 0


def run_syntax_gate(
    *,
    workspace: Path,
    touched_paths: set[str],
    counters: SyntaxGateCounters,
    turn_trust: TurnTrustReport,
    ui: AgentUI,
) -> GateStepResult:
    if not config.SYNTAX_GATE_ENABLED or not touched_paths:
        return GateStepResult("proceed")
    gate_report = evaluate_syntax_gate(
        workspace,
        touched_paths,
        strict_unknown=config.SYNTAX_GATE_STRICT_UNKNOWN,
    )
    ui.syntax_gate_summary(gate_report)
    if gate_report.passed:
        turn_trust.syntax = "passed"
        return GateStepResult("proceed")
    if counters.retries < config.SYNTAX_GATE_MAX_RETRIES:
        counters.retries += 1
        return GateStepResult(
            "retry",
            nudge=syntax_gate_nudge_message(gate_report),
            status_line="Syntax gate blocked completion — asking model to fix errors…",
            activity_line=f"Syntax gate retry {counters.retries}/{config.SYNTAX_GATE_MAX_RETRIES}",
        )
    return GateStepResult(
        "fail",
        error=(
            "Syntax verification still failing on edited files after "
            f"{config.SYNTAX_GATE_MAX_RETRIES} retries. Open the files or run validate_syntax."
        ),
    )


def run_typecheck_gate(
    *,
    workspace: Path,
    touched_paths: set[str],
    counters: TypecheckGateCounters,
    ui: AgentUI,
) -> GateStepResult:
    if not config.TYPECHECK_GATE_ENABLED or not touched_paths:
        return GateStepResult("proceed")
    from tools.project_diagnostics import evaluate_project_typecheck

    tc_report = evaluate_project_typecheck(workspace, touched_paths)
    if tc_report.ran and tc_report.passed:
        ui.status(f"Typecheck gate: passed ({tc_report.tsconfig or 'tsc'})")
        return GateStepResult("proceed")
    if tc_report.ran and not tc_report.passed:
        if counters.retries < config.TYPECHECK_GATE_MAX_RETRIES:
            counters.retries += 1
            return GateStepResult(
                "retry",
                nudge=tc_report.nudge_message(),
                status_line="Typecheck gate blocked completion — fix TypeScript errors…",
                activity_line=(
                    f"Typecheck retry {counters.retries}/{config.TYPECHECK_GATE_MAX_RETRIES}"
                ),
            )
        return GateStepResult(
            "fail",
            error=(
                "Project tsc --noEmit still failing after "
                f"{config.TYPECHECK_GATE_MAX_RETRIES} retries."
            ),
        )
    return GateStepResult("proceed")


def run_read_before_edit_gate(
    *,
    workspace: Path,
    touched_paths: set[str],
    paths_read_this_turn: set[str],
    successful_edits: int,
    ask_mode: bool,
    counters: ReadBeforeEditGateCounters,
    turn_trust: TurnTrustReport,
    ui: AgentUI,
) -> GateStepResult:
    if (
        ask_mode
        or not config.READ_BEFORE_EDIT_GATE_ON_COMPLETE
        or not config.READ_BEFORE_EDIT_ENABLED
        or successful_edits <= 0
    ):
        return GateStepResult("proceed")
    rb_issues = read_before_edit_gate_issues(workspace, touched_paths, paths_read_this_turn)
    if not rb_issues:
        turn_trust.read_before_edit = "passed"
        return GateStepResult("proceed")
    ui.read_before_edit_summary(ReadBeforeEditGateReport(passed=False, issues=rb_issues))
    if counters.retries < MAX_WORK_CLAIM_RETRIES:
        counters.retries += 1
        return GateStepResult(
            "retry",
            nudge=read_before_edit_nudge(rb_issues),
            status_line="Read-before-edit gate — read_file then edit again…",
        )
    return GateStepResult(
        "fail",
        error=(
            "Edited files were not read_file'd this turn before writing. " f"{rb_issues[0]}"
        ),
    )


def run_delivery_gate(
    *,
    user_text: str,
    assistant_text: str,
    touched_paths: set[str],
    workspace: Path,
    file_digests_before: dict[str, str],
    successful_edits: int,
    ask_mode: bool,
    counters: DeliveryGateCounters,
    turn_trust: TurnTrustReport,
    ui: AgentUI,
) -> GateStepResult:
    if ask_mode or not config.DELIVERY_GATE_ENABLED or successful_edits <= 0:
        return GateStepResult("proceed")
    delivery_issues = delivery_gate_issues(
        user_text=user_text,
        assistant_text=assistant_text,
        touched_paths=touched_paths,
        workspace=workspace,
        file_digests_before=file_digests_before,
    )
    if not delivery_issues:
        turn_trust.delivery = "passed"
        return GateStepResult("proceed")
    ui.delivery_gate_summary(DeliveryGateReport(passed=False, issues=delivery_issues))
    if counters.retries < MAX_WORK_CLAIM_RETRIES:
        counters.retries += 1
        return GateStepResult(
            "retry",
            nudge=delivery_gate_nudge(delivery_issues),
            status_line="Delivery gate: live page file does not match the task — continuing…",
            activity_line=f"Delivery gate retry {counters.retries}/{MAX_WORK_CLAIM_RETRIES}",
        )
    return GateStepResult(
        "fail",
        error=(
            "Task claimed done but the live HTML path or file content did not match. "
            f"{delivery_issues[0]}"
        ),
    )


def run_work_claim_gate(
    *,
    user_text: str,
    assistant_text: str,
    successful_edits: int,
    failed_edits: list[dict],
    ask_mode: bool,
    counters: WorkClaimGateCounters,
    ui: AgentUI,
) -> GateStepResult:
    if (
        ask_mode
        or not config.WORK_CLAIM_GATE_ENABLED
        or not work_claim_without_disk_edit(user_text, assistant_text, successful_edits=successful_edits)
    ):
        return GateStepResult("proceed")
    if counters.retries < MAX_WORK_CLAIM_RETRIES:
        counters.retries += 1
        return GateStepResult(
            "retry",
            nudge=work_claim_nudge(user_text=user_text, failed_edits=failed_edits),
            status_line="Work-claim gate: chat described a fix but disk was not updated — continuing…",
            activity_line=f"Work-claim retry {counters.retries}/{MAX_WORK_CLAIM_RETRIES}",
        )
    return GateStepResult(
        "fail",
        error=(
            "Agent described file changes without a successful edit_file/write_file. "
            "Check the file on disk and retry."
        ),
    )


def run_target_file_gate(
    *,
    user_text: str,
    assistant_text: str,
    touched_paths: set[str],
    workspace: Path,
    done_hint_re: Any,
    counters: TargetFileGateCounters,
    ask_mode: bool,
    ui: AgentUI,
) -> GateStepResult:
    if ask_mode or not config.TARGET_FILE_GATE_ENABLED:
        return GateStepResult("proceed")
    if not (user_fix_intent(user_text) or touched_paths or done_hint_re.search(assistant_text)):
        return GateStepResult("proceed")
    targets = collect_target_paths(user_text, assistant_text, workspace)
    targets |= touched_paths
    target_failures = failing_targets(workspace, targets)
    if not target_failures:
        return GateStepResult("proceed")
    if counters.retries < MAX_WORK_CLAIM_RETRIES:
        counters.retries += 1
        return GateStepResult(
            "retry",
            nudge=target_file_nudge(target_failures),
            status_line="Target-file gate: named files still invalid on disk — continuing…",
            activity_line=f"Target-file gate retry {counters.retries}/{MAX_WORK_CLAIM_RETRIES}",
        )
    return GateStepResult(
        "fail",
        error="Target file(s) still fail syntax on disk after retries.",
    )


def emit_gate_retry(
    step: GateStepResult,
    messages: list[dict[str, Any]],
    ui: AgentUI,
    trim_messages: Any,
) -> bool:
    """UI + guidance for a retry step. Returns True when the turn loop should continue."""
    if step.action != "retry":
        return False
    if step.status_line:
        ui.status(step.status_line)
    if step.activity_line:
        ui.activity_note(step.activity_line)
    if step.nudge:
        from core.turn_guidance import push_guidance

        push_guidance(messages, step.nudge)
    trim_messages(ui)
    return True
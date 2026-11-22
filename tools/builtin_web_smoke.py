# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

"""Headless browser smoke for static HTML/CSS/JS workspaces (mAgent-owned Playwright)."""

from __future__ import annotations

import functools
import http.server
import socket
import threading
from pathlib import Path, PurePosixPath
from typing import Any

from config import (
    BUILTIN_WEB_SMOKE_CONTRAST,
    BUILTIN_WEB_SMOKE_DOM_LAYOUT,
    BUILTIN_WEB_SMOKE_SCREENSHOTS,
)
from tools.project_verify import VerifyGateReport
from tools.verification import audit_html_sources
from tools.web_smoke_dom import audit_flex_orphan_siblings
from tools.web_smoke_styles import audit_page_contrast
from tools.web_smoke_vision import smoke_screenshot_dir

WEB_TOUCH_SUFFIXES = frozenset({".html", ".htm", ".css", ".js"})
ENTRY_CANDIDATES = ("index.html", "Index.html")

GATE_TITLE = "builtin web smoke (Playwright)"


def _touched_web_files(touched: list[str]) -> bool:
    for rel in touched:
        suffix = PurePosixPath(rel.replace("\\", "/")).suffix.lower()
        if suffix in WEB_TOUCH_SUFFIXES:
            return True
    return False


def _entry_html(workspace: Path) -> Path | None:
    for name in ENTRY_CANDIDATES:
        candidate = workspace / name
        if candidate.is_file():
            return candidate
    return None


def _html_paths_to_audit(workspace: Path, entry_rel: str, touched_paths: list[str] | None) -> list[str]:
    paths = {entry_rel.replace("\\", "/")}
    for rel in touched_paths or []:
        norm = rel.replace("\\", "/")
        if PurePosixPath(norm).suffix.lower() in (".html", ".htm"):
            paths.add(norm)
    return sorted(paths)


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


class _QuietHandler(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *_args: Any) -> None:
        return


def _serve(workspace: Path, port: int) -> http.server.HTTPServer:
    handler = functools.partial(_QuietHandler, directory=str(workspace.resolve()))
    return http.server.HTTPServer(("127.0.0.1", port), handler)


def doctor_web_smoke_lines() -> list[str]:
    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return [
            "builtin web smoke: playwright package missing — reinstall mAgent venv (requirements.txt)"
        ]
    try:
        with sync_playwright() as pw:
            exe = Path(pw.chromium.executable_path)
            if exe.is_file():
                return [f"builtin web smoke: OK — Chromium ({exe.name})"]
            return [
                "builtin web smoke: Chromium missing — from mAgent folder run: "
                "python -m playwright install chromium"
            ]
    except Exception as e:
        return [f"builtin web smoke: check failed — {e!s}"[:120]]


def _rel_smoke_path(workspace: Path, filename: str) -> str:
    return (smoke_screenshot_dir(workspace) / filename).relative_to(workspace.resolve()).as_posix()


def _run_checks(
    workspace: Path,
    port: int,
    entry_rel: str,
    *,
    capture_screenshots: bool,
    dom_layout_check: bool,
) -> tuple[list[str], list[str]]:
    from playwright.sync_api import sync_playwright

    js_errors: list[str] = []
    failures: list[str] = []
    artifacts: list[str] = []
    url = f"http://127.0.0.1:{port}/{entry_rel.replace(chr(92), '/')}"
    shot_dir = smoke_screenshot_dir(workspace) if capture_screenshots else None

    with sync_playwright() as pw:
        browser = pw.chromium.launch(headless=True)
        try:
            page = browser.new_page(
                color_scheme="light",
                viewport={"width": 1280, "height": 720},
            )
            page.on("pageerror", lambda err: js_errors.append(str(err)))
            resp = page.goto(url, wait_until="domcontentloaded", timeout=25_000)
            if resp is None or not resp.ok:
                status = resp.status if resp else "no response"
                return [f"GET {entry_rel} failed (HTTP {status})"], artifacts
            page.wait_for_timeout(150)
            if js_errors:
                return [f"JavaScript error on load: {js_errors[0][:500]}"], artifacts

            if dom_layout_check:
                layout_issues = audit_flex_orphan_siblings(page)
                if layout_issues:
                    return layout_issues[:3], artifacts

            if shot_dir is not None:
                light_path = shot_dir / "smoke-light.png"
                page.screenshot(path=str(light_path), full_page=True)
                artifacts.append(_rel_smoke_path(workspace, "smoke-light.png"))

            if BUILTIN_WEB_SMOKE_CONTRAST:
                failures.extend(audit_page_contrast(page, theme="light"))

            toggle = page.locator("#theme-toggle")
            if toggle.count() > 0 and toggle.first.is_visible():
                body = page.locator("body")
                bg_before = body.evaluate("el => getComputedStyle(el).backgroundColor")
                toggle.first.click()
                page.wait_for_timeout(350)
                if not body.evaluate("el => el.classList.contains('dark-mode')"):
                    return [
                        "#theme-toggle clicked but body has no dark-mode class — check js/scripts.js"
                    ], artifacts
                bg_after = body.evaluate("el => getComputedStyle(el).backgroundColor")
                if bg_after == bg_before:
                    return [
                        "Theme toggle: body.dark-mode set but background did not change — "
                        "map dark-mode in CSS (e.g. body.dark-mode { background-color: ... })"
                    ], artifacts
                if shot_dir is not None:
                    dark_path = shot_dir / "smoke-dark.png"
                    page.screenshot(path=str(dark_path), full_page=True)
                    artifacts.append(_rel_smoke_path(workspace, "smoke-dark.png"))
                if BUILTIN_WEB_SMOKE_CONTRAST:
                    failures.extend(audit_page_contrast(page, theme="dark"))
        finally:
            browser.close()
    return failures, artifacts


def should_run_builtin_web_smoke(workspace: Path, touched_paths: set[str] | list[str]) -> bool:
    touched = [p.replace("\\", "/") for p in touched_paths]
    if not touched or not _touched_web_files(touched):
        return False
    return _entry_html(workspace) is not None


def _execute_web_smoke(
    ws: Path,
    entry_rel: str,
    *,
    skip_if_unavailable: bool,
    touched_paths: list[str] | None = None,
) -> VerifyGateReport:
    report = VerifyGateReport(config_path=None, title=GATE_TITLE)
    html_audit = audit_html_sources(ws, _html_paths_to_audit(ws, entry_rel, touched_paths))
    if html_audit:
        report.failures.append(
            {"name": "HTML structure", "error": html_audit[0]},
        )
        if len(html_audit) > 1:
            extra = "; ".join(html_audit[1:3])
            report.failures[0]["error"] = f"{report.failures[0]['error']} | {extra}"[:2000]
        report.passed = False
        return report
    try:
        from playwright.sync_api import sync_playwright  # noqa: F401
    except ImportError:
        if skip_if_unavailable:
            report.skipped.append(
                {
                    "name": GATE_TITLE,
                    "reason": "Playwright not installed in mAgent venv",
                }
            )
            report.passed = True
            return report
        report.failures.append(
            {
                "name": GATE_TITLE,
                "error": "Playwright missing — pip install -r requirements.txt in mAgent folder",
            }
        )
        report.passed = False
        return report

    port = _free_port()
    server = _serve(ws, port)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        failures, artifacts = _run_checks(
            ws,
            port,
            entry_rel,
            capture_screenshots=BUILTIN_WEB_SMOKE_SCREENSHOTS,
            dom_layout_check=BUILTIN_WEB_SMOKE_DOM_LAYOUT,
        )
        report.artifacts = artifacts
    except Exception as e:
        msg = str(e)
        if skip_if_unavailable and "Executable doesn't exist" in msg:
            report.skipped.append(
                {
                    "name": GATE_TITLE,
                    "reason": "Run once: python -m playwright install chromium",
                }
            )
            report.passed = True
            return report
        report.failures.append({"name": GATE_TITLE, "error": msg[:2000]})
        report.passed = False
        return report
    finally:
        server.shutdown()
        thread.join(timeout=5)

    if failures:
        report.failures.append({"name": GATE_TITLE, "error": failures[0]})
        report.passed = False
        return report

    report.hooks_run.append(GATE_TITLE)
    report.passed = True
    return report


def run_builtin_web_smoke_now(
    workspace: Path,
    *,
    skip_if_unavailable: bool,
) -> VerifyGateReport:
    """Headless smoke on demand (slash command / run_web_smoke tool)."""
    ws = workspace.resolve()
    entry = _entry_html(ws)
    if entry is None:
        report = VerifyGateReport(config_path=None, title=GATE_TITLE)
        report.failures.append(
            {"name": GATE_TITLE, "error": "No index.html in workspace root"}
        )
        report.passed = False
        return report
    entry_rel = entry.relative_to(ws).as_posix()
    return _execute_web_smoke(ws, entry_rel, skip_if_unavailable=skip_if_unavailable)


def tool_run_web_smoke(workspace: Path, *, skip_if_unavailable: bool) -> dict[str, Any]:
    report = run_builtin_web_smoke_now(workspace, skip_if_unavailable=skip_if_unavailable)
    out: dict[str, Any] = {
        "success": True,
        "passed": report.passed,
        "skipped": bool(report.skipped),
        "hooks_run": list(report.hooks_run),
    }
    if report.failures:
        out["passed"] = False
        out["error"] = report.failures[0].get("error", "web smoke failed")
        out["failures"] = report.failures
    if report.skipped:
        out["skipped_reason"] = report.skipped[0].get("reason", "skipped")
    if report.artifacts:
        out["screenshots"] = list(report.artifacts)
    if report.passed and report.hooks_run:
        out["message"] = (
            "Built-in headless Chromium smoke passed (mAgent venv). "
            "Checks HTML structure, DOM layout (flex/grid orphans), load, JS, theme toggle, "
            "WCAG-style contrast (light+dark), screenshots."
        )
        if report.artifacts:
            out["message"] += f" Screenshots: {', '.join(report.artifacts)}"
    return out


def evaluate_builtin_web_smoke(
    workspace: Path,
    touched_paths: set[str] | list[str],
    *,
    skip_if_unavailable: bool,
) -> VerifyGateReport:
    ws = workspace.resolve()
    report = VerifyGateReport(config_path=None, title=GATE_TITLE)
    if not should_run_builtin_web_smoke(ws, touched_paths):
        report.passed = True
        return report

    entry = _entry_html(ws)
    assert entry is not None
    entry_rel = entry.relative_to(ws).as_posix()
    return _execute_web_smoke(
        ws,
        entry_rel,
        skip_if_unavailable=skip_if_unavailable,
        touched_paths=[p.replace("\\", "/") for p in touched_paths],
    )


def apply_vision_review_to_smoke_report(
    report: VerifyGateReport,
    vision: dict,
    *,
    title: str = "web smoke vision review",
) -> None:
    if vision.get("skipped"):
        report.skipped.append(
            {
                "name": title,
                "reason": vision.get("reason", "skipped")[:200],
            }
        )
        return
    if vision.get("passed"):
        report.hooks_run.append(title)
        return
    report.passed = False
    report.failures.append(
        {
            "name": title,
            "error": vision.get("reason", "visual QA failed")[:2000],
        }
    )


def format_smoke_user_choice_prompt(report: VerifyGateReport) -> str:
    """Dialog body: optional fixes after the user's task is otherwise complete."""
    lines = [
        "BROWSER CHECK (optional)",
        "────────────────────────────",
        "Your edits can stay as they are. Playwright reported:",
        "",
    ]
    for item in report.failures[:8]:
        name = item.get("name", "check")
        err = str(item.get("error", "?"))[:500]
        lines.append(f"• {name}")
        lines.append(f"  {err}")
        lines.append("")
    if len(report.failures) > 8:
        lines.append(f"• … and {len(report.failures) - 8} more")
        lines.append("")
    for rel in report.artifacts[:4]:
        lines.append(f"• Screenshot: {rel}")
    lines.extend(
        [
            "",
            "Allow — agent runs another fix pass for these issues.",
            "Deny — finish now; re-check later with /smoke.",
        ]
    )
    return "\n".join(lines)


def builtin_web_smoke_nudge_message(report: VerifyGateReport) -> str:
    parts = [
        "Built-in browser smoke (mAgent Playwright) blocked finishing this turn.",
        "Fix the page or styles; user projects do not need their own Playwright/npm install.",
        "HTML structure / layout failures: fix matching open/close tags only (surgical edit_file), "
        "do not rewrite the whole file.",
        "",
    ]
    for item in report.failures:
        parts.append(f"• {item.get('name', 'web smoke')}")
        parts.append(f"  error: {item.get('error', '?')[:900]}")
        parts.append("")
    for rel in report.artifacts:
        parts.append(f"• Screenshot saved: {rel} — open in the workspace to compare.")
    parts.append("Run `/doctor` in mAgent to confirm Chromium is installed in the mAgent venv.")
    parts.append(
        "If vision review failed: fix CSS/theme contrast; re-run /smoke. "
        "If blocked because the model is not a VLM: switch LM Studio to a vision model "
        "or set BUILTIN_WEB_SMOKE_VISION_REQUIRED_ON_WEB_EDIT=False in mAgent config."
    )
    return "\n".join(parts)

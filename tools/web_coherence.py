# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

from __future__ import annotations

import re
from pathlib import Path

from security.workspace_guard import resolve_in_workspace

_WEB_EXT = frozenset({".html", ".htm", ".js", ".mjs", ".css", ".scss"})
_LOCAL_ASSET = re.compile(
    r"""(?:src|href)\s*=\s*["']([^"']+\.(?:js|mjs|cjs|css|scss))["']""",
    re.I,
)
_JS_CLASS = re.compile(
    r"""classList\.(?:add|toggle|remove)\s*\(\s*['"]([\w-]+)['"]""",
    re.I,
)
_JS_ID = re.compile(r"""getElementById\s*\(\s*['"]([\w-]+)['"]""", re.I)
_HTML_ID = re.compile(r"""\bid\s*=\s*["']([\w-]+)["']""", re.I)


def local_asset_hrefs(html_text: str) -> list[str]:
    """Relative .css/.js paths from href/src in HTML (deduped, order preserved)."""
    out: list[str] = []
    seen: set[str] = set()
    for m in _LOCAL_ASSET.finditer(html_text):
        rel = m.group(1).split("?")[0].strip().replace("\\", "/")
        if rel.startswith(("http://", "https://", "//", "data:")):
            continue
        if rel not in seen:
            seen.add(rel)
            out.append(rel)
    return out


def find_missing_local_assets(workspace: Path, html_paths: list[str]) -> list[str]:
    """Local linked assets referenced in HTML that are not yet files on disk."""
    missing: list[str] = []
    seen: set[str] = set()
    for path in html_paths:
        if Path(path).suffix.lower() not in (".html", ".htm"):
            continue
        try:
            target = resolve_in_workspace(workspace, path)
            text = target.read_text(encoding="utf-8", errors="replace")
        except (OSError, PermissionError):
            continue
        for rel in local_asset_hrefs(text):
            if rel in seen:
                continue
            seen.add(rel)
            try:
                asset = resolve_in_workspace(workspace, rel)
            except PermissionError:
                continue
            if not asset.is_file():
                missing.append(rel)
    return missing


def expand_web_related_paths(workspace: Path, paths: list[str]) -> set[str]:
    """When HTML is touched, also check linked local JS/CSS (theme bugs span files)."""
    out = {p.replace("\\", "/") for p in paths}
    for path in list(out):
        if Path(path).suffix.lower() not in (".html", ".htm"):
            continue
        try:
            target = resolve_in_workspace(workspace, path)
            text = target.read_text(encoding="utf-8", errors="replace")
        except (OSError, PermissionError):
            continue
        for m in _LOCAL_ASSET.finditer(text):
            rel = m.group(1).split("?")[0].strip()
            if rel.startswith(("http://", "https://", "//", "data:")):
                continue
            out.add(rel.replace("\\", "/"))
    return {p for p in out if Path(p).suffix.lower() in _WEB_EXT}


def _read_workspace_text(workspace: Path, rel: str) -> str | None:
    try:
        return resolve_in_workspace(workspace, rel).read_text(encoding="utf-8", errors="replace")
    except (OSError, PermissionError):
        return None


def _css_defines_class(css: str, class_name: str) -> bool:
    if re.search(rf"\.{re.escape(class_name)}\b", css):
        return True
    if re.search(rf"body\.{re.escape(class_name)}\b", css):
        return True
    if re.search(rf"html\.{re.escape(class_name)}\b", css):
        return True
    return False


def lint_web_coherence(
    *,
    html_parts: list[tuple[str, str]],
    js_parts: list[tuple[str, str]],
    css_parts: list[tuple[str, str]],
) -> list[str]:
    issues: list[str] = []
    all_js = "\n".join(t for _, t in js_parts)
    all_css = "\n".join(t for _, t in css_parts)
    all_html = "\n".join(t for _, t in html_parts)

    for m in _JS_CLASS.finditer(all_js):
        cls = m.group(1)
        if all_css and not _css_defines_class(all_css, cls):
            issues.append(
                f"JS uses classList with '{cls}' but CSS has no .{cls} or body.{cls} rule "
                f"(toggle will not change appearance)."
            )

    html_ids = set(_HTML_ID.findall(all_html))
    for m in _JS_ID.finditer(all_js):
        el_id = m.group(1)
        if html_ids and el_id not in html_ids:
            issues.append(f"JS getElementById('{el_id}') but no matching id= in HTML.")

    for path, html in html_parts:
        low = html.lower()
        if low.count("</body>") > 1:
            issues.append(f"{path}: multiple </body> tags (invalid document).")
        if low.count("</html>") > 1:
            issues.append(f"{path}: multiple </html> tags (invalid document).")
        scripts = re.findall(r"<script\b[^>]*\bsrc\s*=", html, flags=re.I)
        if len(scripts) > len({s.strip() for s in scripts}):
            issues.append(f"{path}: duplicate <script src=…> inclusion.")

    return issues[:12]


def web_coherence_checks(workspace: Path, paths: list[str]) -> list[dict]:
    """Bundle-level checks for static HTML/CSS/JS. Returns failure dicts for the syntax gate."""
    expanded = expand_web_related_paths(workspace, paths)
    if not expanded:
        return []

    html_parts: list[tuple[str, str]] = []
    js_parts: list[tuple[str, str]] = []
    css_parts: list[tuple[str, str]] = []

    for rel in sorted(expanded):
        text = _read_workspace_text(workspace, rel)
        if text is None:
            continue
        ext = Path(rel).suffix.lower()
        if ext in (".html", ".htm"):
            html_parts.append((rel, text))
        elif ext in (".js", ".mjs", ".cjs"):
            js_parts.append((rel, text))
        elif ext in (".css", ".scss"):
            css_parts.append((rel, text))

    if not html_parts and not js_parts:
        return []

    issues = lint_web_coherence(
        html_parts=html_parts, js_parts=js_parts, css_parts=css_parts
    )
    if not issues:
        return []
    return [
        {
            "path": "web (HTML+CSS+JS)",
            "language": "web",
            "error": "; ".join(issues[:5]),
            "errors": issues,
        }
    ]

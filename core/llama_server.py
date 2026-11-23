# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# mAgent — local LM Studio coding agent (https://github.com/mmilde-tech/magent)
# Free use; no sale, rebrand, or profit from this software.
# See LICENSE.

"""Start llama.cpp `llama-server` in the background so mAgent needs only one terminal."""

from __future__ import annotations

import atexit
import os
import shlex
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

import config

LOG_PATH = config.AGENT_STATE_DIR / "llama-server.log"

_proc: subprocess.Popen | None = None
_job_handle = None


def _health_status() -> int | None:
    """HTTP status of /health (200 ready, 503 loading), or None when nothing listens."""
    try:
        with urllib.request.urlopen(f"{config.LM_STUDIO_HOST}/health", timeout=2) as resp:
            return resp.status
    except urllib.error.HTTPError as exc:
        return exc.code
    except Exception:
        return None


def log_tail(lines: int = 12) -> str:
    try:
        text = LOG_PATH.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return "\n".join(text.strip().splitlines()[-lines:])


def _kill_with_parent(proc: subprocess.Popen) -> None:
    """Windows: put the server in a job object so it dies even if the terminal is closed."""
    global _job_handle
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class BasicLimits(ctypes.Structure):
            _fields_ = [
                ("PerProcessUserTimeLimit", ctypes.c_int64),
                ("PerJobUserTimeLimit", ctypes.c_int64),
                ("LimitFlags", wintypes.DWORD),
                ("MinimumWorkingSetSize", ctypes.c_size_t),
                ("MaximumWorkingSetSize", ctypes.c_size_t),
                ("ActiveProcessLimit", wintypes.DWORD),
                ("Affinity", ctypes.c_size_t),
                ("PriorityClass", wintypes.DWORD),
                ("SchedulingClass", wintypes.DWORD),
            ]

        class IoCounters(ctypes.Structure):
            _fields_ = [
                (name, ctypes.c_uint64)
                for name in (
                    "ReadOperationCount",
                    "WriteOperationCount",
                    "OtherOperationCount",
                    "ReadTransferCount",
                    "WriteTransferCount",
                    "OtherTransferCount",
                )
            ]

        class ExtendedLimits(ctypes.Structure):
            _fields_ = [
                ("BasicLimitInformation", BasicLimits),
                ("IoInfo", IoCounters),
                ("ProcessMemoryLimit", ctypes.c_size_t),
                ("JobMemoryLimit", ctypes.c_size_t),
                ("PeakProcessMemoryUsed", ctypes.c_size_t),
                ("PeakJobMemoryUsed", ctypes.c_size_t),
            ]

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateJobObjectW.restype = wintypes.HANDLE
        kernel32.CreateJobObjectW.argtypes = (ctypes.c_void_p, wintypes.LPCWSTR)
        kernel32.SetInformationJobObject.argtypes = (
            wintypes.HANDLE,
            ctypes.c_int,
            ctypes.c_void_p,
            wintypes.DWORD,
        )
        kernel32.AssignProcessToJobObject.argtypes = (wintypes.HANDLE, wintypes.HANDLE)

        job = kernel32.CreateJobObjectW(None, None)
        if not job:
            return
        info = ExtendedLimits()
        info.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        job_object_extended_limit_information = 9
        kernel32.SetInformationJobObject(
            job, job_object_extended_limit_information, ctypes.byref(info), ctypes.sizeof(info)
        )
        kernel32.AssignProcessToJobObject(job, int(proc._handle))  # type: ignore[attr-defined]
        _job_handle = job
    except Exception:
        pass


def stop() -> None:
    global _proc
    if _proc is None or _proc.poll() is not None:
        _proc = None
        return
    _proc.terminate()
    try:
        _proc.wait(timeout=10)
    except subprocess.TimeoutExpired:
        _proc.kill()
    _proc = None


def ensure_running(status_cb: Callable[[str], None] | None = None) -> str | None:
    """Start llama-server when configured and not already up. Returns an error message or None."""
    global _proc
    if not config.LLAMA_SERVER_ENABLED:
        return None
    if _health_status() == 200:
        return None

    exe = Path(config.LLAMA_SERVER_EXE)
    model = Path(config.LLAMA_MODEL_PATH)
    if not exe.is_file():
        return f"llama-server not found: {exe} (check MAGENT_LLAMA_SERVER)."
    if not model.is_file():
        return f"Model file not found: {model} (check MAGENT_LLAMA_MODEL)."

    say = status_cb or (lambda msg: print(f"[mAgent] {msg}", flush=True))

    if _health_status() is None:
        url = urlparse(config.LM_STUDIO_HOST)
        cmd = [
            str(exe),
            "-m",
            str(model),
            "--alias",
            model.stem.lower(),
            "--host",
            url.hostname or "127.0.0.1",
            "--port",
            str(url.port or 8080),
            *shlex.split(config.LLAMA_SERVER_ARGS, posix=os.name != "nt"),
        ]
        config.AGENT_STATE_DIR.mkdir(parents=True, exist_ok=True)
        say(f"Starting llama-server with {model.name} …")
        with LOG_PATH.open("w", encoding="utf-8") as log:
            _proc = subprocess.Popen(
                cmd,
                stdout=log,
                stderr=subprocess.STDOUT,
                stdin=subprocess.DEVNULL,
                cwd=str(exe.parent),
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        _kill_with_parent(_proc)
        atexit.register(stop)

    say("Loading the model (first start can take a minute) …")
    deadline = time.monotonic() + config.LLAMA_START_TIMEOUT_SEC
    while time.monotonic() < deadline:
        if _health_status() == 200:
            say("Model ready.")
            return None
        if _proc is not None and _proc.poll() is not None:
            tail = log_tail()
            _proc = None
            return f"llama-server stopped while loading. Last log lines ({LOG_PATH}):\n{tail}"
        time.sleep(1)
    stop()
    return (
        f"llama-server did not become ready within {config.LLAMA_START_TIMEOUT_SEC}s. "
        f"See {LOG_PATH}."
    )

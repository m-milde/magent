# Shell safety (FULL permission)

mAgent is **not a sandbox**. When permission is **FULL**, `run_terminal` runs commands in your workspace with the host shell (PowerShell on Windows).

## Guard rails

- Regex blocklist in `tools/terminal.py` (destructive OS commands).
- Extra checks in `security/confirm.py` for installs, `rm -rf`, `sudo`, `find -delete`, etc.
- With `SHELL_CONFIRM_EVERY` (default **on** in `config.py`), each new shell command prompts **Allow/Deny** in FULL mode. Allowing once adds that **exact** command string to a session allowlist so repeats skip the dialog.

Set `MAGENT_SHELL_CONFIRM_EVERY=0` in the environment to disable per-command confirm (risky installs still prompt).

## Limits

Models can obfuscate commands (`python -c`, aliases, scripts). Treat FULL mode like running commands yourself.
# One-time: rename install folder from "Local agent" to "magent".
# Close Cursor/VS Code windows that use this folder first.

$parent = "E:\work"
$old = Join-Path $parent "Local agent"
$new = Join-Path $parent "magent"

if (-not (Test-Path -LiteralPath $old)) {
    if (Test-Path -LiteralPath $new) {
        Write-Host "Already done: $new"
        exit 0
    }
    Write-Error "Not found: $old"
    exit 1
}

if (Test-Path -LiteralPath $new) {
    Write-Error "Target already exists: $new — remove or merge manually."
    exit 1
}

try {
    Rename-Item -LiteralPath $old -NewName "magent"
    Write-Host "Renamed to $new"
    Write-Host "Re-open Cursor: File -> Open Folder -> $new"
    Write-Host "Then run: .\run.bat  (recreates .venv if needed)"
} catch {
    Write-Error "Rename failed (folder likely in use). Close Cursor and run this script again."
    exit 1
}

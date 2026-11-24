# Copyright (c) 2026 M.Milde <m.milde@gmail.com>
# Download llama.cpp Windows binaries into <kit-root>\runtime\llama\
param(
    [string]$KitRoot = "",
    [ValidateSet("auto", "cuda", "vulkan", "cpu")]
    [string]$Variant = "auto"
)

$ErrorActionPreference = "Stop"

function Test-NvidiaGpu {
    try {
        $o = & nvidia-smi -L 2>$null
        return $LASTEXITCODE -eq 0 -and $o
    } catch {
        return $false
    }
}

if (-not $KitRoot) {
    $envRoot = $env:MAGENT_KIT_ROOT
    if ($envRoot) {
        $KitRoot = $envRoot
    } else {
        $KitRoot = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
    }
}
$KitRoot = [System.IO.Path]::GetFullPath($KitRoot)
$dest = Join-Path $KitRoot "runtime\llama"
New-Item -ItemType Directory -Force -Path $dest | Out-Null

if ((Test-Path (Join-Path $dest "llama-server.exe")) -and -not $env:MAGENT_KIT_FORCE_LLAMA_DOWNLOAD) {
    Write-Host "llama-server.exe already in $dest (set MAGENT_KIT_FORCE_LLAMA_DOWNLOAD=1 to re-download)."
    exit 0
}

if ($Variant -eq "auto") {
    if (Test-NvidiaGpu) {
        $Variant = "cuda"
    } else {
        $Variant = "vulkan"
    }
}

Write-Host "Fetching llama.cpp release (variant: $Variant)..."
$release = Invoke-RestMethod -Uri "https://api.github.com/repos/ggml-org/llama.cpp/releases/latest"
$assets = $release.assets

$patterns = @{
    cuda   = @("bin-win-cuda-12.4-x64", "cudart-llama-bin-win-cuda-12.4-x64")
    vulkan = @("bin-win-vulkan-x64")
    cpu    = @("bin-win-cpu-x64")
}

$need = $patterns[$Variant]
$toFetch = @()
foreach ($pat in $need) {
    $asset = $assets | Where-Object { $_.name -like "*$pat*.zip" } | Select-Object -First 1
    if (-not $asset) {
        throw "No release asset matching '$pat' in $($release.tag_name). Download manually from $($release.html_url)"
    }
    $toFetch += $asset
}

$tmp = Join-Path $env:TEMP "magent-llama-bootstrap"
New-Item -ItemType Directory -Force -Path $tmp | Out-Null

foreach ($asset in $toFetch) {
    $zipPath = Join-Path $tmp $asset.name
    Write-Host "Downloading $($asset.name)..."
    Invoke-WebRequest -Uri $asset.browser_download_url -OutFile $zipPath
    Expand-Archive -Path $zipPath -DestinationPath $dest -Force
}

if (-not (Test-Path (Join-Path $dest "llama-server.exe"))) {
    throw "llama-server.exe not found after extract — check $dest"
}

Write-Host "OK: $(Join-Path $dest 'llama-server.exe')"
& (Join-Path $dest "llama-server.exe") --version
Write-Host "Optional: run --list-devices to confirm CUDA/Vulkan."
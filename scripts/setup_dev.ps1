# Edit AI - Windows development setup (PowerShell)
# Usage:  powershell -ExecutionPolicy Bypass -File scripts\setup_dev.ps1
$ErrorActionPreference = "Stop"
Set-Location (Join-Path $PSScriptRoot "..")

Write-Host "== Python 3.12 =="
py -3.12 --version
if ($LASTEXITCODE -ne 0) { Write-Error "Python 3.12 が見つかりません。https://www.python.org/ からインストールしてください。" }

if (-not (Test-Path .venv)) { py -3.12 -m venv .venv }
.\.venv\Scripts\python -m pip install --upgrade pip
.\.venv\Scripts\python -m pip install -e ".[dev]"

Write-Host "== 外部ツール =="
foreach ($t in "ffmpeg", "ffprobe", "ollama", "nvidia-smi") {
    $c = Get-Command $t -ErrorAction SilentlyContinue
    if ($c) { Write-Host "OK      $t  ($($c.Source))" } else { Write-Host "MISSING $t" }
}
Write-Host ""
Write-Host "FFmpeg が無い場合の例:  winget install Gyan.FFmpeg   (GPLビルド。配布時はライセンスに注意: docs/LICENSES.md)"
Write-Host "Ollama が無い場合の例:  winget install Ollama.Ollama"
Write-Host ""
.\.venv\Scripts\python -m editai --check-env
.\.venv\Scripts\python -m pytest -q

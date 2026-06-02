$ErrorActionPreference = "Stop"

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $root

$python = Join-Path $root ".venv\Scripts\python.exe"
$runner = Join-Path $root "run_bot.py"

if (-not (Test-Path $python)) {
    Write-Host "Khong tim thay Python venv: $python" -ForegroundColor Red
    Write-Host "Hay cai dependency truoc: .\.venv\Scripts\python.exe -m pip install -r requirements.txt"
    Read-Host "Nhan Enter de thoat"
    exit 1
}

if (-not (Test-Path $runner)) {
    Write-Host "Khong tim thay run_bot.py: $runner" -ForegroundColor Red
    Read-Host "Nhan Enter de thoat"
    exit 1
}

Write-Host ""
Write-Host "HOTD Automation Runner" -ForegroundColor Cyan
Write-Host "1. Chay 1 lan"
Write-Host "2. Chay loop lien tuc"
Write-Host "3. Dry-run 1 lan, khong roll"
Write-Host ""

do {
    $choice = Read-Host "Chon che do [1/2/3]"
} while ($choice -notin @("1", "2", "3"))

switch ($choice) {
    "1" {
        Write-Host "Dang chay 1 session..." -ForegroundColor Green
        & $python $runner --once
    }
    "2" {
        Write-Host "Dang chay loop lien tuc. Nhan Ctrl+C de dung." -ForegroundColor Green
        & $python $runner
    }
    "3" {
        Write-Host "Dang chay dry-run 1 session, khong roll..." -ForegroundColor Yellow
        & $python $runner --once --dry-run
    }
}

$exitCode = $LASTEXITCODE
Write-Host ""
Write-Host "Tool da ket thuc voi exit code: $exitCode"
Read-Host "Nhan Enter de dong cua so"
exit $exitCode

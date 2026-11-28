param(
    [switch]$InstallNmap
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

Write-Host "=== RADAR-93 Setup ===" -ForegroundColor Green

$VenvDir = Join-Path $Root "backend\.venv"
if (-not (Test-Path $VenvDir)) {
    Write-Host "[1/4] Creating Python virtual environment..." -ForegroundColor Cyan
    python -m venv $VenvDir
}

$PipExe = Join-Path $VenvDir "Scripts\pip.exe"
Write-Host "[2/4] Installing Python backend dependencies..." -ForegroundColor Cyan
& $PipExe install -r (Join-Path $Root "backend\requirements.txt")

Write-Host "[3/4] Installing and building frontend..." -ForegroundColor Cyan
Push-Location (Join-Path $Root "frontend")
try {
    & npm.cmd install
    & npm.cmd run build
} finally {
    Pop-Location
}

Write-Host "[4/4] Checking Tier-2 Pro capabilities (Nmap + Npcap)..." -ForegroundColor Cyan
$hasNmap = (Get-Command nmap -ErrorAction SilentlyContinue) -or (Test-Path "C:\Program Files (x86)\Nmap\nmap.exe") -or (Test-Path "C:\Program Files\Nmap\nmap.exe")
$hasNpcap = Test-Path "C:\Windows\System32\Npcap\wpcap.dll"

if (-not $hasNmap -or -not $hasNpcap) {
    Write-Host "Nmap/Npcap not fully detected. Tier-1 Native mode works out of the box." -ForegroundColor Yellow
    if ($InstallNmap) {
        Write-Host "Launching winget installer for Nmap + Npcap..." -ForegroundColor Cyan
        winget install Insecure.Nmap --accept-package-agreements --accept-source-agreements
    } else {
        Write-Host "To unlock Tier-2 L2 ARP & OS fingerprinting, run as Administrator:" -ForegroundColor Yellow
        Write-Host "  winget install Insecure.Nmap" -ForegroundColor White
    }
} else {
    Write-Host "Tier-2 Pro (Nmap + Npcap) detected!" -ForegroundColor Green
}

Write-Host "Setup complete. Run .\scripts\start.ps1 to launch RADAR-93." -ForegroundColor Green

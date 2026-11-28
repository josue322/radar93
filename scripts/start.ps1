param(
    [switch]$Dev,
    [switch]$Admin,
    [switch]$NoBrowser
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot

if ($Admin) {
    $isAdmin = ([Security.Principal.WindowsPrincipal] [Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $isAdmin) {
        $argList = @("-ExecutionPolicy", "Bypass", "-File", "`"$PSCommandPath`"")
        if ($Dev) { $argList += "-Dev" }
        if ($NoBrowser) { $argList += "-NoBrowser" }
        Start-Process powershell.exe -Verb RunAs -ArgumentList $argList
        exit 0
    }
}

$PythonExe = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    throw "Virtual environment not found. Run .\scripts\setup.ps1 first."
}

$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"

if ($Dev) {
    Write-Host "Starting RADAR-93 in DEV mode (Backend :8093 + Vite :5173)..." -ForegroundColor Green
    $backendProc = Start-Process -FilePath $PythonExe -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8093", "--reload" -WorkingDirectory $BackendDir -PassThru
    try {
        if (-not $NoBrowser) {
            Start-Sleep -Seconds 2
            Start-Process "http://127.0.0.1:5173"
        }
        Push-Location $FrontendDir
        & npm.cmd run dev
    } finally {
        Pop-Location
        if ($backendProc -and -not $backendProc.HasExited) {
            Stop-Process -Id $backendProc.Id -Force
        }
    }
} else {
    $distIndex = Join-Path $FrontendDir "dist\index.html"
    if (-not (Test-Path $distIndex)) {
        Write-Host "Building frontend bundle first..." -ForegroundColor Cyan
        Push-Location $FrontendDir
        try {
            & npm.cmd run build
        } finally {
            Pop-Location
        }
    }

    Write-Host "Starting RADAR-93 on http://127.0.0.1:8093 ..." -ForegroundColor Green
    if (-not $NoBrowser) {
        Start-Job -ScriptBlock { Start-Sleep -Seconds 2; Start-Process "http://127.0.0.1:8093" } | Out-Null
    }
    Push-Location $BackendDir
    try {
        & $PythonExe -m uvicorn app.main:app --host 127.0.0.1 --port 8093
    } finally {
        Pop-Location
    }
}

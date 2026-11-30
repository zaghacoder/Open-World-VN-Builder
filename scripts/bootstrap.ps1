<#
.SYNOPSIS
  Reproduce the Open World VN Builder Python and Studio environments.
.DESCRIPTION
  Creates .venv with Python 3.12, installs the exact lockfile, installs this
  checkout without re-resolving dependencies, installs Studio from npm ci, and
  runs the doctor. -CheckOnly inspects the current environment without changes.
#>
[CmdletBinding()]
param(
    [string]$Python = "py",
    [switch]$CheckOnly,
    [switch]$SkipStudio
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$Venv = Join-Path $RepoRoot ".venv"
$VenvPython = Join-Path $Venv "Scripts\python.exe"

function Invoke-Step {
    param([string]$Label, [scriptblock]$Action)
    Write-Host "==> $Label" -ForegroundColor Cyan
    & $Action
    if ($LASTEXITCODE -ne 0) {
        throw "$Label failed with exit code $LASTEXITCODE"
    }
}

if ($CheckOnly) {
    $DoctorPython = if (Test-Path $VenvPython) { $VenvPython } else { "python" }
    Invoke-Step "Doctor" { & $DoctorPython -m owvn_core doctor --root $RepoRoot }
    exit 0
}

if (-not (Test-Path $VenvPython)) {
    Write-Host "==> Creating .venv with Python 3.12" -ForegroundColor Cyan
    if ($Python -eq "py") {
        & py -3.12 -m venv $Venv
    } else {
        & $Python -m venv $Venv
    }
    if ($LASTEXITCODE -ne 0) {
        throw "Could not create .venv. Install Python 3.12 and retry, or pass -Python <path>."
    }
}

Invoke-Step "Checking Python 3.12+" {
    & $VenvPython -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 12) else 1)"
}
Invoke-Step "Installing pinned pip" {
    & $VenvPython -m pip install --upgrade "pip==25.0.1"
}
Invoke-Step "Installing locked Python dependencies" {
    & $VenvPython -m pip install -r (Join-Path $RepoRoot "requirements.lock")
}
Invoke-Step "Installing the core without re-resolving dependencies" {
    & $VenvPython -m pip install -e $RepoRoot --no-deps
}

if (-not $SkipStudio) {
    Push-Location (Join-Path $RepoRoot "apps\studio")
    try {
        Invoke-Step "Installing Studio dependencies from package-lock.json" {
            npm ci
        }
    } finally {
        Pop-Location
    }
}

Invoke-Step "Doctor" { & $VenvPython -m owvn_core doctor --root $RepoRoot }

Write-Host ""
Write-Host "Ready. Activate with: .venv\Scripts\Activate.ps1" -ForegroundColor Green
Write-Host "Set RENPY_SDK to the external RenPy 8.5.3 SDK for lint, tests, and launch."

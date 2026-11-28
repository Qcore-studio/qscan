param(
    [Parameter(Position = 0)]
    [string]$TargetPath,

    [switch]$NoOpen
)

$ErrorActionPreference = "Stop"

function Wait-BeforeExit {
    param([string]$Message = "Press Enter to close this window")
    [void](Read-Host $Message)
}

try {
    if ([string]::IsNullOrWhiteSpace($TargetPath)) {
        $TargetPath = Read-Host "Enter the code directory to scan"
    }

    if ([string]::IsNullOrWhiteSpace($TargetPath)) {
        throw "No code directory was provided."
    }

    $TargetPath = $TargetPath.Trim().Trim('"')
    $resolvedTarget = (Resolve-Path -LiteralPath $TargetPath -ErrorAction Stop).Path
    if (-not (Test-Path -LiteralPath $resolvedTarget -PathType Container)) {
        throw "The target is not a directory: $resolvedTarget"
    }

    $pythonCommand = Get-Command python -ErrorAction Stop
    $toolRoot = Split-Path -Parent $MyInvocation.MyCommand.Path

    Write-Host ""
    Write-Host "QScan is scanning: $resolvedTarget" -ForegroundColor Cyan
    Write-Host ""

    Push-Location -LiteralPath $toolRoot
    try {
        & $pythonCommand.Source -m qscan scan $resolvedTarget
        $scanResult = $LASTEXITCODE
    }
    finally {
        Pop-Location
    }

    $reportPath = Join-Path $resolvedTarget ".qscan-report\report.html"
    if ($scanResult -eq 0 -and (Test-Path -LiteralPath $reportPath -PathType Leaf)) {
        Write-Host ""
        if ($NoOpen) {
            Write-Host "Scan complete: $reportPath" -ForegroundColor Green
        }
        else {
            Write-Host "Scan complete. Opening the report..." -ForegroundColor Green
            Start-Process -FilePath $reportPath
        }
        exit 0
    }

    throw "The scan did not complete successfully. Exit code: $scanResult"
}
catch {
    Write-Host ""
    Write-Host "QScan could not start: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host ""
    Write-Host "Verify that the directory exists and Python 3.8 or newer is installed." -ForegroundColor Yellow
    Wait-BeforeExit
    exit 2
}

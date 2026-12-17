# Run the alpha daily pipeline locally — equivalent to the weekday GitHub Actions job.
# Requires alpha/.env with SUPABASE_URL and SUPABASE_KEY.
# INGEST_LIVE=1 is set automatically so yfinance fetches fresh market data.
# Output is appended to logs/alpha_daily.log beside this script.
#
# Run manually:   .\run_local.ps1
# Schedule:       ..\scripts\setup_local_schedule.ps1   (registers Mon-Fri 15:30)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$LogDir    = Join-Path $ScriptDir "logs"
$LogFile   = Join-Path $LogDir "alpha_daily.log"
$EnvFile   = Join-Path $ScriptDir ".env"

if (-not (Test-Path $EnvFile)) {
    Write-Error "Missing $EnvFile — copy alpha\.env.example (or the root .env.example) and fill in SUPABASE_URL and SUPABASE_KEY."
    exit 1
}

if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir | Out-Null }

$timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -Path $LogFile -Value ""
Add-Content -Path $LogFile -Value "=== $timestamp ==="

$env:INGEST_LIVE = "1"
Set-Location $ScriptDir
& uv run python app/main.py 2>&1 | Tee-Object -FilePath $LogFile -Append

if ($LASTEXITCODE -ne 0) {
    Add-Content -Path $LogFile -Value "FAILED with exit code $LASTEXITCODE"
    exit $LASTEXITCODE
}

Add-Content -Path $LogFile -Value "Done."

# Run the weekly picks job locally — equivalent to the Sunday GitHub Actions cron.
# Requires scheduler/.env with SUPABASE_URL and SUPABASE_KEY.
# Output is appended to logs/weekly_picks.log beside this script.
#
# Run manually:   .\run_local.ps1
# Schedule:       ..\scripts\setup_local_schedule.ps1   (registers Sunday 23:00)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$LogDir    = Join-Path $ScriptDir "logs"
$LogFile   = Join-Path $LogDir "weekly_picks.log"
$EnvFile   = Join-Path $ScriptDir ".env"

if (-not (Test-Path $EnvFile)) {
    Write-Error "Missing $EnvFile — copy scheduler\.env.example and fill in SUPABASE_URL and SUPABASE_KEY."
    exit 1
}

if (-not (Test-Path $LogDir)) { New-Item -ItemType Directory -Path $LogDir | Out-Null }

$timestamp = Get-Date -Format "yyyy-MM-dd HH:mm:ss"
Add-Content -Path $LogFile -Value ""
Add-Content -Path $LogFile -Value "=== $timestamp ==="

Set-Location $ScriptDir
& uv run python scripts/generate_picks.py 2>&1 | Tee-Object -FilePath $LogFile -Append

if ($LASTEXITCODE -ne 0) {
    Add-Content -Path $LogFile -Value "FAILED with exit code $LASTEXITCODE"
    exit $LASTEXITCODE
}

Add-Content -Path $LogFile -Value "Done."

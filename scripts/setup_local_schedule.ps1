# Register local scheduled tasks that mirror the production GitHub Actions jobs.
#
#   Alpha daily run  — Mon-Fri 15:30 (matches prod pg_cron trigger at 15:30 UTC)
#   Weekly picks     — Sunday  23:00 (matches prod cron "0 23 * * 0")
#
# Run once from the repo root:
#   .\scripts\setup_local_schedule.ps1
#
# To remove the tasks later:
#   Unregister-ScheduledTask -TaskName "StrideAlytics - Alpha Daily"  -Confirm:$false
#   Unregister-ScheduledTask -TaskName "StrideAlytics - Weekly Picks" -Confirm:$false
#
# Prerequisites:
#   1. alpha\.env     — must contain SUPABASE_URL and SUPABASE_KEY
#   2. scheduler\.env — must contain SUPABASE_URL and SUPABASE_KEY
#   Both files are gitignored. Copy the .env.example in each directory and fill in your values.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path | Split-Path -Parent
$Pwsh = (Get-Command powershell.exe).Source

function Register-StrideTask {
    param(
        [string]$Name,
        [string]$Script,
        [object]$Trigger,
        [string]$Description
    )

    $existing = Get-ScheduledTask -TaskName $Name -ErrorAction SilentlyContinue
    if ($existing) {
        Write-Host "  Updating existing task: $Name"
        Unregister-ScheduledTask -TaskName $Name -Confirm:$false
    } else {
        Write-Host "  Registering new task:   $Name"
    }

    $action = New-ScheduledTaskAction `
        -Execute $Pwsh `
        -Argument "-NonInteractive -ExecutionPolicy Bypass -File `"$Script`"" `
        -WorkingDirectory (Split-Path -Parent $Script)

    $settings = New-ScheduledTaskSettingsSet `
        -ExecutionTimeLimit (New-TimeSpan -Hours 1) `
        -StartWhenAvailable `
        -RunOnlyIfNetworkAvailable

    Register-ScheduledTask `
        -TaskName $Name `
        -Description $Description `
        -Action $action `
        -Trigger $Trigger `
        -Settings $settings `
        -RunLevel Highest `
        -Force | Out-Null

    Write-Host "  OK"
}

Write-Host "Setting up StrideAlytics local schedules..."
Write-Host ""

# --- Alpha daily: Mon-Fri at 15:30 ---
$alphaScript  = Join-Path $Root "alpha\run_local.ps1"
$alphaTrigger = New-ScheduledTaskTrigger -Weekly `
    -DaysOfWeek Monday,Tuesday,Wednesday,Thursday,Friday `
    -At "15:30"

Register-StrideTask `
    -Name        "StrideAlytics - Alpha Daily" `
    -Script      $alphaScript `
    -Trigger     $alphaTrigger `
    -Description "Runs alpha's options screener pipeline Mon-Fri at 15:30 (mirrors prod pg_cron trigger)."

# --- Weekly picks: Sunday at 23:00 ---
$picksScript  = Join-Path $Root "scheduler\run_local.ps1"
$picksTrigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Sunday -At "23:00"

Register-StrideTask `
    -Name        "StrideAlytics - Weekly Picks" `
    -Script      $picksScript `
    -Trigger     $picksTrigger `
    -Description "Publishes weekly option picks to Supabase on Sunday at 23:00 (mirrors prod cron)."

Write-Host ""
Write-Host "Done. Both tasks are registered in Task Scheduler."
Write-Host ""
Write-Host "Next steps if you haven't already:"
Write-Host "  1. Copy alpha\.env.example  -> alpha\.env  and fill in SUPABASE_URL + SUPABASE_KEY"
Write-Host "  2. Copy scheduler\.env.example -> scheduler\.env  and fill in the same values"
Write-Host ""
Write-Host "To run either task immediately:"
Write-Host "  Start-ScheduledTask -TaskName 'StrideAlytics - Alpha Daily'"
Write-Host "  Start-ScheduledTask -TaskName 'StrideAlytics - Weekly Picks'"
Write-Host ""
Write-Host "Logs land in:"
Write-Host "  alpha\logs\alpha_daily.log"
Write-Host "  scheduler\logs\weekly_picks.log"

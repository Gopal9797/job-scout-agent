param(
    [int]$PublicIntervalMinutes = 30,
    [string]$GoogleDailyTime = "09:00"
)

$ErrorActionPreference = "Stop"
$ProjectDir = Split-Path -Parent $PSScriptRoot
$VenvPython = Join-Path $ProjectDir ".venv\Scripts\python.exe"
$PythonExe = if (Test-Path $VenvPython) { $VenvPython } else { "python" }
$MainScript = Join-Path $ProjectDir "main.py"

$Settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries

# 1. Zero-key public remote feeds every 30 minutes (0 SerpAPI credits)
$PublicAction = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$MainScript`" --once --source public" -WorkingDirectory $ProjectDir
$PublicTrigger = New-ScheduledTaskTrigger -Once -At (Get-Date).AddMinutes(1) -RepetitionInterval (New-TimeSpan -Minutes $PublicIntervalMinutes) -RepetitionDuration (New-TimeSpan -Days 3650)
Register-ScheduledTask -TaskName "JobScoutAgent-PublicFeeds" -Action $PublicAction -Trigger $PublicTrigger -Settings $Settings -Description "Scans free public remote job feeds every $PublicIntervalMinutes minutes (0 SerpAPI credits)." -Force | Out-Null

# 2. SerpAPI Google Boolean ATS search once daily (4 SerpAPI credits/day, ~120/month)
$GoogleAction = New-ScheduledTaskAction -Execute $PythonExe -Argument "`"$MainScript`" --once --source google" -WorkingDirectory $ProjectDir
$GoogleTrigger = New-ScheduledTaskTrigger -Daily -At $GoogleDailyTime
Register-ScheduledTask -TaskName "JobScoutAgent-GoogleATS" -Action $GoogleAction -Trigger $GoogleTrigger -Settings $Settings -Description "Scans 15 ATS sites via SerpAPI Google Boolean queries once daily at $GoogleDailyTime." -Force | Out-Null

Write-Host "Registered scheduled tasks:"
Write-Host "  1) JobScoutAgent-PublicFeeds -> every $PublicIntervalMinutes min (--source public, 0 SerpAPI credits)"
Write-Host "  2) JobScoutAgent-GoogleATS   -> daily at $GoogleDailyTime (--source google, ~4 SerpAPI credits/day)"
Write-Host "Executable: $PythonExe"
Write-Host "Script:     $MainScript"

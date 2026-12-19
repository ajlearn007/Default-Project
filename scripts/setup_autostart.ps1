<#
.SYNOPSIS
Installs a Windows Scheduled Task that launches JARVIS Local at user login.
#>
param(
  [string]$ProjectDir = (Get-Location).Path,
  [switch]$Uninstall
)

$TaskName = "JARVISLocal"
$Python = (Get-Command python).Source
$Script = Join-Path $ProjectDir "jarvis_local\main.py"
$WorkDir = $ProjectDir

if ($Uninstall) {
  Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false -ErrorAction SilentlyContinue
  Write-Host "JARVIS autostart removed."
  exit
}

$Action = New-ScheduledTaskAction -Execute $Python -Argument "`"$Script`"" -WorkingDirectory $WorkDir
$Trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$Settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable
Register-ScheduledTask -TaskName $TaskName -Action $Action -Trigger $Trigger -Settings $Settings -Description "JARVIS Local AI Assistant" -Force | Out-Null
Write-Host "JARVIS autostart installed. Run 'Get-ScheduledTask -TaskName JARVISLocal' to verify."

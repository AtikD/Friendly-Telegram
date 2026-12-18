# Starts the userbot on Windows and keeps it running.
#
#   powershell -ExecutionPolicy Bypass -File run.ps1              # in this console
#   powershell -ExecutionPolicy Bypass -File run.ps1 -Background  # output to userbot.log
#
# The scheduled task made by install.ps1 runs it with -Background. Before each
# start it installs the dependencies from uv.lock: the running userbot can't
# replace the files of loaded extensions on Windows. Exit codes of the userbot:
#   75 - restart (.restart, .update), started again at once
#   78 - a login is needed, it can't happen without a console: stop
#    0 - stopped (Ctrl+C), stop too
#   other - crash, started again in 10 seconds
# Other arguments go to the userbot.

param(
	[switch]$Background,
	[Parameter(ValueFromRemainingArguments = $true)]
	[string[]]$UserbotArgs = @()
)

# Not "Stop": Windows PowerShell 5.1 turns stderr lines of native commands
# (uv's progress) into errors, and the launcher must keep running anyway
$ErrorActionPreference = "Continue"
Set-Location $PSScriptRoot

$LocalBin = Join-Path (Join-Path $HOME ".local") "bin"
$env:PATH = $LocalBin + [IO.Path]::PathSeparator + $env:PATH
# The userbot stops when this process is gone (Task Scheduler kills it when
# the task is stopped): Windows has no SIGTERM
$env:FTG_LAUNCHER_PID = "$PID"
$env:PYTHONUTF8 = "1"
$env:PYTHONUNBUFFERED = "1"

$Python = Join-Path $PSScriptRoot ".venv\Scripts\python.exe"
$Log = Join-Path $PSScriptRoot "userbot.log"
$MaxLog = 10MB

function Write-Status($text) {
	$line = "[run.ps1 $(Get-Date -Format s)] $text"
	if ($Background) {
		Add-Content -Path $Log -Value $line -Encoding UTF8
	} else {
		Write-Host $line
	}
}

function Sync-Dependencies {
	$uv = Get-Command uv -ErrorAction SilentlyContinue
	if (-not $uv) {
		Write-Status "uv not found, dependencies are not updated"
		return
	}

	# cryptg (speedups) may have no wheel for the platform
	foreach ($extra in @(@("--extra", "speedups"), @())) {
		$output = & $uv.Source sync --frozen --inexact --no-dev @extra 2>&1
		if ($LASTEXITCODE -eq 0) {
			return
		}
	}
	Write-Status "uv sync failed, starting with the installed dependencies: $($output | Out-String)"
}

while ($true) {
	if ($Background -and (Test-Path $Log) -and (Get-Item $Log).Length -gt $MaxLog) {
		Move-Item -Force $Log "$Log.1"
	}

	Sync-Dependencies

	if (-not (Test-Path $Python)) {
		Write-Status "$Python not found: run install.ps1"
		exit 1
	}

	if ($Background) {
		# cmd appends the output as is (UTF-8), PowerShell 5.1 redirection
		# would re-encode it and wrap every stderr line in an error record
		# No input (< NUL): the hidden window of the task is still a console,
		# and the userbot would wait there for a phone number forever
		# instead of exiting with 78
		$quoted = ($UserbotArgs | ForEach-Object { '"' + $_ + '"' }) -join " "
		cmd /c "`"$Python`" -m friendly-telegram $quoted >> `"$Log`" 2>&1 < NUL"
	} else {
		& $Python -m friendly-telegram @UserbotArgs
	}
	$code = $LASTEXITCODE

	if ($code -eq 75) {
		Write-Status "Restarting"
		continue
	}
	if ($code -eq 78) {
		Write-Status "Telegram login is needed: stop the task, log in with run.ps1 in a console, then start the task again"
		exit 78
	}
	if ($code -eq 0) {
		exit 0
	}

	Write-Status "The userbot exited with code $code, starting again in 10 seconds"
	Start-Sleep -Seconds 10
}

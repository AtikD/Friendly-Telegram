#    Friendly Telegram (telegram userbot)
#    Copyright (C) 2026 AtikD

#    This program is free software: you can redistribute it and/or modify
#    it under the terms of the GNU Affero General Public License as published by
#    the Free Software Foundation, either version 3 of the License, or
#    (at your option) any later version.

#    This program is distributed in the hope that it will be useful,
#    but WITHOUT ANY WARRANTY; without even the implied warranty of
#    MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
#    GNU Affero General Public License for more details.

#    You should have received a copy of the GNU Affero General Public License
#    along with this program.  If not, see <https://www.gnu.org/licenses/>.

# Installs the userbot on Windows:
#   Git -> uv + cloudflared -> clone -> uv sync -> first login (in a new
#   console window) -> scheduled task that starts it at logon
#
# Control panel is a Telegram Mini App in the userbot's inline bot. Its public
# HTTPS url is given by Cloudflare quick tunnel (cloudflared), no domain and
# no open ports are needed.
#
# Usage (PowerShell, as a regular user):
#   irm https://github.com/AtikD/Friendly-Telegram/raw/master/install.ps1 | iex
# With options:
#   & ([scriptblock]::Create((irm https://github.com/AtikD/Friendly-Telegram/raw/master/install.ps1))) -NoTask
#
# Options:
#   -Dir <path>   install directory (default: ~\Friendly-Telegram)
#   -NoTask       don't create the scheduled task
#   any other arguments are passed to the userbot on the first run (the login)
#   only: the task starts it without arguments. So --data-root is refused,
#   the task wouldn't find the session made there

param(
	[string]$Dir = (Join-Path $HOME "Friendly-Telegram"),
	[switch]$NoTask,
	[Parameter(ValueFromRemainingArguments = $true)]
	[string[]]$FirstRunArgs = @()
)

# Native commands write progress to stderr, which Windows PowerShell 5.1
# would turn into errors with "Stop": exit codes are checked instead
$ErrorActionPreference = "Continue"
$ProgressPreference = "SilentlyContinue"  # Invoke-WebRequest is slow with it

$RepoUrl = "https://github.com/AtikD/Friendly-Telegram"
$TaskName = "Friendly-Telegram"
$LocalBin = Join-Path $HOME ".local\bin"

function Info($text) { Write-Host "==> $text" -ForegroundColor Green }
function Warn($text) { Write-Host "==> $text" -ForegroundColor Yellow }
# `throw`, not `exit`: with `irm ... | iex` the script runs in the user's
# session, and `exit` would close their PowerShell window
function Die($text) {
	Write-Host "==> $text" -ForegroundColor Red
	throw $text
}

if ($FirstRunArgs | Where-Object { $_ -like "--data-root*" }) {
	Die "--data-root is not supported by the installer: the task starts the userbot without it"
}

# Installers add their folders to the user's PATH in the registry: read it
# again, so this session sees the new programs
function Update-Path {
	$machine = [Environment]::GetEnvironmentVariable("Path", "Machine")
	$user = [Environment]::GetEnvironmentVariable("Path", "User")
	$env:Path = "$LocalBin;$user;$machine"
}

function Has($command) {
	return [bool](Get-Command $command -ErrorAction SilentlyContinue)
}

if ($env:OS -ne "Windows_NT") {
	Die "This installer is for Windows. On Linux use install.sh."
}

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Update-Path

##############################################################################

if (-not (Has git)) {
	if (-not (Has winget)) {
		Die "Git is not installed and there is no winget to install it. Install Git from https://git-scm.com and re-run the installer."
	}
	Info "Installing Git..."
	winget install --id Git.Git --exact --silent --source winget --accept-package-agreements --accept-source-agreements | Out-Null
	Update-Path
	if (-not (Has git)) {
		# winget puts Git here, but PATH may be updated only for new sessions
		$env:Path = "$env:ProgramFiles\Git\cmd;$env:LOCALAPPDATA\Programs\Git\cmd;$env:Path"
	}
	if (-not (Has git)) {
		Die "Git installation failed. Install Git from https://git-scm.com and re-run the installer."
	}
}

if (-not (Has ffmpeg) -and (Has winget)) {
	Info "Installing ffmpeg (optional)..."
	winget install --id Gyan.FFmpeg --exact --silent --source winget --accept-package-agreements --accept-source-agreements | Out-Null
	Update-Path
	if (-not (Has ffmpeg)) {
		Warn "ffmpeg not installed: modules with '# scope: ffmpeg' won't load."
	}
}

if (-not (Has uv)) {
	Info "Installing uv..."
	# In its own process: its `exit` must not end this script
	powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex" | Out-Null
	Update-Path
	if (-not (Has uv)) {
		Die "uv installation failed."
	}
}
$Uv = (Get-Command uv).Source

# cloudflared gives the mini app panel a public HTTPS url (quick tunnel)
$Cloudflared = Join-Path $LocalBin "cloudflared.exe"
if (-not (Has cloudflared) -and -not (Test-Path $Cloudflared)) {
	Info "Installing cloudflared..."
	# No arm64 build: x64 runs on Windows on ARM through emulation
	$arch = if ($env:PROCESSOR_ARCHITECTURE -eq "x86") { "386" } else { "amd64" }
	New-Item -ItemType Directory -Force -Path $LocalBin | Out-Null
	try {
		Invoke-WebRequest -UseBasicParsing -OutFile "$Cloudflared.tmp" `
			-Uri "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-$arch.exe"
		Move-Item -Force "$Cloudflared.tmp" $Cloudflared
	} catch {
		Remove-Item -Force -ErrorAction SilentlyContinue "$Cloudflared.tmp"
		Warn "cloudflared download failed: the panel won't have a public url."
	}
}

##############################################################################

# Later steps change the current directory: a relative -Dir must not move
$Dir = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Dir)
$Python = Join-Path $Dir ".venv\Scripts\python.exe"

# A running userbot keeps the old code and holds the files of its loaded
# extensions open, so `uv sync` can't replace them: stop it for the update.
# It is started again at the end
$HasTask = [bool](Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue)
$WasRunning = $HasTask -and (Get-ScheduledTask -TaskName $TaskName).State -eq "Running"
if ($HasTask) {
	Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
	# The userbot notices that its launcher is gone and saves its database
	foreach ($second in 1..30) {
		$alive = Get-Process -Name python -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $Python }
		if (-not $alive) { break }
		Start-Sleep -Seconds 1
	}
}

if (Test-Path (Join-Path $Dir ".git")) {
	Info "Updating existing installation in $Dir..."
	git -C $Dir pull --ff-only
	if ($LASTEXITCODE -ne 0) { Die "git pull failed." }
} else {
	if (Test-Path $Dir) { Die "$Dir exists and is not a git clone." }
	Info "Cloning $RepoUrl into $Dir..."
	git clone $RepoUrl $Dir
	if ($LASTEXITCODE -ne 0) { Die "Clone failed." }
}

Set-Location $Dir

Info "Installing dependencies (uv also installs suitable Python)..."
# cryptg speeds up Telethon a lot, but may have no wheel for the platform.
# --inexact keeps packages installed by modules (`# requires:`)
& $Uv sync --frozen --inexact --no-dev --extra speedups
if ($LASTEXITCODE -ne 0) {
	& $Uv sync --frozen --inexact --no-dev
	if ($LASTEXITCODE -ne 0) { Die "Dependencies installation failed." }
}

$RunScript = Join-Path $Dir "run.ps1"

##############################################################################

if (Get-ChildItem -Path $Dir -Filter "friendly-telegram*.session" -ErrorAction SilentlyContinue) {
	Info "Session already exists, skipping login."
} else {
	Info "First run: log in to Telegram in the new window."
	Info "When the userbot has started (you see its banner), close that window to continue."
	$env:PYTHONUTF8 = "1"
	$arguments = @("-m", "friendly-telegram", "--no-miniapp") + $FirstRunArgs
	Start-Process -FilePath $Python -ArgumentList $arguments -WorkingDirectory $Dir -Wait

	if (-not (Get-ChildItem -Path $Dir -Filter "friendly-telegram*.session" -ErrorAction SilentlyContinue)) {
		Die "Login was not completed. Re-run the installer to try again."
	}
}

##############################################################################

if (-not $NoTask) {
	Info "Creating scheduled task $TaskName (starts at logon)..."
	$action = New-ScheduledTaskAction -Execute "powershell.exe" -WorkingDirectory $Dir `
		-Argument "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$RunScript`" -Background"
	$trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
	# No time limit (the default stops a task after 3 days). run.ps1 restarts
	# the userbot itself, so the task isn't restarted: it ends on purpose
	# when a login is needed
	$settings = New-ScheduledTaskSettingsSet -ExecutionTimeLimit ([TimeSpan]::Zero) `
		-AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
	$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
	try {
		Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
			-Settings $settings -Principal $principal -Force -ErrorAction Stop | Out-Null
		Start-ScheduledTask -TaskName $TaskName
		$HasTask = $true
	} catch {
		Warn "Can't create the scheduled task: $($_.Exception.Message)"
		$HasTask = $false
	}
}

if ($HasTask -and -not $NoTask) {
	Info "Done! Userbot is running as scheduled task '$TaskName' and starts at logon."
	Write-Host "    panel:   open the chat with your inline bot and press the Panel button"
	Write-Host "    logs:    Get-Content -Wait $Dir\userbot.log"
	Write-Host "    stop:    Stop-ScheduledTask $TaskName"
	Write-Host "    start:   Start-ScheduledTask $TaskName"
} elseif ($NoTask -and $WasRunning) {
	# -NoTask leaves an existing task as it is: it was stopped for the update
	Start-ScheduledTask -TaskName $TaskName
	Info "Done! Scheduled task '$TaskName' is started again."
} else {
	Info "Done! Start the userbot with:"
	Write-Host "    powershell -ExecutionPolicy Bypass -File `"$RunScript`""
}

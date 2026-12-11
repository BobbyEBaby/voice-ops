# Starts Voice Ops and opens its window. Runs it with the Python that install-voiceops.bat put in runtime\, or else,
# on a PC that has Callers, with Callers' Python. Closing the window stops the game about 15 seconds later and frees
# the graphics card. What it did: logs\launch.log and logs\server.log.
#
# Each start gets the latest version from GitHub first, if there's a newer one (setup\update.ps1), and then starts
# again as that version.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File launch.ps1
#       -Join voiceops://join/KQFT   straight into that match (a click-to-join link runs this): a game already open
#                                    goes there, else it starts there
#       -Register                    only take the click-to-join link for this folder (the installer does this)
#       -Port N                      another port, to test beside a game (voicemaze.py --port N)
#       -NoUpdate                    starts the version that's here, without asking GitHub
#
# The click-to-join link: the match server's page https://<match server>/join/KQFT has a button that opens
# voiceops://join/KQFT, and Windows runs this for it. Each start points that link at this folder, for this Windows user
# only (HKCU\Software\Classes\voiceops; to take it away: Remove-Item -Recurse HKCU:\Software\Classes\voiceops).
param([string]$Join = "", [switch]$Register, [int]$Port = 8330, [switch]$NoUpdate)
$ErrorActionPreference = "Stop"
$Root = $PSScriptRoot
Set-Location $Root
New-Item -ItemType Directory -Force (Join-Path $Root "logs") | Out-Null
$Log = Join-Path $Root "logs\launch.log"
$Url = "http://127.0.0.1:$Port"
function Note($m) { Add-Content -Path $Log -Value ("{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m) }

# voiceops://join/KQFT runs this folder's launch.ps1 (written again only if it points elsewhere, say the folder moved)
function Register-Link {
    $key = "HKCU:\Software\Classes\voiceops"
    $portArg = if ($Port -ne 8330) { " -Port $Port" } else { "" }
    $cmd = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$Root\launch.ps1`"$portArg -Join `"%1`""
    $now = $null
    try { $now = (Get-ItemProperty -Path "$key\shell\open\command" -ErrorAction Stop).'(default)' } catch { }
    if ($now -eq $cmd) { return }
    New-Item -Path "$key\shell\open\command" -Force | Out-Null
    Set-ItemProperty -Path $key -Name "(default)" -Value "URL:Voice Ops join link"
    Set-ItemProperty -Path $key -Name "URL Protocol" -Value ""
    Set-ItemProperty -Path "$key\shell\open" -Name "FriendlyAppName" -Value "Voice Ops"
    Set-ItemProperty -Path "$key\shell\open\command" -Name "(default)" -Value $cmd
    Note "the click-to-join link (voiceops://) now opens this folder's Voice Ops"
}
try { Register-Link } catch { Note "couldn't set up the click-to-join link: $($_.Exception.Message)" }
if ($Register) { exit 0 }

# a join link: only its four-letter code is used, whatever else the link has in it
$Code = ""
if ($Join) {
    if ($Join -match '^(?i)(?:voiceops:(?://)?join/)?([a-z]{4})/?$') {
        $Code = $Matches[1].ToUpper()
    } else {
        $shown = if ($Join.Length -gt 60) { $Join.Substring(0, 60) + "..." } else { $Join }
        Note "not a join link: $shown"
    }
}
$Page = if ($Code) { "$Url/?join=$Code" } else { $Url }
function Tell($m) {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($m, "Voice Ops") | Out-Null
}
function Up {
    try {
        $r = Invoke-WebRequest -UseBasicParsing "$Url/status" -TimeoutSec 2
        return ($r.Content -match "voicemaze")
    } catch { return $false }
}

# where Callers is: local.json's "callers", else VOICEMAZE_CALLERS, else the Callers folder in your user folder
$local = $null
if (Test-Path "local.json") { $local = Get-Content "local.json" -Raw | ConvertFrom-Json }
$callers = Join-Path $HOME "Callers"
if ($env:VOICEMAZE_CALLERS) { $callers = $env:VOICEMAZE_CALLERS }
if ($local -and $local.callers) { $callers = $local.callers }

# a newer version on GitHub goes in place first (setup\update.ps1); then this starts again, as that version
$running = Up
if (-not $running -and -not $NoUpdate) {
    $updated = 0
    try { & (Join-Path $Root "setup\update.ps1"); $updated = $LASTEXITCODE } catch { Note "update: $($_.Exception.Message)" }
    if ($updated -eq 4 -and (Test-Path (Join-Path $Root "runtime\installed.txt"))) {
        Note "the new version needs more installed: running the installer"
        $inst = Start-Process -FilePath "powershell.exe" -Wait -PassThru -ArgumentList @("-NoProfile", "-ExecutionPolicy",
            "Bypass", "-File", "`"$(Join-Path $Root 'setup\install.ps1')`"")
        if ($inst.ExitCode -ne 0) { Note "the installer stopped (exit $($inst.ExitCode))"; exit 1 }
    }
    if ($updated -eq 3 -or $updated -eq 4) {
        $again = @("-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", (Join-Path $Root "launch.ps1"),
            "-NoUpdate", "-Port", "$Port")
        if ($Code) { $again += @("-Join", $Code) }
        & powershell.exe @again
        exit $LASTEXITCODE
    }
}

if ($running) {
    if ($Code) {                                     # a join link: the game's open window goes to that match
        $sent = $false
        try {
            $r = Invoke-WebRequest -UseBasicParsing -Method Post "$Url/join?code=$Code" -TimeoutSec 5
            $sent = (($r.Content | ConvertFrom-Json).opened -eq $true)
        } catch { }
        if ($sent) {
            Note "join link: the open window went to match $Code"
            try { (New-Object -ComObject WScript.Shell).AppActivate("Voice Ops") | Out-Null } catch { }
            exit 0
        }
        Note "join link: no window open; opening one in match $Code"
    } else {
        Note "already running; opening a window"
    }
} else {
    $own = Join-Path $Root "runtime\python\python.exe"
    $py = Join-Path $callers "runtime\python\python.exe"
    $callersLocal = Join-Path $callers "local.json"
    if (Test-Path $callersLocal) {
        $cl = Get-Content $callersLocal -Raw | ConvertFrom-Json
        if ($cl.python) { $py = $cl.python }
    }
    if ((Test-Path $own) -and (Test-Path (Join-Path $Root "runtime\installed.txt"))) {
        $py = $own                                   # Voice Ops' own install
    } elseif (Test-Path $own) {
        Note "runtime\python is there but the install didn't finish"
        Tell "Voice Ops' install didn't finish. Double-click install-voiceops.bat in the Voice Ops folder again: it carries on where it stopped."
        exit 1
    } elseif (-not (Test-Path $py)) {
        Note "no Python: neither runtime\python nor Callers ($py)"
        Tell "Voice Ops isn't installed yet. Double-click install-voiceops.bat in the Voice Ops folder: it downloads what the game needs (about 5 GB) into that folder. Then start the game again."
        exit 1
    }
    Note "starting the game with $py$(if ($Code) { " (a join link: match $Code)" })"
    $gameArgs = @("-s", "`"$(Join-Path $Root 'voicemaze.py')`"", "--log", "--exit-when-closed")
    if ($Port -ne 8330) { $gameArgs += @("--port", "$Port") }
    Start-Process -FilePath $py -ArgumentList $gameArgs -WorkingDirectory $Root -WindowStyle Hidden
    $t0 = Get-Date
    while (-not (Up)) {
        if (((Get-Date) - $t0).TotalSeconds -gt 120) { Tell "Voice Ops did not start. See logs\server.log."; exit 1 }
        Start-Sleep -Milliseconds 400
    }
}

# its window: Edge (or Chrome) as an app window with its own profile, so the microphone permission is remembered
$browser = $null
foreach ($exe in "msedge.exe", "chrome.exe") {
    $key = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\$exe"
    if (Test-Path $key) { $browser = (Get-ItemProperty $key).'(default)'; break }
}
if ($browser) {
    $profileDir = Join-Path $Root "runtime\window"
    Start-Process -FilePath $browser -ArgumentList @("--app=$Page", "--user-data-dir=`"$profileDir`"", "--window-size=1400,900",
        "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--autoplay-policy=no-user-gesture-required")
} else {
    Start-Process $Page
}
Note "window opened"

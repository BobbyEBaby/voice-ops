<#
Puts VoiceOpsSetup.exe (built by tools\make_setup.ps1, next to this folder) on the public repository's Releases page,
where this link always gives the newest one:

    https://github.com/BobbyEBaby/voice-ops/releases/latest/download/VoiceOpsSetup.exe

    powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish_setup.ps1

The file fetches the newest game each time it runs, so this is needed only when the setup program itself changes.
It signs in to GitHub the way git does on this PC (Git Credential Manager); the token is never shown or stored.
#>
$ErrorActionPreference = "Stop"
$Repo = "BobbyEBaby/voice-ops"
$Tag = "setup"
$Root = Split-Path -Parent $PSScriptRoot
$Exe = Join-Path (Split-Path -Parent $Root) "VoiceOpsSetup.exe"
if (-not (Test-Path $Exe)) { throw "No $Exe yet: run tools\make_setup.ps1 first." }
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12

$env:GIT_TERMINAL_PROMPT = "0"; $env:GCM_INTERACTIVE = "never"
$psi = New-Object Diagnostics.ProcessStartInfo "git.exe", "credential fill"      # (asked by hand: PowerShell's pipe alters the lines)
$psi.UseShellExecute = $false; $psi.RedirectStandardInput = $true; $psi.RedirectStandardOutput = $true; $psi.CreateNoWindow = $true
$git = [Diagnostics.Process]::Start($psi)
$git.StandardInput.Write("protocol=https`nhost=github.com`n`n"); $git.StandardInput.Close()
$cred = $git.StandardOutput.ReadToEnd() -split "`r?`n"; $git.WaitForExit()
$token = ($cred | Where-Object { $_ -like "password=*" }) -replace "^password=", ""
if (-not $token) { throw "git has no GitHub sign-in on this PC." }
$H = @{ Authorization = "Bearer $token"; Accept = "application/vnd.github+json"; "User-Agent" = "voice-ops-publish" }
$Api = "https://api.github.com/repos/$Repo"

try { $rel = Invoke-RestMethod -Headers $H -Uri "$Api/releases/tags/$Tag" } catch { $rel = $null }
if (-not $rel) {
    $body = @{ tag_name = $Tag; target_commitish = "main"; name = "Voice Ops setup"; make_latest = "true"
               body = "Download **VoiceOpsSetup.exe** and run it: it puts the newest Voice Ops in a folder, an icon on your desktop, and starts the game's installer (about 5 GB; needs an NVIDIA graphics card, RTX 20 series or newer).`n`nThe file isn't signed, so Windows says it ""protected your PC"" the first time: choose **More info**, then **Run anyway**. The game updates itself at every start after that." } | ConvertTo-Json
    $rel = Invoke-RestMethod -Method Post -Headers $H -Uri "$Api/releases" -Body $body -ContentType "application/json"
    "Release made: $($rel.html_url)"
}
foreach ($a in $rel.assets) { if ($a.name -eq "VoiceOpsSetup.exe") { Invoke-RestMethod -Method Delete -Headers $H -Uri "$Api/releases/assets/$($a.id)" | Out-Null } }
$up = "https://uploads.github.com/repos/$Repo/releases/$($rel.id)/assets?name=VoiceOpsSetup.exe"
$asset = Invoke-RestMethod -Method Post -Headers $H -Uri $up -InFile $Exe -ContentType "application/octet-stream"
"Uploaded: {0} ({1:N0} KB)" -f $asset.browser_download_url, ($asset.size / 1KB)
"Link for players: https://github.com/$Repo/releases/latest/download/VoiceOpsSetup.exe"

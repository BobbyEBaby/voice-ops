<#
Brings this Voice Ops folder up to the latest version on GitHub. launch.ps1 runs it at each start, before the game
starts: it asks GitHub which version is the latest (a few bytes), and if that isn't the one here, downloads it (about
9 MB) and puts its files in place. It never touches runtime\, logs\, cert\ or local.json, and it leaves a folder that
is a git clone alone. version.txt says which version this folder has. What it did: logs\launch.log.

    powershell -NoProfile -ExecutionPolicy Bypass -File setup\update.ps1

Exit code: 3 if it changed files (the launcher then starts again, as the new version), 4 if the new version also needs
the installer (new Python packages or models), else 0, also when it can't check (no internet): the game then starts as
it is. To turn updates off, put "autoUpdate": false in local.json.

    -TestServer http://127.0.0.1:N   asks a test server instead of GitHub (/commits/main, /zip/<version>)
#>
param([string]$TestServer = "")
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$Root = Split-Path -Parent $PSScriptRoot
$Repo = "BobbyEBaby/voice-ops"                                       # this version of the game: its own repository
$LatestUrl = "https://api.github.com/repos/$Repo/commits/main"
$ZipUrl = "https://codeload.github.com/$Repo/zip/{0}"
if ($TestServer) { $LatestUrl = "$TestServer/commits/main"; $ZipUrl = "$TestServer/zip/{0}" }
$VersionFile = Join-Path $Root "version.txt"
$Work = Join-Path $Root "runtime\update"
$KEEP = @("runtime", "logs", "cert", ".git", "local.json", "version.txt")      # never written by an update
$NEEDS_INSTALLER = '^setup[\\/](requirements[^\\/]*\.txt|fetch_models\.py)$'  # a change here: run the installer

New-Item -ItemType Directory -Force (Join-Path $Root "logs") | Out-Null
$Log = Join-Path $Root "logs\launch.log"
function Note($m) { Add-Content -Path $Log -Value ("{0}  update: {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $m) }
function Short($v) { if ($v) { $v.Substring(0, 7) } else { "unknown" } }
function Test-Same($a, $b) {
    if ((Get-Item -LiteralPath $a).Length -ne (Get-Item -LiteralPath $b).Length) { return $false }
    (Get-FileHash -LiteralPath $a -Algorithm SHA256).Hash -eq (Get-FileHash -LiteralPath $b -Algorithm SHA256).Hash
}
function Get-Text($p) {                              # a file's text, whatever its line endings
    if (Test-Path -LiteralPath $p) { [IO.File]::ReadAllText($p) -replace "`r`n", "`n" } else { $null }
}

function Update-Folder {
    $have = ""
    if (Test-Path $VersionFile) { $have = [IO.File]::ReadAllText($VersionFile).Trim() }
    if ($have -notmatch '^[0-9a-f]{40}$') { $have = "" }                       # not known: whatever is the latest

    $latest = "$(& curl.exe -fsL --max-time 8 -H "Accept: application/vnd.github.sha" $LatestUrl)".Trim()
    if ($LASTEXITCODE -ne 0 -or $latest -notmatch '^[0-9a-f]{40}$') {
        Note "couldn't ask GitHub for the latest version (curl $LASTEXITCODE): starting this one ($(Short $have))"
        return 0
    }
    if ($latest -eq $have) { Note "up to date ($(Short $have))"; return 0 }

    if (Test-Path $Work) { Remove-Item -Recurse -Force $Work }
    New-Item -ItemType Directory -Force $Work | Out-Null
    $zip = Join-Path $Work "voice-ops.zip"
    & curl.exe -fsL --max-time 300 -o $zip ($ZipUrl -f $latest)
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $zip)) {
        Note "couldn't download version $(Short $latest) (curl $LASTEXITCODE): starting this one ($(Short $have))"
        return 0
    }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $unzipped = Join-Path $Work "new"
    [IO.Compression.ZipFile]::ExtractToDirectory($zip, $unzipped)
    $tops = @(Get-ChildItem -LiteralPath $unzipped -Force)
    if ($tops.Count -ne 1 -or -not $tops[0].PSIsContainer) { throw "the download isn't a Voice Ops folder" }
    $top = $tops[0].FullName
    foreach ($must in "launch.ps1", "voicemaze.py", "setup\update.ps1") {
        if (-not (Test-Path (Join-Path $top $must))) { throw "the download has no $must" }
    }
    $theirs = Join-Path $top "version.txt"
    if (Test-Path $theirs) {
        $v = [IO.File]::ReadAllText($theirs).Trim()
        if ($v -match '^[0-9a-f]{40}$' -and $v -ne $latest) { throw "the download is version $(Short $v), not $(Short $latest)" }
    }

    # its files over this folder's, the ones that differ
    $changed = New-Object System.Collections.Generic.List[string]
    $install = $false
    foreach ($f in (Get-ChildItem -LiteralPath $top -Recurse -File -Force)) {
        $rel = $f.FullName.Substring($top.Length + 1)
        if ($KEEP -contains ($rel -split '[\\/]')[0]) { continue }
        $dest = Join-Path $Root $rel
        if ((Test-Path -LiteralPath $dest) -and (Test-Same $f.FullName $dest)) { continue }
        if ($rel -match $NEEDS_INSTALLER -and (Get-Text $f.FullName) -ne (Get-Text $dest)) { $install = $true }
        New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
        Copy-Item -LiteralPath $f.FullName -Destination $dest -Force
        $changed.Add($rel)
    }
    [IO.File]::WriteAllText($VersionFile, "$latest`r`n")     # last: an update cut off part-way is done again next time
    if ($changed.Count -eq 0) { Note "now version $(Short $latest) (its files were all here already)"; return 0 }
    $list = ($changed | Select-Object -First 8) -join ", "
    if ($changed.Count -gt 8) { $list += ", ..." }
    Note "version $(Short $have) -> $(Short $latest): $($changed.Count) files ($list)$(if ($install) { '; it needs the installer' })"
    if ($install) { return 4 }
    return 3
}

if (Test-Path (Join-Path $Root ".git")) { Note "skipped: this folder is a git clone"; exit 0 }
$local = Join-Path $Root "local.json"
if (Test-Path $local) {
    $off = $false
    try { $off = ((Get-Content $local -Raw | ConvertFrom-Json).autoUpdate -eq $false) } catch { }
    if ($off) { Note "off (local.json)"; exit 0 }
}
$mutex = New-Object System.Threading.Mutex($false, "Local\VoiceOpsUpdate")    # two starts at once: one updates
$mine = $false
try { $mine = $mutex.WaitOne(0) } catch [System.Threading.AbandonedMutexException] { $mine = $true }
if (-not $mine) { Note "another start is updating this folder"; exit 0 }

$code = 0
try {
    $code = Update-Folder | Select-Object -Last 1
} catch {
    Note "stopped: $($_.Exception.Message) (starting the version that's here)"
    $code = 0
} finally {
    try { if (Test-Path $Work) { Remove-Item -Recurse -Force $Work } } catch { }
    $mutex.ReleaseMutex()
}
exit $code

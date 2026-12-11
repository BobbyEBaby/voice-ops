<#
Installs what Voice Ops needs to run on this PC, all of it in runtime\ inside the Voice Ops folder: nothing is put
anywhere else, and deleting the folder removes it all. Double-click install-voiceops.bat, or run:

    powershell -NoProfile -ExecutionPolicy Bypass -File setup\install.ps1

Needs Windows 10 or 11 (64-bit), an NVIDIA graphics card (RTX 20 series or newer) with driver 580 or newer, and about
9 GB of free disk. It downloads about 5 GB, each piece from its maker's own site:
    Python 3.12.10 (python.org, 11 MB) and pip (bootstrap.pypa.io)
    the Python packages, about 3 GB, most of it PyTorch (download.pytorch.org, pypi.org)
    the squad's ears, Whisper large-v3-turbo (huggingface.co/openai, 1.6 GB)
    the squad's stand-in voice, Kokoro v1.0 (github.com/thewh1teagle/kokoro-onnx, 0.35 GB)
Run it again any time: it skips whatever is already in place and carries on with a download that was cut off.

    -Check                      only checks; exit code 0 if everything is in place
    -NoPause                    never waits for Enter (for running it from another program)
    -SeedFrom <Callers folder>  takes Python, the packages and the models from a Callers install on this PC instead of
                                downloading them (hard links: no extra disk space on the same drive)
#>
param([switch]$Check, [switch]$NoPause, [string]$SeedFrom = "")
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"     # PowerShell 5's progress bar makes Expand-Archive crawl
$Root = Split-Path -Parent $PSScriptRoot
$RT = Join-Path $Root "runtime"
$PyDir = Join-Path $RT "python"
$Py = Join-Path $PyDir "python.exe"
$Dl = Join-Path $RT "downloads"
$KokoroDir = Join-Path $RT "models\kokoro"
$Done = Join-Path $RT "installed.txt"        # written last: the launcher starts the game only once this is here

$PYTHON_ZIP = @{ url = "https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip"; size = 11133606
                 sha256 = "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3" }
$GET_PIP = "https://bootstrap.pypa.io/get-pip.py"
$KOKORO_FILES = @(
    @{ url = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/kokoro-v1.0.onnx"
       size = 325532387; sha256 = "7d5df8ecf7d4b1878015a32686053fd0eebe2bc377234608764cc0ef3636a6c5" },
    @{ url = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/voices-v1.0.bin"
       size = 28214398; sha256 = "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d" })
$REQS = @((Join-Path $PSScriptRoot "requirements-torch.txt"), (Join-Path $PSScriptRoot "requirements.txt"))

function Write-Step($m) { Write-Host ""; Write-Host "== $m" -ForegroundColor Cyan }
function Write-Good($m) { Write-Host "   $m" -ForegroundColor Green }
function Write-Note($m) { Write-Host "   $m" -ForegroundColor Yellow }
function Stop-Install($m) {
    Write-Host ""; Write-Host "!! $m" -ForegroundColor Red
    Write-Host "   (What happened is in logs\install.log.)"
    try { Stop-Transcript | Out-Null } catch {}
    if (-not $NoPause) { Write-Host ""; Read-Host "Press Enter to close" | Out-Null }
    exit 1
}
function Test-Size($path, $size) { (Test-Path $path) -and ((Get-Item $path).Length -eq $size) }
function Get-ReqsHash {
    $text = ($REQS | ForEach-Object { Get-Content $_ -Raw }) -join "`n"
    $sha = [System.Security.Cryptography.SHA256]::Create()
    ([BitConverter]::ToString($sha.ComputeHash([Text.Encoding]::UTF8.GetBytes($text)))).Replace("-", "")
}
function Test-Hash($path, $sha256) { (Get-FileHash $path -Algorithm SHA256).Hash -eq $sha256.ToUpper() }
function Save-Download($url, $dest, $size, $sha256) {
    # curl.exe comes with Windows; -C - carries on with a file that was cut off
    if ((Test-Size $dest $size) -and (-not $sha256 -or (Test-Hash $dest $sha256))) { return }
    New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
    Write-Host "   downloading $(Split-Path $url -Leaf) ($([math]::Round($size / 1MB)) MB)"
    & curl.exe -L --fail --retry 5 --retry-delay 3 -C - -o "$dest.part" $url
    if ($LASTEXITCODE -ne 0) { Stop-Install "Could not download $url (curl exit $LASTEXITCODE). Check the internet connection and run this again." }
    if ((Get-Item "$dest.part").Length -ne $size) { Stop-Install "$(Split-Path $url -Leaf) did not download completely; run this again." }
    if ($sha256 -and -not (Test-Hash "$dest.part" $sha256)) {
        Move-Item -Force "$dest.part" "$dest.bad"
        Stop-Install "$(Split-Path $url -Leaf) arrived damaged (kept as $(Split-Path "$dest.bad" -Leaf)); run this again."
    }
    Move-Item -Force "$dest.part" $dest
}
function Copy-Seed($src, $dest) {
    # a file from the Callers install named by -SeedFrom: a hard link if it can be, else a copy
    if (-not (Test-Path $src) -or (Test-Path $dest)) { return }
    New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
    try { New-Item -ItemType HardLink -Path $dest -Target $src | Out-Null } catch { Copy-Item $src $dest }
}

# ---- what is in place (also all that -Check does) ---------------------------------------------------------------------
function Test-Python { (Test-Path $Py) -and (Test-Path (Join-Path $PyDir "Lib\site-packages\pip\__init__.py")) }
function Test-Packages { (Test-Python) -and (Test-Path (Join-Path $PyDir "requirements.sha256")) -and
    ((Get-Content (Join-Path $PyDir "requirements.sha256") -Raw).Trim() -eq (Get-ReqsHash)) }
function Test-Kokoro { @($KOKORO_FILES | Where-Object { -not (Test-Size (Join-Path $KokoroDir (Split-Path $_.url -Leaf)) $_.size) }).Count -eq 0 }
function Test-Whisper { if (-not (Test-Packages)) { return $false }
    & $Py -s (Join-Path $PSScriptRoot "fetch_models.py") --check; $LASTEXITCODE -eq 0 }

if ($Check) {
    if ((Test-Path $Done) -and (Test-Packages) -and (Test-Kokoro) -and (Test-Whisper)) { exit 0 }
    exit 1
}

New-Item -ItemType Directory -Force (Join-Path $Root "logs") | Out-Null
Start-Transcript -Path (Join-Path $Root "logs\install.log") -Append | Out-Null
Write-Host "Installing what Voice Ops needs, in $RT" -ForegroundColor Yellow
if ($SeedFrom) {
    $SeedFrom = (Resolve-Path $SeedFrom).Path
    if (-not (Test-Path (Join-Path $SeedFrom "runtime\python\python.exe"))) { Stop-Install "No Callers install at $SeedFrom (-SeedFrom)." }
    Write-Host "Taking what it can from the Callers install at $SeedFrom instead of downloading it."
}
if (Test-Path $Done) { Remove-Item $Done }      # back only once this run has checked everything

# ---- 1. the graphics card, Smart App Control and the disk -------------------------------------------------------------
Write-Step "The graphics card"
$smi = Get-Command nvidia-smi -ErrorAction SilentlyContinue
if (-not $smi) { Stop-Install "No NVIDIA driver found (nvidia-smi is missing). Voice Ops needs an NVIDIA graphics card: install its newest driver from nvidia.com, then run this again." }
$gpu = (& nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader,nounits | Select-Object -First 1).Split(",") | ForEach-Object { $_.Trim() }
$driver = [double]($gpu[1].Split(".")[0]); $vram = [int]$gpu[2]
Write-Good "$($gpu[0]), driver $($gpu[1]), $([math]::Round($vram / 1024)) GB"
if ($driver -lt 580) { Stop-Install "The NVIDIA driver is $($gpu[1]); Voice Ops needs 580 or newer. Update it from nvidia.com (or the NVIDIA App), then run this again." }
$cap = $null
try { $cap = [double]((& nvidia-smi --query-gpu=compute_cap --format=csv,noheader | Select-Object -First 1).Trim()) } catch {}
if ($cap -and $cap -lt 7.5) {
    Write-Note "This card is older than the RTX 20 series, and the PyTorch Voice Ops uses (built for CUDA 13) most likely"
    Write-Note "can't run on it. The self-test at the end will tell for sure, after about 5 GB of downloads."
    if (-not $NoPause) {
        $a = Read-Host "   Press Enter to try anyway, or type Q to stop here"
        if ($a -match "^[qQ]") { Stop-Install "Stopped: this graphics card is most likely too old for Voice Ops." }
    }
}
if ($vram -lt 4000) { Write-Note "This card has less than 4 GB; Voice Ops' ears use about 2 GB of it, and may not fit beside other programs." }

Write-Step "Smart App Control"
# 0 off, 1 on, 2 evaluation (watching, not blocking yet). Only read here: turning it off is the player's own choice.
function Get-SacState { try { (Get-ItemProperty "HKLM:\SYSTEM\CurrentControlSet\Control\CI\Policy" -ErrorAction Stop).VerifiedAndReputablePolicyState } catch { $null } }
$sac = Get-SacState
while ($sac -eq 1) {
    Write-Note "Smart App Control is ON. It blocks program parts that aren't signed by a publisher Windows knows, and"
    Write-Note "some of the Python parts Voice Ops uses aren't, so the game can't run while it is on."
    Write-Host "   Whether to turn it off is your decision: it lowers one of Windows' protections for every program, not"
    Write-Host "   only this game (Microsoft Defender antivirus stays on), and on many versions of Windows it can't be"
    Write-Host "   turned back on afterwards without reinstalling Windows. It is in Windows Security, under App & browser"
    Write-Host "   control, then Smart App Control settings."
    if ($NoPause) { Stop-Install "Smart App Control is on; Voice Ops can't run until it is turned off." }
    $a = Read-Host "   Type O to open Windows Security, Enter once you have chosen, or Q to stop here"
    if ($a -match "^[qQ]") { Stop-Install "Stopped. Run this again if you turn Smart App Control off." }
    if ($a -match "^[oO]") { Start-Process "windowsdefender://appbrowser"; Read-Host "   Press Enter once you have chosen" | Out-Null }
    $sac = Get-SacState
}
if ($sac -eq 2) {
    Write-Note "Smart App Control is in evaluation mode: it blocks nothing now, but Windows may switch it on by itself"
    Write-Note "later, and then Voice Ops would stop working (the launcher would say so)."
} else { Write-Good "off" }

$free = (Get-PSDrive ((Get-Item $Root).PSDrive.Name)).Free / 1GB
$need = 9
if (Test-Packages) { $need -= 6 }
if (Test-Kokoro) { $need -= 0.4 }
Write-Good ("{0:N0} GB free on this drive" -f $free)
if ($free -lt [math]::Max($need, 2.5)) { Stop-Install ("About {0:N0} GB of free disk is needed here; there is {1:N0} GB." -f $need, $free) }

# ---- 2. Python --------------------------------------------------------------------------------------------------------
Write-Step "Python 3.12"
if (-not (Test-Path $Py)) {
    $zip = Join-Path $Dl (Split-Path $PYTHON_ZIP.url -Leaf)
    if ($SeedFrom) { Copy-Seed (Join-Path $SeedFrom "runtime\downloads\$(Split-Path $zip -Leaf)") $zip }
    Save-Download $PYTHON_ZIP.url $zip $PYTHON_ZIP.size $PYTHON_ZIP.sha256
    Expand-Archive -Force $zip $PyDir
    # This small Python ignores installed packages until "import site" is switched on in its ._pth file; the Voice Ops
    # folder (..\..) is added there too, so its own modules are found from anywhere.
    $pth = Get-ChildItem $PyDir -Filter "python*._pth" | Select-Object -First 1
    $lines = @(Get-Content $pth.FullName | ForEach-Object { if ($_ -match "^#\s*import site") { "import site" } else { $_ } })
    $lines += "..\.."
    Set-Content -Path $pth.FullName -Value $lines -Encoding ascii
}
if ($SeedFrom -and -not (Test-Python)) {
    & (Join-Path $SeedFrom "runtime\python\python.exe") -s (Join-Path $PSScriptRoot "seed_packages.py") (Join-Path $PyDir "Lib\site-packages") --pip-only
    if ($LASTEXITCODE -ne 0) { Stop-Install "pip couldn't be taken from Callers (see above). Run this again without -SeedFrom." }
}
if (-not (Test-Python)) {
    $gp = Join-Path $Dl "get-pip.py"
    if (-not (Test-Path $gp)) {
        & curl.exe -L --fail --retry 5 -o $gp $GET_PIP
        if ($LASTEXITCODE -ne 0) { Stop-Install "Could not download get-pip.py. Check the internet connection and run this again." }
    }
    & $Py -s $gp --no-warn-script-location --disable-pip-version-check
    if ($LASTEXITCODE -ne 0) { Stop-Install "Could not set up pip (see above)." }
}
Write-Good (& $Py --version)

# ---- 3. packages ------------------------------------------------------------------------------------------------------
Write-Step "Python packages (about 3 GB to download, most of it PyTorch: several minutes)"
if (-not (Test-Packages)) {
    if ($SeedFrom) {
        & (Join-Path $SeedFrom "runtime\python\python.exe") -s (Join-Path $PSScriptRoot "seed_packages.py") (Join-Path $PyDir "Lib\site-packages")
        if ($LASTEXITCODE -ne 0) { Stop-Install "The packages couldn't be taken from Callers (see above). Run this again without -SeedFrom to download them." }
    } else {
        & $Py -s -m pip install --no-cache-dir --no-warn-script-location --disable-pip-version-check -r $REQS[0]
        if ($LASTEXITCODE -ne 0) { Stop-Install "PyTorch did not install (see above). Run this again to carry on." }
        & $Py -s -m pip install --no-cache-dir --no-warn-script-location --disable-pip-version-check -r $REQS[1]
        if ($LASTEXITCODE -ne 0) { Stop-Install "The packages did not install (see above). Run this again to carry on." }
    }
    & $Py -s -m pip check --disable-pip-version-check
    if ($LASTEXITCODE -ne 0) { Stop-Install "The packages don't fit together (see above)." }
    Set-Content -Path (Join-Path $PyDir "requirements.sha256") -Value (Get-ReqsHash) -Encoding ascii
}
$cuda = & $Py -s -c "import torch; print('yes' if torch.cuda.is_available() else 'no', torch.__version__)"
if (-not ($cuda -like "yes*")) { Stop-Install "PyTorch can't see the graphics card ($cuda). Update the NVIDIA driver (580 or newer) and run this again." }
Write-Good "in place; PyTorch $($cuda.Split(' ')[1]) sees the graphics card"

# ---- 4. the models ----------------------------------------------------------------------------------------------------
Write-Step "Kokoro, the squad's stand-in voice (0.35 GB)"
foreach ($k in $KOKORO_FILES) {
    $dest = Join-Path $KokoroDir (Split-Path $k.url -Leaf)
    if ($SeedFrom) { Copy-Seed (Join-Path $SeedFrom "runtime\models\kokoro\$(Split-Path $k.url -Leaf)") $dest }
    Save-Download $k.url $dest $k.size $k.sha256
}
Write-Good "in place"

Write-Step "Whisper, the squad's ears (1.6 GB)"
$fm = @("-s", (Join-Path $PSScriptRoot "fetch_models.py"))
if ($SeedFrom) { $fm += @("--seed", $SeedFrom) }
& $Py @fm
if ($LASTEXITCODE -ne 0) { Stop-Install "Whisper did not all download (see above). Run this again to carry on where it stopped." }

# ---- 5. a self-test -----------------------------------------------------------------------------------------------------
Write-Step "Self-test: the squad hears a command"
& $Py -s (Join-Path $PSScriptRoot "selftest.py")
if ($LASTEXITCODE -ne 0) { Stop-Install "The self-test failed (see above)." }

Set-Content -Path $Done -Encoding ascii -Value @("Voice Ops' own install, made $(Get-Date -Format 'yyyy-MM-dd HH:mm') by setup\install.ps1",
    "python $((& $Py --version) -replace 'Python ', ''); torch $($cuda.Split(' ')[1]); graphics card $($gpu[0]), driver $($gpu[1])")
if (Test-Path $Dl) { Get-ChildItem $Dl -Filter "*.zip" | Remove-Item -Force }     # unpacked already
# the click-to-join link (voiceops://join/KQFT, from the other player's match link) opens this folder's Voice Ops
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Root "launch.ps1") -Register
Stop-Transcript | Out-Null
Write-Host ""
Write-Host "Voice Ops is installed. Double-click start-voicemaze.bat to play." -ForegroundColor Green
if (-not $NoPause) { Read-Host "Press Enter to close" | Out-Null }
exit 0

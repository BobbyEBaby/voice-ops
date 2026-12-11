<#
Builds VoiceOpsSetup.exe, the one file to send a player (setup\VoiceOpsSetup.cs), next to this folder, with the C#
compiler that comes with Windows. Nothing to install.

    powershell -NoProfile -ExecutionPolicy Bypass -File tools\make_setup.ps1

The file fetches the newest game each time it is run, so it needs building again only when its own source changes.
It is not signed: Windows shows "Windows protected your PC" the first time (More info, then Run anyway).
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$Out = Join-Path (Split-Path -Parent $Root) "VoiceOpsSetup.exe"
$Csc = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if (-not (Test-Path $Csc)) { throw "The C# compiler isn't where Windows keeps it: $Csc" }
$Ico = Join-Path $Root "setup\voiceops.ico"
& $Csc /nologo /target:winexe /optimize+ /platform:anycpu "/out:$Out" "/win32icon:$Ico" "/resource:$Ico,voiceops.ico" `
    /r:System.dll /r:System.Core.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll /r:System.Net.dll `
    /r:System.IO.Compression.dll /r:System.IO.Compression.FileSystem.dll /r:Microsoft.CSharp.dll `
    (Join-Path $Root "setup\VoiceOpsSetup.cs")
if ($LASTEXITCODE) { throw "The build failed." }
"{0} ({1:N0} KB)" -f $Out, ((Get-Item $Out).Length / 1KB)

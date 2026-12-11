<#
Publishes this version of Voice Ops to its own repository, github.com/BobbyEBaby/voice-ops (the remote "mine", branch
main): the place copies on other PCs update from (setup\update.ps1) and the match server's join page links to.

    powershell -NoProfile -ExecutionPolicy Bypass -File tools\publish.ps1

It puts there the game's files as the branch robert has them, as one new commit on top of the last one published. None
of robert's own history goes: the local branch "public" is that line of commits. Nothing new since the last time:
nothing is made, and the push changes nothing.
#>
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
function Git { $out = & git.exe -C $Root @args; if ($LASTEXITCODE) { throw "git $($args -join ' ') failed" }; $out }

if (Git status --porcelain) { throw "There are changes here that aren't committed: commit them first." }
$tree = Git rev-parse "robert^{tree}"
$last = & git.exe -C $Root rev-parse -q --verify refs/heads/public
if ($last -and (Git rev-parse "$last^{tree}") -eq $tree) {
    "Nothing new since the last time."
} else {
    $name = Git describe --tags --always robert
    $a = @("commit-tree", $tree, "-m", "Voice Ops $name")
    if ($last) { $a += @("-p", $last) }
    $new = Git @a
    Git update-ref refs/heads/public $new | Out-Null
    "Version ${name}: commit $($new.Substring(0, 7))"
}
$env:GIT_TERMINAL_PROMPT = "0"; $env:GCM_INTERACTIVE = "never"
& git.exe -C $Root push --quiet mine public:main
if ($LASTEXITCODE) { throw "The push to the repository failed." }
"Published: https://github.com/BobbyEBaby/voice-ops"

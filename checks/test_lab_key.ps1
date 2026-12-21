# Offline only. No real profile path, credential, clipboard or network access.
$ErrorActionPreference = 'Stop'
$tool = Join-Path $PSScriptRoot 'lab_key.ps1'
$file = $null
$original = $env:LOCALAPPDATA
$root = Join-Path ([IO.Path]::GetTempPath()) ([guid]::NewGuid().ToString())
function Read-Host {
    param($Prompt, [switch]$AsSecureString)
    if (!$AsSecureString) { throw 'unmasked prompt' }
    ConvertTo-SecureString 'synthetic-only-123456789-test' -AsPlainText -Force
}
function Assert-Rejected($action) {
    try { & $tool $action | Out-Null } catch { return }
    throw "unexpected success for $action"
}
try {
    $env:LOCALAPPDATA = $root
    if (!(Test-Path -LiteralPath $tool)) { throw 'missing tool' }
    Assert-Rejected check
    if ((& $tool save) -ne 'KEY_STORED_OFFLINE') { throw 'unexpected output' }
    $file = Join-Path $root 'CallSecretaryLab\openai.dpapi'
    $saved = [IO.File]::ReadAllText($file)
    if ($saved.Contains('synthetic-only')) { throw 'plaintext' }
    Assert-Rejected save
    if ((& $tool check) -ne 'KEY_READABLE_OFFLINE') { throw 'unreadable' }
    [IO.File]::WriteAllText($file, 'invalid')
    Assert-Rejected check
    'PASS synthetic local key lifecycle'
} finally {
    $env:LOCALAPPDATA = $original
    if ($file -and [IO.File]::Exists($file)) { [IO.File]::Delete($file) }
    if ([IO.Directory]::Exists($root)) {
        [IO.Directory]::Delete((Join-Path $root 'CallSecretaryLab'))
        [IO.Directory]::Delete($root)
    }
}

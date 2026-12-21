# Windows-only. No API connection, credential export or overwrite.
param([Parameter(Mandatory)][ValidateSet('save','check')][string]$Action)
$ErrorActionPreference = 'Stop'
if ([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT -or
    !$env:LOCALAPPDATA -or ![IO.Path]::IsPathRooted($env:LOCALAPPDATA) -or
    $env:LOCALAPPDATA.StartsWith('\\')) { throw 'Local Windows profile required' }
$dir = Join-Path $env:LOCALAPPDATA 'CallSecretaryLab'
$path = Join-Path $dir 'openai.dpapi'
$secret = $null
try {
    if ($Action -eq 'save') {
        if ([IO.File]::Exists($path)) { throw 'Key already stored. Refusing overwrite.' }
        $secret = Read-Host -Prompt 'Paste the dedicated OpenAI lab key' -AsSecureString
        if (!$secret -or $secret.Length -lt 20) { throw 'Missing or too short' }
        $data = [Text.Encoding]::ASCII.GetBytes((ConvertFrom-SecureString -SecureString $secret))
        [IO.Directory]::CreateDirectory($dir) | Out-Null
        $stream = [IO.File]::Open($path, 'CreateNew', 'Write', 'None')
        try { $stream.Write($data, 0, $data.Length) } finally { $stream.Dispose() }
        'KEY_STORED_OFFLINE'
    } else {
        try {
            $secret = ConvertTo-SecureString -String ([IO.File]::ReadAllText($path))
            if ($secret.Length -lt 20) { throw 'Invalid key length' }
        } catch { throw 'Missing or unreadable local lab key' }
        'KEY_READABLE_OFFLINE'
    }
} finally {
    if ($secret) { $secret.Dispose() }
}

param(
  [ValidateSet('grade-owner','start-unopened','grade-disconnect','check','rehearse','store-key','paid','inspect','replay','inspect-reports','replay-reports','inspect-matrix','report-matrix','inspect-audio','audio-reports','inspect-decision','decision-reports','inspect-short','short-reports','inspect-observers','observer-replay','inspect-evidence','evidence-reports')][string]$Mode='rehearse',
  [ValidateRange(0,11)][int]$First=0,
  [switch]$LiveAB,
  [switch]$GoalAB,
  [switch]$CheckAB,
  [switch]$NativeAB,
  [switch]$TurnsAB,
  [switch]$TimingAB,
  [ValidateSet('low','medium')][string]$ContextAB,
  [ValidateSet('blind1','blind2','observe1','observe2','prepare1','prepare2')][string]$Holdout,
  [switch]$UseUnopenedSlot,
  [switch]$UseUnusedGrades,
  [switch]$ObserverFiveDollarBudget,
  [switch]$EvidenceDollarBudget,
  [switch]$ShortDollarBudget,
  [switch]$DecisionDollarBudget,
  [switch]$AudioFiveDollarBudget,
  [switch]$MatrixSixDollarBudget,
  [switch]$ReportDollarBudget,
  [switch]$TextTwoDollarBudget,
  [switch]$NewThirtyDollarCampaign
)
$ErrorActionPreference='Stop'
$vault=Join-Path $env:LOCALAPPDATA 'CSFamilyLab'
$file=Join-Path $vault 'openai.dpapi'
if ($Mode -eq 'store-key') {
    [void][IO.Directory]::CreateDirectory($vault)
    $secret=Read-Host 'OpenAI lab project key' -AsSecureString
    if ($secret.Length -lt 19) { throw 'Empty or short key' }
    $cred=[pscredential]::new('lab',$secret)
    if ($cred.GetNetworkCredential().Password -cnotmatch '^sk-[A-Za-z0-9_-]{16,512}$') { throw 'Invalid key format' }
    [IO.File]::WriteAllText($file,(ConvertFrom-SecureString $secret))
    return
}
if ((($Mode -eq 'replay') -or ($Mode -eq 'paid' -and ($CheckAB -or $NativeAB -or $TurnsAB -or $TimingAB -or $ContextAB -or $Holdout))) -ne $TextTwoDollarBudget.IsPresent) { throw 'Replay requires the separate text budget' }
if (($Mode -eq 'start-unopened') -ne $UseUnopenedSlot.IsPresent) { throw 'Unopened slot authorization required' }
if (($Mode -in 'grade-owner','grade-disconnect') -ne $UseUnusedGrades.IsPresent) { throw 'Unused grade authorization required' }
if (($Mode -eq 'observer-replay') -ne $ObserverFiveDollarBudget.IsPresent) { throw 'Separate observer authorization required' }
if (($Mode -eq 'evidence-reports') -ne $EvidenceDollarBudget.IsPresent) { throw 'Separate evidence replay authorization required' }
if (($Mode -eq 'short-reports') -ne $ShortDollarBudget.IsPresent) { throw 'Separate short authorization required' }
if (($Mode -eq 'decision-reports') -ne $DecisionDollarBudget.IsPresent) { throw 'Separate decision authorization required' }
if (($Mode -eq 'audio-reports') -ne $AudioFiveDollarBudget.IsPresent) { throw 'Separate audio authorization required' }
if (($Mode -eq 'report-matrix') -ne $MatrixSixDollarBudget.IsPresent) { throw 'Separate matrix authorization required' }
if (($Mode -eq 'replay-reports') -ne $ReportDollarBudget.IsPresent) { throw 'Report replay requires separate authorization' }
if (($Mode -eq 'paid') -ne $NewThirtyDollarCampaign.IsPresent) { throw 'Paid mode requires explicit separate budget authorization' }
if ($Mode -notin 'paid','grade-owner','grade-disconnect','start-unopened' -and $First) { throw 'Unexpected cursor' }
$archive=$null
Push-Location (Join-Path $PSScriptRoot '..')
try {
    $sha=git rev-parse --verify HEAD
    if ($LASTEXITCODE -or $sha -notmatch '^[a-f0-9]{40}$') { throw 'Missing revision' }
    $archive='.run/wsl-'+[guid]::NewGuid().ToString('N')+'.tar'
    [void][IO.Directory]::CreateDirectory((Join-Path $PWD '.run'))
    git -c core.autocrlf=false archive -o $archive $sha .dockerignore Dockerfile compose.yaml Cargo.toml Cargo.lock rust-toolchain.toml openapi.json src gateway migrations checks offline
    if ($LASTEXITCODE) { throw 'Archive failed' }
    $entry='set -eu; d=$(mktemp -d /root/cswsl.XXXXXXXX); trap ''rm -rf -- $d'' EXIT; tar -xf $1 -C $d; cd $d; chmod 755 .; sh offline/wsl_engine.sh $2 $3'
    if ($Holdout -and ($ContextAB -or $TimingAB -or $TurnsAB -or $NativeAB -or $CheckAB -or $GoalAB -or $LiveAB)) { throw "Select only one comparison" }
    if ($ContextAB -and ($TimingAB -or $TurnsAB -or $NativeAB -or $CheckAB -or $GoalAB -or $LiveAB)) { throw "Select only one comparison" }
    if ($TimingAB -and ($TurnsAB -or $NativeAB -or $CheckAB -or $GoalAB -or $LiveAB)) { throw "Select only one comparison" }
    if ($TurnsAB -and ($NativeAB -or $CheckAB -or $GoalAB -or $LiveAB)) { throw "Select only one comparison" }
    if (($NativeAB -and ($CheckAB -or $GoalAB -or $LiveAB)) -or ($LiveAB -and $GoalAB) -or ($CheckAB -and ($LiveAB -or $GoalAB))) { throw 'Select only one comparison' }
    if ($NativeAB -and $First -gt 0) {
        $base='dc27d189f376b9bee5f7a5abc889c46f7b328682'
        git diff --exit-code --quiet $base $sha -- . ':(exclude)offline/wsl_lab.py' ':(exclude)offline/wsl_lab.ps1' ':(exclude)offline/product_provider.py' ':(exclude)checks/test_sufficiency.py' ':(exclude)docs'
        if ($LASTEXITCODE) { throw 'Workload changed since native series admission' }
        $entry="export NATIVE_BASE=$base; "+$entry
    }
    $prefix=if ($Holdout) {"$Holdout-ab-"} elseif ($ContextAB) {"context-$ContextAB-ab-"} elseif ($TimingAB) {'timing-ab-'} elseif ($TurnsAB) {'turns-ab-'} elseif ($NativeAB) {'native-ab-'} elseif ($CheckAB) {'check-ab-'} elseif ($GoalAB) {'goals-ab-'} elseif ($LiveAB) {'live-ab-'} else {''}
    Write-Output "WSL CSFamilyLab $sha $prefix$Mode"
    if ($Mode -in 'inspect-observers','observer-replay') {
        $entry=$entry.Replace('sh offline/wsl_engine.sh','python3 -IB offline/observer_replay.py')
        if ($Mode -eq 'inspect-observers') {
            wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive inspect $sha
        } else {
            $secret=ConvertTo-SecureString ([IO.File]::ReadAllText($file))
            $cred=[pscredential]::new('lab',$secret)
            $cred.GetNetworkCredential().Password | wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive approved-observers-5 $sha
        }
    } elseif ($Mode -in 'inspect-evidence','evidence-reports') {
        $entry=$entry.Replace('sh offline/wsl_engine.sh','python3 -IB offline/evidence_replay.py')
        if ($Mode -eq 'inspect-evidence') {
            wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive inspect $sha
        } else {
            $secret=ConvertTo-SecureString ([IO.File]::ReadAllText($file))
            $cred=[pscredential]::new('lab',$secret)
            $cred.GetNetworkCredential().Password | wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive approved-text-1 $sha
        }
    } elseif ($Mode -in 'inspect-short','short-reports') {
        $entry=$entry.Replace('sh offline/wsl_engine.sh','python3 -IB offline/decision_reports.py')
        if ($Mode -eq 'inspect-short') {
            wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive inspect-short $sha
        } else {
            $secret=ConvertTo-SecureString ([IO.File]::ReadAllText($file))
            $cred=[pscredential]::new('lab',$secret)
            $cred.GetNetworkCredential().Password | wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive approved-short-1 $sha
        }
    } elseif ($Mode -in 'inspect-decision','decision-reports') {
        $entry=$entry.Replace('sh offline/wsl_engine.sh','python3 -IB offline/decision_reports.py')
        if ($Mode -eq 'inspect-decision') {
            wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive inspect $sha
        } else {
            $secret=ConvertTo-SecureString ([IO.File]::ReadAllText($file))
            $cred=[pscredential]::new('lab',$secret)
            $cred.GetNetworkCredential().Password | wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive approved-decision-1 $sha
        }
    } elseif ($Mode -in 'inspect-audio','audio-reports') {
        $entry=$entry.Replace('sh offline/wsl_engine.sh','python3 -IB offline/audio_reports.py')
        if ($Mode -eq 'inspect-audio') {
            wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive inspect $sha
        } else {
            $secret=ConvertTo-SecureString ([IO.File]::ReadAllText($file))
            $cred=[pscredential]::new('lab',$secret)
            $cred.GetNetworkCredential().Password | wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive approved-audio-5 $sha
        }
    } elseif ($Mode -in 'inspect-matrix','report-matrix') {
        $entry=$entry.Replace('sh offline/wsl_engine.sh','python3 -IB offline/report_matrix.py')
        if ($Mode -eq 'inspect-matrix') {
            wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive inspect $sha
        } else {
            $secret=ConvertTo-SecureString ([IO.File]::ReadAllText($file))
            $cred=[pscredential]::new('lab',$secret)
            $cred.GetNetworkCredential().Password | wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive approved-matrix-6 $sha
        }
    } elseif ($Mode -in 'inspect-reports','replay-reports') {
        $entry=$entry.Replace('sh offline/wsl_engine.sh','python3 -IB offline/report_replay.py')
        if ($Mode -eq 'inspect-reports') {
            wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive inspect $sha
        } else {
            $secret=ConvertTo-SecureString ([IO.File]::ReadAllText($file))
            $cred=[pscredential]::new('lab',$secret)
            $cred.GetNetworkCredential().Password | wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive approved-report-1 $sha
        }
    } elseif ($Mode -in 'inspect','replay') {
        $entry=$entry.Replace('sh offline/wsl_engine.sh','python3 -IB offline/replay_sufficiency.py')
        if ($Mode -eq 'inspect') {
            wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive inspect $sha
        } else {
            $secret=ConvertTo-SecureString ([IO.File]::ReadAllText($file))
            $cred=[pscredential]::new('lab',$secret)
            $cred.GetNetworkCredential().Password | wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive approved-text-2 $sha
        }
    } elseif ($Mode -in 'grade-owner','grade-disconnect','start-unopened') {
        if ($Holdout -notin 'observe1','observe2','prepare1','prepare2') { throw 'Unknown comparison' }
        $secret=ConvertTo-SecureString ([IO.File]::ReadAllText($file))
        $cred=[pscredential]::new('lab',$secret)
        $cred.GetNetworkCredential().Password | wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive "${prefix}${Mode}-$First" $sha
    } elseif ($Mode -eq 'paid') {
        $secret=ConvertTo-SecureString ([IO.File]::ReadAllText($file))
        $cred=[pscredential]::new('lab',$secret)
        $cred.GetNetworkCredential().Password | wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive "${prefix}approved-new-30-$First" $sha
    } else {
        wsl.exe -d CSFamilyLab -u root --exec sh -c $entry sh $archive "$prefix$Mode" $sha
    }
    if ($LASTEXITCODE) { throw 'Lab stopped. Check state before any continuation.' }
} finally {
    if ($archive -and (Test-Path -LiteralPath $archive)) { Remove-Item -LiteralPath $archive }
    Pop-Location
}

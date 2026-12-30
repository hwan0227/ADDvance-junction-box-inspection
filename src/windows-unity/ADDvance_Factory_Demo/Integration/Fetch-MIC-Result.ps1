param(
    [string] $MicHost = '<DEVICE_USER>@<DEVICE_IP>',
    [string] $RemotePath = '/home/<DEVICE_USER>/addvance/sixslot_mic/camera_pair/result.json'
)
$ErrorActionPreference = 'Stop'
$Inbox = Join-Path $PSScriptRoot 'Inbox'
New-Item -ItemType Directory -Path $Inbox -Force | Out-Null
$Temporary = Join-Path $Inbox ("download-{0}.tmp" -f [Guid]::NewGuid())
$Destination = Join-Path $Inbox 'result.json'
try {
    & scp ('{0}:{1}' -f $MicHost, $RemotePath) $Temporary
    if ($LASTEXITCODE -ne 0) { throw 'SCP transfer failed. The existing inbox was not replaced.' }
    $Result = Get-Content -LiteralPath $Temporary -Encoding UTF8 -Raw | ConvertFrom-Json
    if ([string]::IsNullOrWhiteSpace($Result.inspection_id) -or $Result.result -cnotin @('PASS','FAIL','REVIEW')) {
        throw 'Expected inspection_id and result (PASS, FAIL or REVIEW). The existing inbox was not replaced.'
    }
    if ([IO.File]::Exists($Destination)) { [IO.File]::Replace($Temporary, $Destination, $null) }
    else { [IO.File]::Move($Temporary, $Destination) }
    Write-Output ("{0}  {1}  {2}" -f $Result.inspection_id, $Result.result, $Destination)
} finally {
    if ([IO.File]::Exists($Temporary)) { [IO.File]::Delete($Temporary) }
}

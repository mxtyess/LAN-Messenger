param([switch]$CheckOnly, [Security.SecureString]$ApiToken)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'ddns-common.ps1')
Test-DdnsBinary
$currentAddress = Get-DdnsEthernetAddress
Write-Host "Target: $($ddnsMetadata.hostname) -> $currentAddress; DNS only; Ethernet source."
if ($CheckOnly) { Write-Host 'PASS: official binary hash, local address and exact target checked. No API call or credential read.'; exit 0 }
Protect-DdnsDirectory
$plainToken = $null
$pointer = [IntPtr]::Zero
try {
    $secureToken = if ($ApiToken) { $ApiToken } else { Read-Host 'Paste the restricted Cloudflare API token here (hidden input; do NOT send it in chat)' -AsSecureString }
    $pointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureToken)
    $plainToken = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($pointer).Trim()
    if ($plainToken.Length -lt 20) { throw 'Token input is empty or too short.' }
    $headers = @{Authorization=('Bearer '+$plainToken)}
    Write-Host 'Checking Cloudflare authorization and the existing pan A record...'
    try {
        $zones = Invoke-RestMethod -Uri ('https://api.cloudflare.com/client/v4/zones?name='+[Uri]::EscapeDataString($ddnsMetadata.zone)+'&status=active') -Headers $headers -TimeoutSec 20
    } catch {
        $httpStatus = if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { 'transport/TLS' }
        throw "Cloudflare zone query failed ($httpStatus). Check token permissions and connectivity. Token was not saved."
    }
    if (!$zones.success -or @($zones.result).Count -ne 1) { throw 'The token cannot see the active mxtweb.cc.cd zone. Check Zone Read and the specific-zone resource. Token was not saved.' }
    $zoneId = $zones.result[0].id
    try {
        $records = Invoke-RestMethod -Uri ('https://api.cloudflare.com/client/v4/zones/'+$zoneId+'/dns_records?name='+[Uri]::EscapeDataString($ddnsMetadata.hostname)) -Headers $headers -TimeoutSec 20
    } catch {
        # Do not dump request objects or headers containing the token.
        $httpStatus = if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { 'transport/TLS' }
        throw "Cloudflare DNS query failed ($httpStatus). Check Zone DNS Edit permission. Token was not saved."
    }
    $aRecords = @($records.result | Where-Object {$_.type -eq 'A' -and $_.name -eq $ddnsMetadata.hostname})
    if (!$records.success -or $aRecords.Count -ne 1 -or @($records.result | Where-Object {$_.type -in @('AAAA','CNAME')}).Count -gt 0) { throw 'Expected one pan A record, without conflicting CNAME/AAAA. Existing DNS was not changed.' }
    if ($aRecords[0].proxied) { throw 'The pan A record must be DNS only (gray cloud). Existing DNS was not changed.' }
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss-fff'
    $records.result | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $ddnsDirectory ('record-before-'+$stamp+'.json')) -Encoding UTF8
    # Validate DNS Edit permission and perform the first exact-record synchronization.
    # PATCH only the IP, TTL and proxy fields; preserve all other record properties.
    $firstUpdate = @{content=$currentAddress;ttl=[int]$ddnsMetadata.ttl;proxied=$false} | ConvertTo-Json
    try {
        $updated = Invoke-RestMethod -Method Patch -Uri ('https://api.cloudflare.com/client/v4/zones/'+$zoneId+'/dns_records/'+$aRecords[0].id) -Headers $headers -ContentType 'application/json' -Body $firstUpdate -TimeoutSec 20
    } catch {
        $httpStatus = if ($_.Exception.Response) { [int]$_.Exception.Response.StatusCode } else { 'transport/TLS' }
        throw "The first pan A-record update failed ($httpStatus). Check Zone DNS Edit permission. Token was not saved."
    }
    if (!$updated.success -or $updated.result.name -ne $ddnsMetadata.hostname -or $updated.result.content -ne $currentAddress -or $updated.result.proxied) { throw 'Cloudflare did not confirm the exact DNS-only campus A-record update.' }
    Write-Host "Verified DNS Edit permission. A record synchronized to $currentAddress."
    if (Test-Path -LiteralPath $ddnsConfig) { Copy-Item -LiteralPath $ddnsConfig -Destination (Join-Path $ddnsDirectory ('config-before-'+$stamp+'.json')) }
    $config = [ordered]@{
        dnsconf=@([ordered]@{
            name='MXT campus pan record'
            ipv4=[ordered]@{enable=$true;gettype='netInterface';netinterface=$ddnsMetadata.interface_name;domains=@($ddnsMetadata.domain_spec)}
            ipv6=[ordered]@{enable=$false;domains=@()}
            dns=[ordered]@{name='cloudflare';id='';secret=$plainToken}
            ttl=[string]$ddnsMetadata.ttl
        })
        notallowwanaccess=$true
        lang='zh'
    }
    Assert-DdnsScope $config
    $json = $config | ConvertTo-Json -Depth 8
    [IO.File]::WriteAllText($ddnsConfig,$json,[Text.UTF8Encoding]::new($false))
    $config=$null; $json=$null
    Write-Host 'Authorization saved only in the private, ACL-restricted DDNS config directory.'
} finally {
    if ($pointer -ne [IntPtr]::Zero) { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($pointer) }
    $headers=$null; $plainToken=$null; $secureToken=$null
}
# A limited logon task needs no administrator password and adds no resident shell.
$existingTask=Get-ScheduledTask -TaskName $ddnsTaskName -TaskPath '\' -ErrorAction SilentlyContinue
if ($existingTask) {
    if (!(($existingTask.Actions | Where-Object {$_.Arguments -like "*$ddnsProject*"}).Count -gt 0)) { throw 'Unrelated task uses the DDNS task name; it was preserved.' }
    Export-ScheduledTask -TaskName $ddnsTaskName -TaskPath '\' | Set-Content -LiteralPath (Join-Path $ddnsDirectory ('task-before-'+(Get-Date -Format 'yyyyMMdd-HHmmss-fff')+'.xml')) -Encoding Unicode
}
$shell=$ddnsShellPath
$action=New-ScheduledTaskAction -Execute $shell -Argument ('-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File "'+(Join-Path $PSScriptRoot 'start-ddns.ps1')+'"') -WorkingDirectory $ddnsProject
$user=[Security.Principal.WindowsIdentity]::GetCurrent().Name
$trigger=New-ScheduledTaskTrigger -AtLogOn -User $user
$trigger.Delay='PT30S'
$principal=New-ScheduledTaskPrincipal -UserId $user -LogonType Interactive -RunLevel Limited
$taskSettings=New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -ExecutionTimeLimit (New-TimeSpan -Minutes 5) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)
Register-ScheduledTask -TaskName $ddnsTaskName -TaskPath '\' -Action $action -Trigger $trigger -Principal $principal -Settings $taskSettings -Description 'MXT campus DDNS: only pan.mxtweb.cc.cd, Ethernet IPv4, existing private configuration.' -Force | Out-Null
& $shell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'stop-ddns.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Could not restart the project DDNS process.' }
& $shell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $PSScriptRoot 'start-ddns.ps1')
if ($LASTEXITCODE -ne 0) { throw 'Could not start DDNS. Inspect the private error log.' }
Write-Host 'DDNS process is running and logon startup is registered. Verify the first successful Cloudflare sync in the private log.'

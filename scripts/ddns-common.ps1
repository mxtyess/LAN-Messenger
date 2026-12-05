# Shared, non-secret paths and configuration. Do not print the DDNS config file.
# Codex's PowerShell 7 module path can be inherited by Windows PowerShell 5.1.
# Load the security cmdlets belonging to this exact host; change no machine settings.
Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1') -ErrorAction Stop
$ddnsProject = Split-Path -Parent $PSScriptRoot
$ddnsPython = Join-Path $ddnsProject '.venv\Scripts\python.exe'
$ddnsRuntimeJson = & $ddnsPython (Join-Path $PSScriptRoot 'runtime_info.py')
if ($LASTEXITCODE -ne 0) { throw 'Cannot read application data directory.' }
$ddnsRuntime = $ddnsRuntimeJson | ConvertFrom-Json
$ddnsDirectory = Join-Path $ddnsRuntime.data_dir 'ddns'
$ddnsConfig = Join-Path $ddnsDirectory 'config.json'
$ddnsExe = Join-Path $ddnsProject 'tools\ddns-go\ddns-go.exe'
$ddnsMetadata = Get-Content -LiteralPath (Join-Path $ddnsProject 'tools\ddns-go\deployment.json') -Raw | ConvertFrom-Json
$ddnsTaskName = 'MXT-NB-DDNS'
$ddnsShellPath = Join-Path $env:LOCALAPPDATA 'Microsoft\WindowsApps\pwsh.exe'
if (!(Test-Path -LiteralPath $ddnsShellPath)) { $ddnsShellPath = Join-Path $env:ProgramFiles 'PowerShell\7\pwsh.exe' }
if (!(Test-Path -LiteralPath $ddnsShellPath)) { $ddnsShellPath = Join-Path $env:SystemRoot 'System32\WindowsPowerShell\v1.0\powershell.exe' }

function Protect-DdnsDirectory {
    if (!(Test-Path -LiteralPath $ddnsDirectory)) { New-Item -ItemType Directory -Path $ddnsDirectory | Out-Null }
    $directory = Get-Item -LiteralPath $ddnsDirectory
    if ($directory.Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'DDNS data directory must not be a reparse point.' }
    # Restrict the newly dedicated private directory, never the shared upload folder.
    $user = [Security.Principal.WindowsIdentity]::GetCurrent().User
    # icacls changes only this directory's DACL and does not request SACL privileges.
    $rights=@(('*'+$user.Value+':(OI)(CI)F'),'*S-1-5-18:(OI)(CI)F','*S-1-5-32-544:(OI)(CI)F')
    & (Join-Path $env:SystemRoot 'System32\icacls.exe') $ddnsDirectory /inheritance:r /grant:r $rights | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'Cannot restrict the private DDNS directory permissions.' }
}

function Test-DdnsBinary {
    if (!(Test-Path -LiteralPath $ddnsExe)) { throw 'Verified ddns-go executable is missing.' }
    if ((Get-FileHash -LiteralPath $ddnsExe -Algorithm SHA256).Hash -ne $ddnsMetadata.binary_sha256) {
        throw 'ddns-go executable hash differs from the verified official release.'
    }
}

function Get-DdnsEthernetAddress {
    $adapter = Get-NetAdapter -Name $ddnsMetadata.interface_name -ErrorAction Stop
    if ($adapter.Status -ne 'Up') { throw 'Configured Ethernet adapter is not connected.' }
    $addresses = @(Get-NetIPAddress -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 -AddressState Preferred -ErrorAction Stop | Where-Object {$_.IPAddress -match '^10\.72\.\d{1,3}\.\d{1,3}$'})
    if ($addresses.Count -ne 1) { throw 'Expected one current campus IPv4 on the configured Ethernet adapter.' }
    return $addresses[0].IPAddress
}

function Assert-DdnsScope($config) {
    if (@($config.dnsconf).Count -ne 1) { throw 'Expected exactly one DDNS configuration.' }
    $entry = $config.dnsconf[0]
    if ($entry.dns.name -ne 'cloudflare' -or !$entry.dns.secret -or !$entry.ipv4.enable -or $entry.ipv6.enable -or $entry.ipv4.gettype -ne 'netInterface' -or $entry.ipv4.netinterface -ne $ddnsMetadata.interface_name -or @($entry.ipv4.domains).Count -ne 1 -or $entry.ipv4.domains[0] -ne $ddnsMetadata.domain_spec) {
        throw 'DDNS scope must be the configured Ethernet adapter and exact pan record only.'
    }
}

# Local credential entry only. Never puts the token in process arguments or logs.
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
. (Join-Path $PSScriptRoot 'ddns-common.ps1')
Protect-DdnsDirectory
$statusFile=Join-Path $ddnsDirectory 'setup-status.json'
function Save-SetupStatus($state,$message) {
    [PSCustomObject]@{state=$state;message=$message;time=(Get-Date).ToString('yyyy-MM-dd HH:mm:ss')} | ConvertTo-Json | Set-Content -LiteralPath $statusFile -Encoding UTF8
}
$form=New-Object Windows.Forms.Form
$form.Text='MXT DDNS - local Cloudflare authorization'
$form.Size=New-Object Drawing.Size(640,330)
$form.StartPosition='CenterScreen'
$form.FormBorderStyle='FixedDialog'
$form.MaximizeBox=$false
$form.TopMost=$true
$label=New-Object Windows.Forms.Label
$label.Text="Target: pan.mxtweb.cc.cd`r`nPaste the scoped Cloudflare API TOKEN below. Do not use the Global API Key."
$label.Location=New-Object Drawing.Point(20,20)
$label.Size=New-Object Drawing.Size(580,48)
$inputBox=New-Object Windows.Forms.TextBox
$inputBox.Location=New-Object Drawing.Point(20,82)
$inputBox.Size=New-Object Drawing.Size(580,26)
$inputBox.UseSystemPasswordChar=$true
$button=New-Object Windows.Forms.Button
$button.Text='Verify and enable DDNS'
$button.Location=New-Object Drawing.Point(20,127)
$button.Size=New-Object Drawing.Size(220,35)
$statusLabel=New-Object Windows.Forms.Label
$statusLabel.Location=New-Object Drawing.Point(20,180)
$statusLabel.Size=New-Object Drawing.Size(580,100)
$statusLabel.Text='Input stays on this computer. No token is sent to chat or shown in logs.'
$button.Add_Click({
    if (!$inputBox.Text.Trim()) { $statusLabel.Text='Paste the API token first.'; return }
    $secure=ConvertTo-SecureString -String $inputBox.Text.Trim() -AsPlainText -Force
    $inputBox.Clear()
    $button.Enabled=$false
    $statusLabel.Text='Checking Cloudflare and configuring the updater. Please wait...'
    [Windows.Forms.Application]::DoEvents()
    try {
        & (Join-Path $PSScriptRoot 'configure-ddns.ps1') -ApiToken $secure
        Save-SetupStatus 'success' 'Configured and started; first live synchronization still needs verification.'
        $statusLabel.Text='DDNS enabled. You can close this window. Return to Codex for live verification.'
        $inputBox.Enabled=$false
    } catch {
        $message=$_.Exception.Message
        Save-SetupStatus 'error' $message
        $statusLabel.Text=$message
        $button.Enabled=$true
    } finally { $secure=$null }
})
$form.Controls.AddRange(@($label,$inputBox,$button,$statusLabel))
$form.AcceptButton=$button
Save-SetupStatus 'waiting' 'Waiting for local token input.'
[void]$form.ShowDialog()

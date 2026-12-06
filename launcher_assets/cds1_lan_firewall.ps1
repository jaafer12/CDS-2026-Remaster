# Allows Conflict: Desert Storm (part 1) LAN multiplayer through Windows Firewall.
# Local subnet only - the game is NOT exposed to the internet.
$exe = Join-Path (Split-Path $PSScriptRoot -Parent) 'Conflict.Desert.Storm.the two part.(1+2).pc\Conflict Desert Storm 1\DesertStorm.exe'
$name = 'Conflict Desert Storm 1 - LAN Co-op'
Get-NetFirewallRule -DisplayName "$name*" -ErrorAction SilentlyContinue | Remove-NetFirewallRule
foreach ($dir in 'Inbound','Outbound') {
  foreach ($proto in 'UDP','TCP') {
    New-NetFirewallRule -DisplayName "$name ($dir $proto)" -Direction $dir -Program $exe -Protocol $proto `
      -Action Allow -Profile Private,Domain -RemoteAddress LocalSubnet | Out-Null
  }
}
# DirectPlay session enumeration helper (dpnsvr) listens on UDP 6073
New-NetFirewallRule -DisplayName "$name (DirectPlay dpnsvr)" -Direction Inbound -Program "$env:windir\SysWOW64\dpnsvr.exe" `
  -Protocol UDP -Action Allow -Profile Private,Domain -RemoteAddress LocalSubnet | Out-Null
"OK" | Set-Content (Join-Path $PSScriptRoot 'cds1_lan_firewall.done')

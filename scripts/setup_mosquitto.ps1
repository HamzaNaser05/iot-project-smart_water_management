# Windows version of setup_mosquitto.sh
# Installs the private Mosquitto config and creates the MQTT users from ..\.env
# Usage (PowerShell *as Administrator*, from the project folder):
#   powershell -ExecutionPolicy Bypass -File scripts\setup_mosquitto.ps1
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $PSScriptRoot
$Mq   = Join-Path $env:ProgramFiles "mosquitto"
if (-not (Test-Path "$Mq\mosquitto.exe")) { throw "Mosquitto not found in $Mq. Install it first." }

# Read KEY=VALUE pairs from .env
$EnvVars = @{}
Get-Content (Join-Path $Root ".env") | ForEach-Object {
    if ($_ -match '^\s*([^#=]+?)\s*=\s*(.*)$') { $EnvVars[$Matches[1]] = $Matches[2] }
}

# Mosquitto accepts forward slashes on Windows and avoids escaping problems
$MqFwd = $Mq -replace '\\', '/'

# Keep the original config once, then install ours with Windows paths
if (-not (Test-Path "$Mq\mosquitto.conf.orig")) { Copy-Item "$Mq\mosquitto.conf" "$Mq\mosquitto.conf.orig" }
(Get-Content (Join-Path $Root "config\mosquitto\water_flow.conf")) `
    -replace '/etc/mosquitto/passwd', "$MqFwd/passwd" `
    -replace '/etc/mosquitto/water_flow.acl', "$MqFwd/water_flow.acl" |
    Set-Content -Encoding ascii "$Mq\mosquitto.conf"
Copy-Item (Join-Path $Root "config\mosquitto\water_flow.acl") "$Mq\water_flow.acl" -Force

# Create the password file (-c on the first user creates/overwrites it)
$Passwd = "$Mq\passwd"
& "$Mq\mosquitto_passwd.exe" -c -b $Passwd $EnvVars.MQTT_DEVICE_USER  $EnvVars.MQTT_DEVICE_PASS
& "$Mq\mosquitto_passwd.exe"    -b $Passwd $EnvVars.MQTT_NODERED_USER $EnvVars.MQTT_NODERED_PASS
& "$Mq\mosquitto_passwd.exe"    -b $Passwd $EnvVars.MQTT_TEST_USER    $EnvVars.MQTT_TEST_PASS

Set-Service mosquitto -StartupType Automatic
Restart-Service mosquitto
Start-Sleep 1
if ((Get-Service mosquitto).Status -eq "Running") { Write-Host "=== MOSQUITTO CONFIGURED ===" }
else { throw "Mosquitto service did not start; check $Mq\mosquitto.conf" }

# Windows setup (same private stack as on Linux)

Each laptop runs its **own** complete private stack:
Wokwi for VS Code → local Mosquitto (127.0.0.1:1883, login + ACL) → Node-RED (:1880).
We share **code** through git. We share the **`.env` file** privately (direct message or USB, never commit it)
so that the same firmware credentials work on both laptops.

> The Windows script has not been tested on a Windows machine yet. Report anything that fails.

## 1. Install the tools (PowerShell)

```powershell
winget install -e --id OpenJS.NodeJS.LTS
winget install -e --id Python.Python.3.12
winget install -e --id Git.Git
winget install -e --id Microsoft.VisualStudioCode
winget install -e --id EclipseFoundation.Mosquitto
winget install -e --id thomasnordquist.MQTT-Explorer
winget install -e --id SQLite.SQLite
```

If a `winget` id is not found, use the official installers instead: nodejs.org, python.org (tick "Add to PATH"),
mosquitto.org/download, mqtt-explorer.com.

**Close and reopen PowerShell** after installing, so that PATH is updated.

## 2. Node-RED + nodes

```powershell
npm install -g --unsafe-perm node-red
node-red          # run once, then stop with Ctrl+C (this creates %USERPROFILE%\.node-red)
cd $env:USERPROFILE\.node-red
npm install @flowfuse/node-red-dashboard node-red-node-sqlite
node-red          # start it again → http://localhost:1880
```

If Windows Firewall asks about Node.js, allow only **Private networks**, or cancel. The dashboard is only needed locally.

## 3. VS Code extensions + Wokwi licence

```powershell
code --install-extension wokwi.wokwi-vscode
code --install-extension platformio.platformio-ide
```

Then in VS Code: `F1` → **Wokwi: Request a New License** → sign in with **your own** Wokwi account → confirm.

## 4. Get the project and the private config

```powershell
git clone <our-repo-url> water_flow
cd water_flow
# put the .env file you received privately into this folder
```

## 5. Configure the private Mosquitto (PowerShell **as Administrator**)

```powershell
cd <path>\water_flow
powershell -ExecutionPolicy Bypass -File scripts\setup_mosquitto.ps1
```

This backs up `C:\Program Files\mosquitto\mosquitto.conf` to `mosquitto.conf.orig`, installs our config
(localhost only, no anonymous clients, ACL), creates the 3 users from `.env`, and restarts the `mosquitto` service.

## 6. Python test environment

```powershell
py -m venv .venv
.venv\Scripts\pip install -r tests\requirements.txt
.venv\Scripts\pytest -v tests\test_broker.py      # all tests should pass
```

## Linux → Windows command cheat-sheet

| Linux | Windows |
|---|---|
| `sudo systemctl restart mosquitto` | `Restart-Service mosquitto` (Admin) |
| `sudo systemctl stop mosquitto` (failure test T5) | `Stop-Service mosquitto` (Admin) |
| `.venv/bin/pytest` | `.venv\Scripts\pytest` |
| `mosquitto_sub -h 127.0.0.1 -u … -P … -t 'swm/#' -v` | `& "C:\Program Files\mosquitto\mosquitto_sub.exe" -h 127.0.0.1 -u … -P … -t "swm/#" -v` |
| `~/.node-red` | `%USERPROFILE%\.node-red` |

"""Deploy node-red/flows.json to the local Node-RED (full deploy via the Admin API).

Fills in, at deploy time only (they are never written to flows.json):
  * the MQTT credentials of the backend user (MQTT_NODERED_USER / _PASS from .env)
  * the absolute path of the SQLite database (<repo>/data/water.db)
Node-RED then stores the credentials encrypted in its own flows_cred.json.

Usage:  python3 node-red/deploy.py [--url http://127.0.0.1:1880] [--backup-dir node-red/backups]
Works the same on Windows (py node-red\\deploy.py). Standard library only.
"""
import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path: Path) -> dict:
    env = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            k, v = line.split("=", 1)
            env[k.strip()] = v.strip()
    return env


def request(url, method="GET", body=None, headers=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers=headers or {})
    with urllib.request.urlopen(req, timeout=20) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:1880")
    ap.add_argument("--backup-dir", default=str(ROOT / "node-red" / "backups"))
    args = ap.parse_args()

    env = load_env(ROOT / ".env")
    flows = json.loads((ROOT / "node-red" / "flows.json").read_text())
    db_path = ROOT / "data" / "water.db"
    db_path.parent.mkdir(exist_ok=True)

    for node in flows:
        if node["type"] == "mqtt-broker":
            node["credentials"] = {"user": env["MQTT_NODERED_USER"], "password": env["MQTT_NODERED_PASS"]}
        if node["type"] == "sqlitedb":
            node["db"] = db_path.as_posix()

    # Back up whatever is deployed now (never lose someone's flows)
    current = request(f"{args.url}/flows", headers={"Node-RED-API-Version": "v1"})
    if current:
        backup_dir = Path(args.backup_dir)
        backup_dir.mkdir(parents=True, exist_ok=True)
        backup = backup_dir / f"flows_backup_{time.strftime('%Y%m%d_%H%M%S')}.json"
        backup.write_text(json.dumps(current, indent=2))
        print(f"backed up {len(current)} existing nodes -> {backup}")

    request(f"{args.url}/flows", method="POST", body=flows,
            headers={"Content-Type": "application/json", "Node-RED-API-Version": "v1",
                     "Node-RED-Deployment-Type": "full"})
    print(f"deployed {len(flows)} nodes to {args.url} (db: {db_path})")
    print(f"dashboard: {args.url}/dashboard")


if __name__ == "__main__":
    try:
        main()
    except urllib.error.URLError as e:
        sys.exit(f"cannot reach Node-RED: {e}. Is it running?")

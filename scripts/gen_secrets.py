"""Generate a firmware secrets header from the project .env file.

Usage:  python3 scripts/gen_secrets.py <output secrets.h>
The output file is git-ignored; never commit it.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def load_env(path: Path) -> dict:
    env = {}
    for line in path.read_text().splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            env[key.strip()] = value.strip()
    return env


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    env = load_env(ROOT / ".env")
    out = Path(sys.argv[1])
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        "// AUTO-GENERATED from .env by scripts/gen_secrets.py - do not commit\n"
        "#pragma once\n\n"
        '#define WIFI_SSID      "Wokwi-GUEST"   // Wokwi simulated access point (open)\n'
        '#define WIFI_PASS      ""\n\n'
        '// The Wokwi private gateway maps host.wokwi.internal to this computer\n'
        '#define MQTT_HOST      "host.wokwi.internal"\n'
        f'#define MQTT_PORT      {env["MQTT_PORT"]}\n'
        f'#define MQTT_USER      "{env["MQTT_DEVICE_USER"]}"\n'
        f'#define MQTT_PASS      "{env["MQTT_DEVICE_PASS"]}"\n'
        f'#define TOPIC_ROOT     "{env["MQTT_TOPIC_ROOT"]}"\n'
    )
    out.chmod(0o600)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()

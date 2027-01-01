"""Evidence for test T5: are any telemetry samples missing from the database?

For every device start-up (boot id) in the chosen window it lists the sequence numbers that never
arrived, how many samples were delivered from the device's offline buffer, and any duplicates.

Usage:  python3 scripts/check_gaps.py [--minutes 60] [--device dev01]
"""
import argparse
import sqlite3
import time
from pathlib import Path

DB = Path(__file__).resolve().parent.parent / "data" / "water.db"


def ranges(nums):
    """[3,4,5,9] -> '3-5, 9'"""
    out, start, prev = [], None, None
    for n in nums:
        if start is None:
            start = prev = n
        elif n == prev + 1:
            prev = n
        else:
            out.append(f"{start}-{prev}" if start != prev else str(start))
            start = prev = n
    if start is not None:
        out.append(f"{start}-{prev}" if start != prev else str(start))
    return ", ".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--minutes", type=int, default=60)
    ap.add_argument("--device", default="dev01")
    args = ap.parse_args()

    since = int((time.time() - args.minutes * 60) * 1000)
    con = sqlite3.connect(DB)
    rows = con.execute(
        "SELECT boot, seq, buffered, ts FROM telemetry WHERE device=? AND ts>=? AND boot IS NOT NULL ORDER BY ts",
        (args.device, since)).fetchall()
    if not rows:
        print(f"no telemetry with a boot id for {args.device} in the last {args.minutes} min")
        return

    ok = True
    boots = {}
    for boot, seq, buffered, ts in rows:
        b = boots.setdefault(boot, {"seqs": [], "buffered": 0, "first": ts, "last": ts})
        b["seqs"].append(seq)
        b["buffered"] += buffered
        b["last"] = ts
    for boot, b in boots.items():
        seqs = sorted(b["seqs"])
        unique = sorted(set(seqs))
        missing = sorted(set(range(unique[0], unique[-1] + 1)) - set(unique))
        dups = len(seqs) - len(unique)
        span = time.strftime("%H:%M:%S", time.localtime(b["first"] / 1000)) + "–" + \
            time.strftime("%H:%M:%S", time.localtime(b["last"] / 1000))
        print(f"boot {boot}  {span}  seq {unique[0]}..{unique[-1]}  stored {len(unique)}  "
              f"from offline buffer {b['buffered']}  duplicates {dups}  "
              f"missing {len(missing)}{' (' + ranges(missing) + ')' if missing else ''}")
        ok = ok and not missing and not dups
    print("RESULT:", "PASS - no gaps, no duplicates" if ok else "FAIL")


if __name__ == "__main__":
    main()

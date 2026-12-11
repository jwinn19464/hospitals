"""Compare two audit runs hospital by hospital: result and time, side by side.

    python scripts/compare_runs.py main w16        # data/review/audit.csv against data/review/runs/w16/audit.csv
    python scripts/compare_runs.py w8 w16          # two named runs

"main" is data/review/audit.csv; any other name is a run made with audit_hub.py --run NAME (a path to
an audit.csv works too). Writes data/review/runs/compare-<A>-<B>.csv (one row per hospital in either
run: each measure from A and B beside each other, the change in seconds, whether the result changed)
and prints how many results changed and the five-number summary of time in each run.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import statistics as st
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import audit_hub as ah  # noqa: E402
import audit_stats as ast  # noqa: E402

MEASURES = ["audit", "agrees", "seconds", "time_note", "slowest_request_seconds", "timeouts", "cut_off", "requests", "sites_contacted", "most_requests_one_site", "seconds_waiting",
            "detail", "file_checked", "checked_at"]


def path_of(name: str) -> Path:
    if name == "main":
        return ah.rh.REVIEW_DIR / "audit.csv"
    p = Path(name).expanduser()
    return p if p.suffix == ".csv" else ah.run_dir(name) / "audit.csv"


def read(p: Path) -> dict[str, dict]:
    with p.open(newline="", encoding="utf-8") as f:
        return {r["ccn"]: r for r in csv.DictReader(f)}


def busy_seconds(rows) -> float:
    """Wall-clock time the run was actually working: the union of each hospital's
    [checked_at - seconds, checked_at]. Hospitals running side by side count once, and gaps between
    sessions (stopped overnight, resumed later) don't count at all."""
    spans = []
    for r in rows:
        try:
            end = dt.datetime.fromisoformat(r["checked_at"]).timestamp()
            spans.append((end - float(r["seconds"]), end))
        except (KeyError, ValueError, TypeError):
            continue
    total, cur = 0.0, None
    for a, b in sorted(spans):
        if cur and a <= cur[1]:
            cur[1] = max(cur[1], b)
        else:
            if cur:
                total += cur[1] - cur[0]
            cur = [a, b]
    return total + (cur[1] - cur[0] if cur else 0.0)


def logged_seconds(name: str) -> tuple[float, int]:
    """Whole-run time from run-log.csv: the audit sessions of this run, added up (they ran one after
    another), and how many sessions."""
    p = ah.rh.REVIEW_DIR / "run-log.csv"
    if not p.exists():
        return 0.0, 0
    with p.open(newline="", encoding="utf-8") as f:
        w = [float(r["wall_seconds"]) for r in csv.DictReader(f)
             if r.get("tool") == "audit" and r.get("run") == name and r.get("wall_seconds")]
    return sum(w), len(w)


def compare(a: dict[str, dict], b: dict[str, dict], na: str, nb: str) -> list[dict]:
    out = []
    for ccn in sorted(set(a) | set(b), key=lambda c: ((a.get(c) or b.get(c))["state"], c)):
        x, y = a.get(ccn, {}), b.get(ccn, {})
        base = x or y
        row = {"ccn": ccn, "name": base.get("name", ""), "state": base.get("state", "")}
        for m in MEASURES:
            row[f"{m}_{na}"], row[f"{m}_{nb}"] = x.get(m, ""), y.get(m, "")
        try:
            row["seconds_change"] = round(float(y["seconds"]) - float(x["seconds"]), 1)
        except (KeyError, ValueError):
            row["seconds_change"] = ""
        row["result_changed"] = "" if not (x and y) else ("yes" if x.get("audit") != y.get("audit") else "no")
        out.append(row)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("a")
    ap.add_argument("b")
    args = ap.parse_args(argv)
    pa, pb = path_of(args.a), path_of(args.b)
    for p in (pa, pb):
        if not p.exists():
            print(f"No audit at {p}.")
            return
    na, nb = (Path(n).stem if n.endswith(".csv") else n for n in (args.a, args.b))
    a, b = read(pa), read(pb)
    rows = compare(a, b, na, nb)
    out = ah.rh.REVIEW_DIR / "runs" / f"compare-{na}-{nb}.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    both = [r for r in rows if r["result_changed"]]
    print(f"{len(a)} hospitals in {na}, {len(b)} in {nb}, {len(both)} in both.")
    print(f"Result changed for {sum(1 for r in both if r['result_changed'] == 'yes')} of {len(both)}.")
    moves = Counter(f"{r[f'audit_{na}']} -> {r[f'audit_{nb}']}" for r in both if r["result_changed"] == "yes")
    for k, n in moves.most_common(10):
        print(f"  {n:5}  {k}")
    for name, rows_ in ((na, a), (nb, b)):
        t = [r["_s"] for r in ast.timed([dict(r) for r in rows_.values()])]
        if t:
            mn, q1, med, q3, mx = ast.five(t)
            print(f"Seconds per hospital in {name}: min {mn}, Q1 {q1}, median {med}, Q3 {q3}, max {mx}")
            busy = busy_seconds(rows_.values())
            logged, n = logged_seconds(name)
            line = f"  Whole run, wall clock: {ah.rh.fmt_duration(busy)} working (overlapping hospitals counted once)"
            if n:
                line += f"; run-log.csv: {ah.rh.fmt_duration(logged)} over {n} session{'s' if n > 1 else ''}"
            print(line)
    print(f"-> {out}")


if __name__ == "__main__":
    main()

"""Three tiers for each hospital in a batch: automatic, then semi-automatic, then manual.

1. Automatic: the crawler (scripts/review_hospitals.py) tries on its own. It passes when it finds
   a readable price file that names this hospital.
2. Semi-automatic, for the hospitals it missed: scripts/assist_review.py opens a web search of
   the hospital's name; you click the right result and press "Take over from here"; the machine
   looks for the file in your window. It passes when the machine (not you) reaches the file.
3. Manual, for the rest: the file needed you, you skipped the hospital, or the site refused the
   review window. Do these in your own browser and hand the file over with the path you took
   (assist_review.py --file ... --path ...).

Each batch is kept in data/review/pipeline.csv (one row per hospital and batch), and `status`
writes data/review/pipeline-<batch>.md with the rates and the hospitals still needing you.

Usage:
  python scripts/review_pipeline.py auto --batch b3 --sample 10       # pick 10 (varied), run tier 1
  python scripts/review_pipeline.py auto --batch b3 --ccn 340010 ...  # or name them
  python scripts/review_pipeline.py assist --batch b3 --reviewer NAME # tier 2 on tier-1 misses
  python scripts/review_pipeline.py status --batch b3                 # rates, and what needs you
"""

from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_hospitals as rh  # noqa: E402

PIPE = rh.REVIEW_DIR / "pipeline.csv"
COLS = ["batch", "ccn", "name", "state", "problem", "tier1", "tier1_detail", "tier1_file", "picked_on"]


# ---------------------------------------------------------------- picking a batch

def problem(h: dict) -> str:
    r = h.get("txt_check_reason", "")
    return ("uncertain match" if r.startswith("uncertain") else "no website known" if "not known" in r else
            "blocks crawlers" if ("blocks" in r or "403" in r or "429" in r) else "TLS error" if "TLS" in r else "other")


def sample(n: int, seed: int, exclude: set[str]) -> list[dict]:
    """n unsure hospitals, varied: problems roughly in proportion (at least one of each where n allows),
    one per state, at most a third of one hospital type."""
    hs = [h for h in rh.unsure_hospitals() if h["ccn"] not in exclude]
    by = collections.defaultdict(list)
    for h in hs:
        by[problem(h)].append(h)
    rnd = random.Random(seed)
    total = sum(len(v) for v in by.values())
    quota = {k: max(1, round(n * len(v) / total)) for k, v in by.items()}
    while sum(quota.values()) > n:
        quota[max(quota, key=quota.get)] -= 1
    pick, states, types = [], set(), collections.Counter()
    for k, q in sorted(quota.items(), key=lambda kv: -kv[1]):
        pool = by[k][:]
        rnd.shuffle(pool)
        for h in pool:
            if sum(problem(p) == k for p in pick) >= q:
                break
            if h["state"] in states or types[h.get("facility_type", "")] >= max(2, n // 3):
                continue
            pick.append(h)
            states.add(h["state"])
            types[h.get("facility_type", "")] += 1
    # Short (few types or states to choose from): relax the type limit, then one-per-state.
    for strict_states in (True, False):
        pool = [h for h in hs if h not in pick]
        rnd.shuffle(pool)
        for h in pool:
            if len(pick) >= n:
                break
            if strict_states and h["state"] in states:
                continue
            pick.append(h)
            states.add(h["state"])
    return pick[:n]


# ---------------------------------------------------------------- tiers

def tier1_result(row: dict) -> tuple[str, str]:
    """('found', ...) when the crawler alone found a readable file naming this hospital."""
    mr, names = row.get("machine_readable", ""), row.get("file_names_hospital", "")
    if mr.startswith("yes") and names == "yes":
        return "found", mr
    why = row.get("auto_verdict", "")
    if row.get("blocked"):
        why += f" ({row['blocked'][:80]})"
    return "missed", f"{why}; file: {mr}"


def latest(path: Path, key="ccn") -> dict:
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                out[r[key]] = r
    return out


def tier2_result(ccn: str, paths: dict, decisions: dict, skips: dict) -> tuple[str, str]:
    """After the person picked the site: did the machine find the file? Else what happened."""
    p, d = paths.get(ccn), decisions.get(ccn, {})
    if p:
        steps = p["steps"]
        f = next((x for x in reversed(steps) if x["kind"] == "file"), None)
        took = any(x.get("by") == "machine" for x in steps)
        if f and (f.get("by") == "machine" or f.get("via_text") in ("found by the machine", "found through cms-hpt.txt")):
            return "machine found it", "after you picked the site" + ("" if took else " (from its cms-hpt.txt)")
        if f and f.get("by") == "you (typed)":
            return "manual (own browser)", "the review window could not be used; path typed"
        if f:
            return "you found it", ("machine took over but missed it" if took else "found by hand, without Take over")
        return "no file", d.get("file_check", "")
    if ccn in decisions:
        return ("no file" if d.get("file_check") in ("none", "blocked") else "you found it"), d.get("file_check", "")
    if ccn in skips:
        s = skips[ccn]
        return "needs manual", "skipped" + (f" after Take over: {s['machine_log'][-1]}" if s.get("took_over") and s.get("machine_log") else "")
    return "not reviewed yet", ""


def load_pipe() -> list[dict]:
    if not PIPE.exists():
        return []
    with PIPE.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def save_pipe(rows: list[dict]):
    PIPE.parent.mkdir(parents=True, exist_ok=True)
    with PIPE.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- commands

def cmd_auto(a):
    rows = load_pipe()
    if a.ccn:
        hs = rh.unsure_hospitals(set(a.ccn))
    else:
        taken = {r["ccn"] for r in rows} | rh.reviewed_by_hand() | set(latest(rh.REVIEW_DIR / "skips.jsonl"))
        hs = sample(a.sample, a.seed, taken)
    ccns = [h["ccn"] for h in hs]
    print(f"Tier 1 (automatic) on {len(ccns)} hospitals: {' '.join(ccns)}")
    rh.main(["--ccn", *ccns] + (["--watch"] if a.watch else []) + (["--verbose"] if a.verbose else []))
    with rh.OUT.open(newline="", encoding="utf-8") as f:
        q = {r["ccn"]: r for r in csv.DictReader(f)}
    rows = [r for r in rows if not (r["batch"] == a.batch and r["ccn"] in ccns)]
    missed = []
    today_start = dt.datetime.now(dt.timezone.utc).replace(hour=0, minute=0, second=0).isoformat(timespec="seconds")
    for h in hs:
        if h["ccn"] not in q or (rh.STOP.is_set() and q[h["ccn"]].get("checked_at", "") < today_start):
            res, detail = "not checked", "run stopped before this hospital"
        else:
            res, detail = tier1_result(q.get(h["ccn"], {}))
        rows.append({"batch": a.batch, "ccn": h["ccn"], "name": h["name"], "state": h["state"], "problem": problem(h),
                     "tier1": res, "tier1_detail": detail[:200], "tier1_file": q.get(h["ccn"], {}).get("price_file", ""),
                     "picked_on": dt.date.today().isoformat()})
        if res != "found":
            missed.append(h["ccn"])
    save_pipe(rows)
    print(f"\nTier 1 found the file for {len(ccns) - len(missed)} of {len(ccns)}.")
    if missed:
        print(f"Tier 2 next (you click the site, then Take over from here):\n"
              f"  python scripts/review_pipeline.py assist --batch {a.batch} --reviewer YOUR-NAME")


def cmd_assist(a):
    import assist_review as ar
    missed = [r["ccn"] for r in load_pipe() if r["batch"] == a.batch and r["tier1"] != "found"]
    if not missed:
        print("Nothing for tier 2 in this batch.")
        return
    print("For each: click the right search result, press 'Take over from here', and step in only if it stops.\n"
          "If the site refuses the window, press Skip: it is flagged for the manual tier.")
    ar.main(["--ccn", *missed, "--reviewer", a.reviewer])
    cmd_status(a)


def cmd_status(a):
    rows = [r for r in load_pipe() if r["batch"] == a.batch]
    if not rows:
        print(f"No batch {a.batch!r}. Start it with: python scripts/review_pipeline.py auto --batch {a.batch} --sample 10")
        return
    paths = latest(rh.REVIEW_DIR / "paths.jsonl")
    skips = latest(rh.REVIEW_DIR / "skips.jsonl")
    decisions = {}
    p = rh.REVIEW_DIR / "assisted-decisions.csv"
    if p.exists():
        with p.open(newline="", encoding="utf-8") as f:
            decisions = {r["ccn"]: r for r in csv.DictReader(f)}
    n = len(rows)
    t1 = [r for r in rows if r["tier1"] == "found"]
    t2 = {r["ccn"]: tier2_result(r["ccn"], paths, decisions, skips) for r in rows if r["tier1"] != "found"}
    machine2 = [c for c, (res, _) in t2.items() if res == "machine found it"]
    manual = {c: v for c, v in t2.items() if res_is_manual(v[0])}
    lines = [f"# Review pipeline: batch {a.batch}", "", f"{n} hospitals, picked {rows[0]['picked_on']}.", "",
             "| Tier | Result | Count |", "|---|---|---|",
             f"| 1. Automatic | crawler found the file alone | {len(t1)} of {n} |",
             f"| 2. Semi-automatic | machine found it after you picked the site | {len(machine2)} of {len(t2)} |",
             f"| 3. Manual | needed you, or still needs you | {len(manual)} |", ""]
    if t1:
        lines += ["## Tier 1 found (spot-check a few by hand)", ""] + [f"- {r['ccn']} {r['name']}: {r['tier1_file']}" for r in t1] + [""]
    if t2:
        lines += ["## Tier 2", ""] + [f"- {c} {next(r['name'] for r in rows if r['ccn'] == c)}: **{res}** {('— ' + d) if d else ''}"
                                      for c, (res, d) in t2.items()] + [""]
    todo = {c: v for c, v in manual.items() if v[0] in ("needs manual", "not reviewed yet")}
    if todo:
        lines += ["## Still needs a fully manual look", "",
                  "In your own browser; then hand the file over with the path you took:", "",
                  "```", "python scripts/assist_review.py --file FILE --ccn CCN --website SITE --url FILE_ADDRESS "
                  "--path \"Link words (menu) > ... > File link\" --note \"why manual\" --reviewer YOUR-NAME", "```", ""]
        lines += [f"- {c} {next(r['name'] for r in rows if r['ccn'] == c)} ({next(r['state'] for r in rows if r['ccn'] == c)}): {res}"
                  f"{(' — ' + d) if d else ''}" for c, (res, d) in todo.items()] + [""]
    lines += ["## Why tier 1 missed", ""] + [f"- {r['ccn']}: {r['tier1_detail']}" for r in rows if r["tier1"] != "found"]
    text = "\n".join(lines)
    out = rh.REVIEW_DIR / f"pipeline-{a.batch}.md"
    out.write_text(text, encoding="utf-8")
    print(text + f"\n\n-> {out}")


def res_is_manual(res: str) -> bool:
    return res in ("you found it", "manual (own browser)", "needs manual", "not reviewed yet", "no file")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("auto", help="tier 1: the crawler on its own")
    p.add_argument("--batch", required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--sample", type=int, help="pick this many varied hospitals not yet reviewed")
    g.add_argument("--ccn", nargs="*")
    p.add_argument("--seed", type=int, default=int(dt.date.today().strftime("%Y%m%d")))
    p.add_argument("--watch", action="store_true", help="watch the crawler in a window")
    p.add_argument("--verbose", action="store_true", help="print every step of the crawler")
    p = sub.add_parser("assist", help="tier 2: you pick the site, the machine finds the file")
    p.add_argument("--batch", required=True)
    p.add_argument("--reviewer", default="")
    p = sub.add_parser("status", help="rates per tier, and what still needs you")
    p.add_argument("--batch", required=True)
    a = ap.parse_args(argv)
    {"auto": cmd_auto, "assist": cmd_assist, "status": cmd_status}[a.cmd](a)


if __name__ == "__main__":
    main()

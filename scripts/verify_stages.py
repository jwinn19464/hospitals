"""Does the review window confirm what the automatic audit found, and which hospitals need which stage?

For every hospital in a run, this puts the audit's result beside what happened in the review window
(semi-automatic) and by hand, and says:

  verified      the window found what the audit found
  contradicted  the window found something else (worth a look: the audit or the window may be wrong)
  another readable file  the audit confirmed the Hub's file; the window used a different readable one
  window unsure the window's decision was 'unsure'
  not verifiable the audit couldn't check it, so there is nothing to confirm

and which stage settled it:

  automatic        the audit settled it on its own
  semi-automatic   the audit couldn't, the review window did
  manual only      the window couldn't (skipped or unsure); settled by hand, or still waiting
  not yet          nothing has settled it

It also groups hospitals by why the audit couldn't settle them (website refuses crawlers, security
certificate, file can't be read in part, ...), so the stages can be compared across those reasons.

Writes runs/<RUN>/verification.csv (one row per hospital) and verification.md (the tables).
File links are compared after dropping http(s):// and www., so two links to the same file that differ
in other ways count as different: check 'contradicted' rows by eye before counting them as mistakes.

Usage: python scripts/verify_stages.py --run after-timeout-cap
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_hospitals as rh  # noqa: E402
import audit_hub as ah  # noqa: E402
import assist_review as ar  # noqa: E402

COLS = ["ccn", "batch", "name", "state", "hub_status", "audit", "detail", "why_not_automatic", "window", "window_file",
        "window_note", "findings", "new_name", "source", "hand_check", "checked_by", "verification", "settled_by", "see_on_site"]
FOUND = re.compile(r"website review found (https?://\S+)")
NOT_AUTOMATIC = (ah.BLOCKED, ah.DEFERRED, ah.NO_FILE)   # 'no file found' here means no website was known to search


def same(a: str, b: str) -> bool:
    """Two links to the same file: equal, or on the same host and sharing a long id (vendors such as
    hospitalpricedisclosure.com give one file links with ?pi= and ?pxi=)."""
    if ah.same_file(a, b):
        return True
    host = lambda u: re.sub(r"^https?://(www\.)?", "", (u or "").lower()).split("/")[0]  # noqa: E731
    ids = lambda u: set(re.findall(r"[A-Za-z0-9_*-]{16,}", (u or "").partition("?")[2]))  # noqa: E731  (the query only)
    path = lambda u: re.sub(r"^https?://[^/]+", "", (u or "").lower()).partition("?")[0]  # noqa: E731
    return bool(a and b) and host(a) == host(b) and path(a) == path(b) and bool(ids(a) & ids(b))


def reason(r: dict) -> str:
    """Why the audit couldn't settle a hospital, in a few broad groups."""
    if r["audit"] not in NOT_AUTOMATIC:
        return "settled automatically"
    d = (r.get("detail", "") + " " + r.get("file_verdict", "")).lower()
    if r["audit"] == ah.NO_FILE and not r.get("requests", "0").strip("0"):
        return "no website known"
    if "tls" in d or "certificate" in d or "sslerror" in d:
        return "security certificate"
    if "zip:" in d or "end of the json" in d:
        return "file can't be read in part"
    if "file link refused" in d:
        return "file link refuses crawlers"
    if "refused the crawler" in d or "blocks automated" in d or "refused automated" in d:
        return "website refuses crawlers"
    if any(w in d for w in ("timed out", "skipped:", "connection failed", "too slow", "did not answer")):
        return "site too slow or not answering"
    if r["audit"] == ah.NO_FILE:
        return "no file found"
    return "other"


def window_word(dec: dict | None, skipped: bool) -> str:
    if dec:
        if dec.get("website_decision") == "unsure":
            return "unsure"
        return {"readable": "readable file", "not_readable": "file not readable", "other_hospital":
                "another hospital's file", "none": "no file"}.get(dec.get("file_check", ""), dec.get("file_check") or "saved")
    return "skipped" if skipped else ""


def verify(r: dict, dec: dict | None) -> str:
    """Whether a window decision confirms the audit's result."""
    if r["audit"] in NOT_AUTOMATIC:
        return "not verifiable"
    if not dec:
        return ""
    if dec.get("website_decision") == "unsure":
        return "window unsure"
    fc, pf, hub = dec.get("file_check", ""), dec.get("price_file", ""), r.get("hub_file", "")
    good = fc == "readable"
    same_hub = same(pf, hub)
    if r["audit"] == ah.CONFIRMED and good and pf and not same_hub:
        return "another readable file"           # both may be fine: the window used a different file
    ok = {
        ah.CONFIRMED: good,
        ah.OUT_OF_DATE: good and (same(pf, r.get("file_checked", "")) or not pf),
        ah.FOUND_OTHER: good and not same_hub,
        ah.PROBLEM: not (good and same_hub),
    }.get(r["audit"])
    if ok is None:
        return ""
    return "verified" if ok else "contradicted"


def settled_by(r: dict, dec: dict | None, skipped: bool) -> str:
    if r["audit"] not in NOT_AUTOMATIC:
        return "automatic"
    method = ar.method_of(dec) if dec else ""
    window_done = dec and dec.get("website_decision") != "unsure" and method in (ar.SEMI, ar.BOTH)
    if window_done:
        return "semi-automatic"
    if dec and method == ar.HAND and dec.get("website_decision") != "unsure":
        return "manual only"
    return "manual only (waiting)" if skipped or dec else "not yet"


def build(audit: list[dict], decisions: dict[str, dict], skips: set[str], hand: dict[str, str] = None) -> list[dict]:
    """hand: CCN -> what a hand check (spot check, website check) said about the audit."""
    out, hand = [], hand or {}
    for r in audit:
        c = r["ccn"].zfill(6)
        dec = decisions.get(c)
        sk = c in skips and not dec
        method = ar.method_of(dec) if dec else ("semi-automatic (skipped)" if sk else "")
        if c in hand:
            method = ar.merged_method(method if method in (ar.SEMI, ar.HAND, ar.BOTH) else "", ar.HAND) \
                if method != "semi-automatic (skipped)" else ar.BOTH
        out.append({"ccn": c, "batch": "", "name": r["name"], "state": r["state"], "hub_status": r.get("hub_status", ""),
                    "audit": r["audit"], "detail": r.get("detail", "")[:200], "why_not_automatic": reason(r),
                    "window": window_word(dec, sk), "window_file": (dec or {}).get("price_file", ""),
                    "window_note": (dec or {}).get("notes", "")[:200], "findings": (dec or {}).get("findings", ""),
                    "new_name": (dec or {}).get("new_name", ""), "source": (dec or {}).get("source", ""),
                    "hand_check": hand.get(c, ""),
                    "checked_by": method,
                    "verification": verify(r, dec), "settled_by": settled_by(r, dec, sk),
                    "see_on_site": ah.SITE + c})
    return out


def table(rows: list[dict], row_key: str, col_key: str, title: str, cols: list[str] | None = None) -> str:
    counts = defaultdict(Counter)
    for r in rows:
        counts[r[row_key]][r[col_key] or "(none)"] += 1
    cols = cols or sorted({c for v in counts.values() for c in v})
    lines = [f"## {title}", "", "| " + " | ".join([row_key.replace("_", " ")] + cols + ["total"]) + " |",
             "| --- |" + " ---: |" * (len(cols) + 1)]
    for k in sorted(counts, key=lambda k: -sum(counts[k].values())):
        lines.append("| " + " | ".join([k] + [str(counts[k][c]) for c in cols] + [str(sum(counts[k].values()))]) + " |")
    return "\n".join(lines) + "\n"


def findings_table(rows: list[dict]) -> str:
    """How often each finding was marked, by the audit's result."""
    split = [dict(r, finding=f.strip()) for r in rows for f in r.get("findings", "").split(";") if f.strip()]
    if not split:
        return "## Findings marked\n\nNone yet.\n"
    return table(split, "finding", "audit", "Findings marked, by the audit's result")


def five(xs: list[float]) -> str:
    import statistics
    xs = sorted(xs)
    q = statistics.quantiles(xs, n=4, method="inclusive") if len(xs) > 1 else [xs[0]] * 3
    return f"{xs[0]:.1f} | {q[0]:.1f} | {q[1]:.1f} | {q[2]:.1f} | {xs[-1]:.1f} | {sum(xs) / len(xs):.1f}"


def timing_section(rows: list[dict], timings: list[dict]) -> str:
    """Minutes per hospital in the window (all visits added up), and what the rest would take."""
    if not timings:
        return "## Time in the review window\n\nNo timed hospitals yet (timing started with the batches update).\n"
    per = defaultdict(lambda: defaultdict(float))
    for t in timings:
        for k in ("minutes", "minutes_active", "minutes_finding", "minutes_entering", "minutes_machine"):
            try:
                per[t["ccn"].zfill(6)][k] += float(t.get(k) or 0)
            except ValueError:
                pass
    why = {r["ccn"]: r["why_not_automatic"] for r in rows}
    lines = ["## Time in the review window", "",
             f"{len(per)} hospitals timed. Minutes per hospital (all visits to it added up); 'active' leaves out "
             f"time on 'Take a break', 'finding' is from opening the hospital to reaching its file, 'entering' from "
             f"the file to saving.", "",
             "| Measure | Min | Q1 | Median | Q3 | Max | Mean |", "| --- | ---: | ---: | ---: | ---: | ---: | ---: |"]
    for k, label in (("minutes_active", "active"), ("minutes", "in all"), ("minutes_finding", "finding the file"),
                     ("minutes_entering", "entering"), ("minutes_machine", "machine (Take over, Check)")):
        lines.append(f"| {label} | " + five([v[k] for v in per.values()]) + " |")
    groups = defaultdict(list)
    for c, v in per.items():
        groups[why.get(c, "")].append(v["minutes_active"])
    lines += ["", "| Why the audit couldn't settle it | Hospitals | Median active minutes |", "| --- | ---: | ---: |"]
    for g, xs in sorted(groups.items(), key=lambda kv: -len(kv[1])):
        lines.append(f"| {g or '-'} | {len(xs)} | {sorted(xs)[len(xs) // 2]:.1f} |")
    import statistics
    med = statistics.median(v["minutes_active"] for v in per.values())
    left = sum(1 for r in rows if r["settled_by"] == "not yet")
    lines += ["", f"At the median of {med:.1f} active minutes, the {left} hospitals not yet settled would take about "
                  f"{left * med / 60:.0f} hours ({25 * med / 60:.1f} hours per batch of 25)."]
    return "\n".join(lines) + "\n"


def report(rows: list[dict], timings: list[dict] | None = None) -> str:
    seen = [r for r in rows if r["checked_by"]]
    kinds = ["verified", "another readable file", "contradicted", "window unsure"]
    checked = [r for r in seen if r["verification"] in kinds]
    v = Counter(r["verification"] for r in checked)
    head = [f"# Automatic audit against the review window and hand checks ({len(rows)} hospitals)", "",
            f"Checked in the review window or by hand: {len(seen)}. Of those the audit had settled, "
            f"{v['verified']} verified, {v['another readable file']} where the window used another readable file, "
            f"{v['contradicted']} contradicted, {v['window unsure']} unsure in the window.",
            "", "Preliminary: links are compared loosely; look at the 'contradicted' rows in verification.csv.", ""]
    parts = ["\n".join(head),
             table(checked, "audit", "verification", "Does the window confirm the audit? (hospitals the audit settled)",
                   kinds),
             table(rows, "why_not_automatic", "settled_by", "Which stage settles each kind of hospital",
                   ["automatic", "semi-automatic", "manual only", "manual only (waiting)", "not yet"]),
             table([r for r in seen if r["why_not_automatic"] != "settled automatically"], "why_not_automatic",
                   "window", "What the window found, for hospitals the audit couldn't settle"),
             findings_table(rows), timing_section(rows, timings or [])]
    return "\n".join(parts)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--run", default="", help="a named run (default: the main audit in data/review)")
    a = ap.parse_args(argv)
    folder = ah.run_dir(a.run) if a.run else rh.REVIEW_DIR
    with (folder / "audit.csv").open(newline="", encoding="utf-8") as f:
        audit = list(csv.DictReader(f))
    decisions = {}
    if ar.OUT.exists():
        with ar.OUT.open(newline="", encoding="utf-8") as f:
            decisions = {r["ccn"].zfill(6): r for r in csv.DictReader(f)}
    skips = set()
    if ar.SKIPS.exists():
        for line in ar.SKIPS.read_text(encoding="utf-8").splitlines():
            try:
                skips.add(str(json.loads(line).get("ccn", "")).zfill(6))
            except ValueError:
                pass
    hand = {}
    hc = rh.REVIEW_DIR / "hand-checks.csv"
    if hc.exists():
        with hc.open(newline="", encoding="utf-8-sig") as f:
            for r in csv.DictReader(f):
                if not r.get("stage", "").startswith("1 "):       # the window's own rows are in decisions
                    c = r["ccn"].zfill(6)
                    hand[c] = "; ".join(x for x in (hand.get(c, ""), f"{r['stage'][2:]}: {r['result']}") if x)
    rows = build(audit, decisions, skips, hand)
    bpath = folder / "batches.json"
    if bpath.exists():
        where = {c: v["batch"] for c, v in json.loads(bpath.read_text(encoding="utf-8"))["hospitals"].items()}
        for r in rows:
            r["batch"] = where.get(r["ccn"], "")
    with (folder / "verification.csv").open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    tp = ar.OUT.parent / ar.SEMI_DIR.name / "timings.csv"
    timings = list(csv.DictReader(tp.open(newline="", encoding="utf-8"))) if tp.exists() else []
    md = report(rows, timings)
    (folder / "verification.md").write_text(md, encoding="utf-8")
    print(md)
    print(f"-> {folder / 'verification.csv'}\n-> {folder / 'verification.md'}")


if __name__ == "__main__":
    main()

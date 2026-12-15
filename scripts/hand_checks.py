"""Everything checked by hand, in one CSV: the three stages of review, with the notes written at the time.

  1. review window  - hospitals reviewed in the review window (assist_review.py: the first sample, batch
                      tiers, hand-offs), from data/review/assisted-decisions.csv and manual_checks.csv
  2. spot check     - the random sample of each audit finding, from spot-check-answers.csv
  3. website check  - website corrections confirmed before going into domains.csv, from website-decisions.csv

    python scripts/hand_checks.py --spot ~/Downloads/spot-check-answers.csv --websites ~/Downloads/website-decisions.csv

Writes data/review/hand-checks.csv: one row per hospital per stage, with the audit's result beside it
and a link to the hospital on the site. Nothing here was decided by the crawler alone.
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_hospitals as rh  # noqa: E402
from assist_review import method_of  # noqa: E402

COLS = ["stage", "state", "ccn", "name", "what_was_checked", "result", "note", "shared_system_site", "machine_said", "website", "price_page",
        "price_file", "path", "reviewer", "checked_on", "audit_result", "audit_detail", "see_on_site",
        "method", "findings", "new_name", "source"]
SITE = "https://moqri-lab.org/hospitals/?q="
WEBSITE_WORDS = {"current": "kept the Hub's website", "suggested": "confirmed the proposed website",
                 "other": "confirmed another website", "unsure": "not sure"}
SPOT_ASK = {"not-pass-but-found": "Hub doesn't pass it; is the file the audit found a readable CMS file for it?",
            "pass-but-no-good-file": "Hub passes it; is the Hub's file really not a good file for it?",
            "link-should-change": "Is the file the audit found this hospital's, and better than the Hub's link?",
            "out-of-date": "Is the newest file really over a year old?",
            "names-unclear": "Is the Hub's file another hospital's?",
            "confirmed": "Is the Hub's file a readable CMS file for it, updated within the year?"}
SPOT_WORDS = {"right": "audit right", "wrong": "audit wrong", "unsure": "can't tell", "": "not answered"}


def read(path: Path | None) -> list[dict]:
    if not path or not path.exists():
        return []
    with path.open(newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def trail(raw: str) -> str:
    try:
        steps = json.loads(raw or "[]")
    except ValueError:
        return ""
    return " > ".join((s.get("text") or s.get("kind") or "").strip()[:40] for s in steps if s)


SHARED = "shared health-system website"


def split_note(note: str) -> tuple[str, str, str]:
    """(the reviewer's own words, 'yes' if marked as a shared system site, what the machine said).
    The review window adds 'shared health-system website' itself, and a note copied from the panel can
    carry its 'Machine says ...' line; neither is the reviewer's own note."""
    note = (note or "").replace("\u00c2\u00b7", "\u00b7")      # a middle dot read with the wrong encoding
    shared, said, mine = "", [], []
    for part in [p.strip() for p in note.replace("\n", ";").split(";")]:
        if not part:
            continue
        if part.lower() == SHARED:
            shared = "yes"
        elif part.lower().startswith("machine says"):
            said.append(part[len("machine says"):].strip(" :"))
        else:
            mine.append(part)
    return "; ".join(mine), shared, "; ".join(said)


def collect(assisted: list[dict], checks: list[dict], spot: list[dict], sites: list[dict], audit: dict[str, dict],
            spot_date: str = "", sites_date: str = "") -> list[dict]:
    out = []

    def add(stage, ccn, name, **kw):
        ccn = (ccn or "").strip().zfill(6)
        a = audit.get(ccn, {})
        kw["note"], shared, said = split_note(kw.get("note", ""))
        kw["shared_system_site"] = shared
        kw["machine_said"] = "; ".join(x for x in (said, kw.pop("machine_said", "")) if x)
        out.append(dict({k: "" for k in COLS}, stage=stage, ccn=ccn, name=name or a.get("name", ""),
                        state=a.get("state", ""), audit_result=a.get("audit", ""), audit_detail=a.get("detail", ""),
                        see_on_site=SITE + ccn, **kw))

    seen = set()
    for d in assisted:
        seen.add(d["ccn"].zfill(6))
        add("1 review window", d["ccn"], d.get("name"), what_was_checked="the hospital's website, price page and file",
            result=f"website: {WEBSITE_WORDS.get(d.get('website_decision', ''), d.get('website_decision', ''))}; "
                   f"file: {d.get('file_check') or '-'}",
            note=d.get("notes", ""), website=d.get("website", ""), price_page=d.get("price_page", ""),
            price_file=d.get("price_file", ""), path=trail(d.get("path", "")), reviewer=d.get("reviewer", ""),
            machine_said=d.get("machine_said", ""),
            checked_on=d.get("reviewed_on", ""), method=method_of(d), findings=d.get("findings", ""),
            new_name=d.get("new_name", ""), source=d.get("source", ""))
    site_ccns = {s["ccn"].zfill(6) for s in sites}
    for d in checks:   # decisions made elsewhere (the review page, a typed hand-off), not already listed
        if d["ccn"].zfill(6) in seen or d["ccn"].zfill(6) in site_ccns:
            continue
        add("1 review window", d["ccn"], d.get("name"), what_was_checked="the hospital's website and file",
            result=f"website: {WEBSITE_WORDS.get(d.get('website_decision', ''), d.get('website_decision', ''))}; "
                   f"file: {d.get('file_check') or '-'}",
            note=d.get("notes", ""), website=d.get("website", ""), reviewer=d.get("reviewer", ""),
            checked_on=d.get("reviewed_on", ""))
    for d in spot:
        add("2 spot check", d["ccn"], d.get("name"), what_was_checked=SPOT_ASK.get(d.get("bucket", ""), d.get("bucket", "")),
            result=SPOT_WORDS.get(d.get("answer") or "", d.get("answer", "")), note=d.get("note", ""),
            checked_on=spot_date, method="by hand")
    for d in sites:
        add("3 website check", d["ccn"], d.get("name"),
            what_was_checked="the proposed website's cms-hpt.txt lists the hospital, and its price file",
            result=WEBSITE_WORDS.get(d.get("website_decision", ""), d.get("website_decision", "")),
            note=d.get("notes", ""), website=d.get("website", ""), reviewer=d.get("reviewer", ""),
            checked_on=d.get("reviewed_on") or sites_date, method="by hand")
    return sorted(out, key=lambda r: (r["stage"], r["state"], r["name"]))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--spot", type=Path, help="spot-check answers exported from spot-check.html")
    ap.add_argument("--websites", type=Path, help="decisions exported from website-check.html")
    a = ap.parse_args(argv)
    review = rh.REVIEW_DIR
    audit = {r["ccn"]: r for r in read(review / "audit.csv")}
    spot = a.spot.expanduser() if a.spot else None
    sites = a.websites.expanduser() if a.websites else None
    when = lambda p: dt.date.fromtimestamp(p.stat().st_mtime).isoformat() if p and p.exists() else ""  # noqa: E731
    rows = collect(read(review / "assisted-decisions.csv"), read(review / "manual_checks.csv"), read(spot), read(sites),
                   audit, when(spot), when(sites))
    out = review / "hand-checks.csv"
    with out.open("w", newline="", encoding="utf-8-sig") as f:    # the mark lets Excel read it as UTF-8
        w = csv.DictWriter(f, fieldnames=COLS)
        w.writeheader()
        w.writerows(rows)
    from collections import Counter
    for stage, n in sorted(Counter(r["stage"] for r in rows).items()):
        print(f"  {n:4}  {stage}")
    for p, what in ((spot, "--spot"), (sites, "--websites")):
        if p and not p.exists():
            print(f"  (not found: {p}; check the file name given to {what})")
    print(f"{len(rows)} hand checks -> {out}")


if __name__ == "__main__":
    main()

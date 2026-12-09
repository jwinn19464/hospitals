"""Turn decisions exported from data/review/review.html into registry changes.

For each hospital a reviewer confirmed:
- website "suggested" or "other": its row in data/registry/domains.csv is set to that website
  (source "manual", with the reviewer and date in the note). The next crawl verifies it, as for
  any other row.
- website "current" or "unsure": domains.csv is left alone.
- every decision, including the reviewer's check of the price file, is kept in
  data/review/manual_checks.csv (one row per hospital, the latest decision wins), so a second
  reviewer can see it and the site can use it later.

Usage: python scripts/apply_review.py review-decisions.csv [--dry-run]
"""

from __future__ import annotations

import argparse
import csv
import io
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from hpthub.registry import REG_DIR, ROOT  # noqa: E402

DOMAINS = REG_DIR / "domains.csv"
CHECKS = ROOT / "data" / "review" / "manual_checks.csv"
CHECK_COLS = ["ccn", "name", "website_decision", "website", "file_check", "notes", "reviewer", "reviewed_on"]
DOMAIN_RE = re.compile(r"^(?=.{4,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,24}$")


def _row(ccn: str, domain: str, d: dict) -> str:
    # Same style as the registry's other manual rows: the evidence, then when it was checked.
    note = (d.get("notes") or "hospital website, confirmed by hand").strip().rstrip(".")
    note += f" (checked {d.get('reviewed_on')})" if d.get("reviewed_on") else ""
    buf = io.StringIO()
    csv.writer(buf, lineterminator="").writerow([ccn, domain, "manual", note.replace("\n", " ")])
    return buf.getvalue()


def apply(decisions: list[dict], domains_path: Path = DOMAINS, checks_path: Path = CHECKS,
          dry_run: bool = False) -> tuple[list[str], list[str]]:
    """(changes made, problems skipped)."""
    changes, problems = [], []
    raw = domains_path.read_bytes()
    nl = b"\r\n" if b"\r\n" in raw else b"\n"
    lines = raw.decode("utf-8").split(nl.decode())
    if lines and lines[-1] == "":
        lines.pop()
    index = {ln.split(",", 1)[0]: i for i, ln in enumerate(lines) if i}
    for d in decisions:
        ccn = (d.get("ccn") or "").strip().zfill(6)
        if not re.fullmatch(r"[0-9A-Z]{6}", ccn):
            problems.append(f"bad CCN {d.get('ccn')!r}")
            continue
        if d.get("website_decision") not in ("suggested", "other"):
            continue
        dom = (d.get("website") or "").strip().lower().removeprefix("www.")
        if not DOMAIN_RE.match(dom):
            problems.append(f"{ccn}: {dom!r} is not a website address")
            continue
        new = _row(ccn, dom, d)
        if ccn in index:
            old = lines[index[ccn]]
            if old.split(",")[1].split() == [dom]:
                continue
            lines[index[ccn]] = new
            changes.append(f"{ccn}: {old.split(',')[1]} -> {dom}")
        else:
            index[ccn] = len(lines)
            lines.append(new)
            changes.append(f"{ccn}: added {dom}")
    if not dry_run:
        domains_path.write_bytes(nl.join(s.encode("utf-8") for s in lines) + nl)
        old = {}
        if checks_path.exists():
            with checks_path.open(newline="", encoding="utf-8") as f:
                old = {r["ccn"]: r for r in csv.DictReader(f)}
        for d in decisions:
            if d.get("ccn"):
                old[d["ccn"].strip().zfill(6)] = {k: d.get(k, "") for k in CHECK_COLS} | {"ccn": d["ccn"].strip().zfill(6)}
        checks_path.parent.mkdir(parents=True, exist_ok=True)
        with checks_path.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=CHECK_COLS)
            w.writeheader()
            w.writerows(sorted(old.values(), key=lambda r: r["ccn"]))
    return changes, problems


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("decisions")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--domains", type=Path, default=DOMAINS,
                    help="the domains.csv to change, e.g. in a separate checkout used only for a pull request")
    a = ap.parse_args(argv)
    with open(a.decisions, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    changes, problems = apply(rows, domains_path=a.domains.expanduser(), dry_run=a.dry_run)
    for c in changes:
        print(c)
    for p in problems:
        print("skipped:", p, file=sys.stderr)
    print(f"{len(changes)} website change(s){' (dry run, nothing written)' if a.dry_run else ''}; "
          f"{len(rows)} decision(s) recorded in {CHECKS.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

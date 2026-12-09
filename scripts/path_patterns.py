"""Patterns in where hospitals put their price files, from the paths reviewers recorded.

assist_review.py records, for each hospital saved, the straight path from the hospital's own site
to its price file: each link clicked, its words, and where it sat (header, menu, footer, page).
Going back removes the steps after, so a path has no detours. This script reads those paths
(data/review/paths.jsonl) and reports:

  - how many clicks it takes from the hospital's site to the file
  - where the first link on the way sat (header, menu, footer, page)
  - the link words used at each step, and the most common whole trails
  - how often the price page or the file is on another site (a parent system, a vendor)
  - which sites host the files
  - how often the site's search box or going back was needed
  - words that led to prices which the crawler does not yet weigh (to add to its LEAD_WORDS)

It writes data/review/path-patterns.md. With a few dozen paths the counts start to say where
to look first; scripts/review_hospitals.py can then be tuned to look there.

Usage: python scripts/path_patterns.py [paths.jsonl]
"""

from __future__ import annotations

import collections
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_hospitals as rh  # noqa: E402

PATHS = rh.REVIEW_DIR / "paths.jsonl"
OUT = rh.REVIEW_DIR / "path-patterns.md"


def words(t: str) -> str:
    t = re.sub(r"[^\w&/ ]+", " ", (t or "").lower())
    return " ".join(t.split())[:50]


def load(path: Path) -> list[dict]:
    """The latest path for each hospital (a hospital saved twice keeps its last path)."""
    out = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                out[r["ccn"]] = r
    return list(out.values())


def analyse(recs: list[dict]) -> dict:
    a = collections.defaultdict(collections.Counter)
    for r in recs:
        steps = list(r["steps"])
        if r.get("file") and not any(x["kind"] == "file" for x in steps):
            # Saved before confirmed-but-not-clicked files were recorded: the file was there all the same.
            steps.append({"url": r["file"], "host": "", "kind": "file", "via_text": "", "via_where": "",
                          "by": "you (confirmed, not clicked)"})
        site = [x for x in steps if x["kind"] != "search engine"]
        clicks = [x for x in site[1:] if x["kind"] in ("page", "file", "site search")]
        has_file = any(x["kind"] == "file" for x in steps)
        a["outcome"]["file reached" if has_file else "no file reached"] += 1
        if not site:
            continue
        home = site[0]["host"]
        a["clicks to file"][len(clicks) if has_file else "no file"] += 1
        if clicks:
            a["first link sat in"][clicks[0].get("via_where") or "unknown"] += 1
        trail = []
        for n, x in enumerate(clicks, 1):
            w = "site search: " + x["search_words"] if x["kind"] == "site search" else words(x.get("via_text")) or "(no link text)"
            if x["kind"] == "file":
                w = "FILE"
            else:
                a[f"words at step {n}"][w] += 1
                if not rh.lead_score(x["url"], x.get("via_text", "")) and not rh.STRONG_PRICE.search(x.get("via_text", "")):
                    a["words the crawler does not weigh yet"][w] += 1
            trail.append(w)
        if trail:
            a["whole trails"][" > ".join(trail)] += 1
        pages = [x for x in clicks if x["kind"] == "page"]
        if pages and pages[-1]["host"] != home and not pages[-1]["host"].endswith("." + home):
            a["price page on another site"][pages[-1]["host"]] += 1
        f = next((x for x in reversed(steps) if x["kind"] == "file"), None)
        if f and not f["host"]:
            f = dict(f, host=(rh.up.urlparse(f["url"]).hostname or "").lower().removeprefix("www."))
        if f:
            a["file hosted on"]["the hospital's own site" if f["host"] in (home, "") or f["host"].endswith("." + home)
                                else f["host"]] += 1
        a["help needed"]["used a web search first"] += bool(r.get("searched"))
        a["help needed"]["used the site's search box"] += any(x["kind"] == "site search" for x in steps)
        a["help needed"]["went back at least once"] += bool(r.get("backtracks"))
        took = any(x.get("by") == "machine" for x in steps)
        a["help needed"]["machine took over"] += took
        if took:
            fs = next((x for x in reversed(steps) if x["kind"] == "file"), None)
            a["after Take over"]["machine reached the file itself" if fs and fs.get("by") == "machine" else
                                 "you finished it" if fs else "no file reached"] += 1
        a["help needed"]["site blocked the review window (path typed)"] += any(x.get("by") == "you (typed)" for x in steps)
        a["help needed"]["file already found, only confirmed"] += any("not clicked" in (x.get("by") or "") for x in steps)
        a["shared system site"]["yes" if r.get("shared") else "no"] += 1
    return a


def report(recs: list[dict], a: dict) -> str:
    lines = ["# Where hospitals put their price files", "",
             f"From {len(recs)} hospital path(s) recorded by reviewers (latest per hospital).", ""]
    order = ["outcome", "clicks to file", "first link sat in"] + sorted(k for k in a if k.startswith("words at step")) + \
            ["whole trails", "price page on another site", "file hosted on", "help needed", "after Take over", "shared system site",
             "words the crawler does not weigh yet"]
    for k in order:
        if k not in a or not a[k]:
            continue
        lines += [f"## {k[0].upper() + k[1:]}", ""]
        for v, n in sorted(a[k].items(), key=lambda kv: (-kv[1], str(kv[0])))[:15]:
            lines.append(f"- {v}: {n}")
        lines.append("")
    if len(recs) < 20:
        lines += ["_Fewer than 20 paths: treat these counts as hints, not patterns._", ""]
    return "\n".join(lines)


def main(argv=None):
    path = Path(argv[0]) if argv else PATHS
    recs = load(path)
    if not recs:
        print(f"No paths in {path}. Record some with scripts/assist_review.py (each Save adds one).")
        return
    text = report(recs, analyse(recs))
    OUT.write_text(text, encoding="utf-8")
    print(text)
    print(f"\n-> {OUT}")


if __name__ == "__main__":
    main(sys.argv[1:])

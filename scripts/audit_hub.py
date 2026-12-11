"""Audit every hospital on the Hub, the approved ones too, and say where the audit and the Hub disagree.

For each hospital:

1. If the Hub lists a price file, read its first 64 KB (never the whole file) and check it the way
   review_hospitals.py does: CMS template or not, which hospital and address it names, how old it is,
   and whether the EIN in its name is this hospital's.
2. If the Hub lists no file, or the file it lists has a problem (another hospital's, not the CMS
   template, out of date, gone), run the full website review to look for this hospital's own file.
   With --deep, run the full review for every hospital.
3. Compare with the Hub's own status (txt_check) and write one row to data/review/audit.csv.

The run can be stopped with Ctrl+C at any time: every finished hospital is already saved, and the next
run picks up where this one stopped (--redo checks everything again).

    python scripts/audit_hub.py --limit 20          # try it on 20 hospitals first
    python scripts/audit_hub.py                     # every hospital not exempt (several hours; resumable)
    python scripts/audit_hub.py --state GA --deep   # one state, full website review for each
    python scripts/audit_hub.py --summary           # counts and disagreements so far, no crawling
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import re
import sys
import threading
import time
from collections import Counter
from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_hospitals as rh  # noqa: E402
import spot_check  # noqa: E402
import website_check  # noqa: E402

AUDIT_COLS = ["ccn", "npi", "name", "city", "state", "facility_type", "hub_status", "hub_reason", "hub_website",
              "hub_file", "hub_file_updated", "audit", "agrees", "detail", "file_checked", "file_verdict",
              "file_hospital_name", "file_address", "file_last_updated_on", "file_ein", "file_npis", "website_found",
              "website_verdict", "price_page", "seconds", "file_seconds", "requests", "sites_contacted",
              "most_requests_one_site", "seconds_waiting", "slowest_request_seconds", "slowest_request_site",
              "timeouts", "cut_off", "skipped_dead_site", "time_note", "next_stage", "checked_at"]

# Audit outcomes, best first.
CONFIRMED = "confirmed"                    # a readable CMS file that names this hospital
FOUND_OTHER = "found a different file"     # the Hub's file had a problem; the review found a good one
OUT_OF_DATE = "out of date"                # readable, names this hospital, but last updated over a year ago
PROBLEM = "file has a problem"             # readable or not, it is not a good file for this hospital
NO_FILE = "no file found"
BLOCKED = "couldn't check"                 # refused, unreachable, or a zip we could not look inside
DEFERRED = "deferred"                      # took longer than --time-limit; a placeholder, finished by --deferred
EXEMPT = "exempt"


RUN_DIR: Path | None = None    # set by --run NAME: a separate run in data/review/runs/NAME/


def run_dir(name: str) -> Path:
    return rh.REVIEW_DIR / "runs" / name


def audit_path() -> Path:
    return (RUN_DIR / "audit.csv") if RUN_DIR else rh.REVIEW_DIR / "audit.csv"


def is_exempt(r: dict) -> bool:
    """Exempt as the site shows it: federal and tribal hospitals, and the "possibly exempt" state
    psychiatric hospitals (assets/js/model.js treats both as Exempt; see #18)."""
    return r.get("hpt_exempt") == "True" or (r.get("exempt_note") or "").startswith("possibly")


def all_hospitals(ccns=None, state: str = "", include_exempt: bool = False) -> list[dict]:
    seen, out = set(), []
    with rh.CATALOG.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["ccn"] in seen:
                continue
            seen.add(r["ccn"])
            if ccns and r["ccn"] not in ccns:
                continue
            if state and r["state"].upper() != state.upper():
                continue
            if not ccns and not include_exempt and is_exempt(r):
                continue
            out.append(r)
    return out


def plain(msg: str) -> str:
    """Python's long connection errors in a few words, with the host."""
    host = re.search(r"host='([^']+)'", msg)
    at = f" ({host.group(1)})" if host else ""
    for pat, words in ((r"SSLError|CERTIFICATE|certificate", "TLS certificate error"),
                       (r"Timeout|timed out", "timed out"),
                       (r"NameResolution|getaddrinfo|Name or service", "website address does not resolve"),
                       (r"ConnectionError|Connection refused|Max retries", "connection failed")):
        if re.search(pat, msg):
            return f"couldn't check: {words}{at}"
    return msg[:160]


def file_problem(f: dict) -> str:
    """'' when the file is a readable CMS file naming this hospital and up to date, else the problem in words."""
    v = rh.file_verdict(f)
    if v.startswith("couldn't check"):
        return plain(v)
    if not f.get("ok"):
        return v
    if f.get("names_hospital") == "no":
        return v
    if f.get("names_hospital") != "yes":
        return "readable, but the file does not clearly name this hospital: " + (f.get("hospital_name") or "no name")[:80]
    if f.get("age") is not None and f["age"] > rh.STALE_DAYS:
        return f"readable, but last updated {f['age']} days ago ({f.get('last_updated_on')})"
    if any(n.startswith("EIN ") for n in f.get("notes", [])):
        return "readable, but " + next(n for n in f["notes"] if n.startswith("EIN "))
    return ""


def compare(hub_status: str, audit: str) -> str:
    """'yes' when the audit agrees with the Hub's status, 'no' when it does not, '' when it can't say."""
    if audit in (BLOCKED, EXEMPT, DEFERRED):
        return ""
    good = audit in (CONFIRMED, FOUND_OTHER, OUT_OF_DATE)   # a readable file for this hospital exists
    if hub_status == "pass":
        return "yes" if good else "no"
    if hub_status in ("fail", "unknown", "blocked"):
        return "no" if good else "yes"
    return ""


def audit_one(pol, h: dict, leads: list[str], eins: set[str], deep: bool = False, time_limit: float = 0) -> dict:
    """The audit of one hospital, timed: how long it took, how many requests went to how many sites.
    With a time_limit (seconds of work, not counting turns waited for a busy site), a hospital that
    runs over is left as a 'deferred' placeholder row, to be finished later with --deferred."""
    stats = {"requests": 0, "by_host": {}, "waited": 0.0, "file": None}
    rh._current.stats, t0 = stats, time.monotonic()
    rh._current.deadline = [t0 + time_limit] if time_limit else None
    try:
        row = _audit_one(pol, h, leads, eins, deep, stats)
    except rh.OverTime:
        row = finish({"ccn": h["ccn"], "npi": h.get("npis", "") or h.get("npi", ""), "name": h["name"],
                      "city": h["city"], "state": h["state"], "facility_type": h.get("facility_type", ""),
                      "hub_status": h.get("txt_check", ""), "hub_reason": h.get("txt_check_reason", ""),
                      "hub_website": h.get("hpt_txt_domain", ""), "hub_file": h.get("mrf_url", ""),
                      "hub_file_updated": h.get("mrf_last_updated_on", ""), "audit": DEFERRED,
                      "detail": f"left for later: still working after {time_limit:g} s; finish it with --deferred"})
    finally:
        rh._current.stats = None
        rh._current.deadline = None
    total = time.monotonic() - t0
    row.update(seconds=f"{total:.1f}", requests=stats["requests"], sites_contacted=len(stats["by_host"]),
               most_requests_one_site=max(stats["by_host"].values(), default=0), seconds_waiting=f"{stats['waited']:.1f}",
               file_seconds="" if stats["file"] is None else f"{stats['file']:.1f}",
               slowest_request_seconds=f"{stats.get('slowest', 0):.1f}", slowest_request_site=stats.get("slowest_site", ""),
               timeouts=stats.get("timeout", 0), cut_off=stats.get("cut_off", 0),
               skipped_dead_site=stats.get("skipped", 0), time_note=time_note(stats, total))
    return row


def time_note(stats: dict, total: float) -> str:
    """Where a slow hospital's time went, in words. Blank for a quick one (under 10 s)."""
    if total < 10:
        return ""
    slow, site = stats.get("slowest", 0), stats.get("slowest_site", "")
    if stats.get("cut_off"):
        return (f"{site} kept sending very slowly: {stats['cut_off']} request(s) cut off at "
                f"{rh.MAX_REQUEST_SECONDS:g} s")
    if stats.get("timeout"):
        return f"a site didn't answer: {stats['timeout']} request(s) waited for a timeout (slowest {slow:.0f} s, {site})"
    if stats.get("skipped"):
        return f"{stats['skipped']} request(s) skipped: the site had stopped answering earlier in the run"
    if slow > total / 2:
        return f"one slow request took most of the time ({slow:.0f} s of {total:.0f} s, {site})"
    if stats["waited"] > total / 2:
        return f"mostly waiting its turn for a busy site shared with other hospitals ({stats['waited']:.0f} s)"
    return f"many requests ({stats['requests']}) across {len(stats['by_host'])} site(s)"


def _audit_one(pol, h: dict, leads: list[str], eins: set[str], deep: bool, stats: dict) -> dict:
    hub_file = h.get("mrf_url", "")
    row = {"ccn": h["ccn"], "npi": h.get("npis", "") or h.get("npi", ""), "name": h["name"], "city": h["city"], "state": h["state"],
           "facility_type": h.get("facility_type", ""), "hub_status": h.get("txt_check", ""),
           "hub_reason": h.get("txt_check_reason", ""), "hub_website": h.get("hpt_txt_domain", ""),
           "hub_file": hub_file, "hub_file_updated": h.get("mrf_last_updated_on", "")}
    if is_exempt(h):
        row.update(audit=EXEMPT, detail=h.get("exempt_note", ""))
        return finish(row)
    f, problem = {}, "the Hub lists no price file"
    if hub_file:
        t1 = time.monotonic()
        f = rh.check_file(pol, hub_file, h, eins)
        stats["file"] = time.monotonic() - t1
        problem = file_problem(f)
        row.update(file_checked=hub_file, file_verdict=rh.file_verdict(f), file_hospital_name=f.get("hospital_name", ""),
                   file_address=f.get("address", ""), file_last_updated_on=f.get("last_updated_on", ""),
                   file_ein=f.get("ein", ""), file_npis=f.get("npis", ""))
        if not problem and not deep:
            row.update(audit=CONFIRMED, detail="the Hub's file is readable and names this hospital")
            return finish(row)
        if problem.startswith("couldn't check") and not deep:   # refused or unreachable: no verdict
            row.update(audit=BLOCKED, detail=problem)
            return finish(row)
    r = rh.review(pol, h, leads, eins)
    row.update(website_found=r.get("best_website", ""), website_verdict=r.get("auto_verdict", ""),
               price_page=r.get("price_page", ""))
    age = r.get("file_age_days")
    fresh = age in ("", None) or int(age) <= rh.STALE_DAYS
    same = same_file(r.get("price_file", ""), hub_file)
    found_ok = (r.get("machine_readable", "").startswith("yes") and r.get("file_names_hospital") == "yes"
                and fresh and not same)
    if hub_file and not problem:
        row.update(audit=CONFIRMED, detail="the Hub's file is readable and names this hospital"
                   + (f"; the website review found {r['price_file']}" if r.get("price_file") not in ("", hub_file) else ""))
    elif found_ok:
        row.update(audit=FOUND_OTHER, detail=f"{problem}; the website review found {r['price_file']}",
                   file_checked=r["price_file"], file_verdict=r["machine_readable"],
                   file_hospital_name=r.get("file_hospital_name", ""), file_address=r.get("file_address", ""),
                   file_last_updated_on=r.get("file_last_updated_on", ""), file_ein=r.get("file_ein", ""))
    elif hub_file and problem.startswith("readable, but last updated"):
        row.update(audit=OUT_OF_DATE, detail=problem + ("; the website review found no newer file" if not
                   r.get("price_file") or same else f"; the website review found {r['price_file']} ({r['machine_readable']})"))
    elif r.get("blocked") and not r.get("price_file"):
        row.update(audit=BLOCKED, detail=f"{problem}; website refused the crawler: {r['blocked']}"[:300])
    elif problem.startswith("couldn't check"):
        extra = f"; the website review found {r['price_file']} ({r['machine_readable']})" if r.get("price_file") else ""
        row.update(audit=BLOCKED, detail=(problem + extra)[:300])
    elif hub_file or r.get("price_file"):
        extra = f"; the website review found {r['price_file']} ({r['machine_readable']})" \
            if r.get("price_file") and r["price_file"] != hub_file else ""
        row.update(audit=PROBLEM, detail=(problem + extra)[:300])
    else:
        row.update(audit=NO_FILE, detail=f"{problem}; the website review found none ({r.get('auto_verdict', '')})")
    return finish(row)


def same_file(a: str, b: str) -> bool:
    norm = lambda u: re.sub(r"^https?://(www\.)?", "", u or "").rstrip("/").lower()  # noqa: E731
    return bool(a) and norm(a) == norm(b)


def kind(detail: str) -> str:
    """A problem in general words, without names, dates or links, so alike problems count together."""
    segs = [x.strip() for x in detail.split(";") if x.strip()]
    if not segs:
        return ""
    head = segs[0]
    if head.startswith("the Hub lists no price file"):
        head = "no file on the Hub, " + (segs[1] if len(segs) > 1 else "")
    head = re.sub(r" \(.*", "", head)
    head = re.sub(r"(names another hospital|refused the crawler|review found|clearly name this hospital"
                  r"|differs from the EIN|found none)\b.*", r"\1", head)
    head = re.sub(r"last updated \d+ days ago.*", "last updated over a year ago", head)
    return head[:90]


SEMI, MANUAL, AGAIN = "semi-automatic", "manual", "finish automatically (--deferred)"


def next_stage(row: dict) -> str:
    """What a hospital needs next. The automatic stage settles a hospital when it confirmed a file, found a
    different good one, or found it out of date; everything else goes on to the semi-automatic stage
    (a person opens the right website, the machine takes over in the window). Deferred ones are
    first finished automatically. A file problem goes on too, so a person confirms it."""
    a = row.get("audit", "")
    if a == DEFERRED:
        return AGAIN
    if a in (BLOCKED, NO_FILE, PROBLEM):
        return SEMI
    return ""


def finish(row: dict) -> dict:
    row["next_stage"] = next_stage(row)
    row["agrees"] = compare(row["hub_status"], row["audit"])
    row["checked_at"] = dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    return row


def done_ccns(path: Path) -> set[str]:
    if not path.exists():
        return set()
    with path.open(newline="", encoding="utf-8") as f:
        return {r["ccn"] for r in csv.DictReader(f)}


class Saver:
    """Saves each finished hospital at once, so a stopped run keeps everything it finished. A row being
    redone keeps its old version in the file until the new one is ready: stopping a --deferred or --redo
    run part-way must not lose the hospitals it hadn't finished (it did on 2026-12-11)."""

    def __init__(self, path: Path, redo_ccns: set[str] = frozenset()):
        self.path, self.lock = path, threading.Lock()
        path.parent.mkdir(parents=True, exist_ok=True)
        self.rows: dict[str, dict] = {}
        if path.exists():
            with path.open(newline="", encoding="utf-8") as f:
                for r in csv.DictReader(f):
                    self.rows[r["ccn"]] = r          # a later duplicate wins
        self._write()

    def _write(self) -> None:
        tmp = self.path.with_suffix(".saving")
        with tmp.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=AUDIT_COLS, extrasaction="ignore")
            w.writeheader()
            w.writerows(self.rows.values())
        tmp.replace(self.path)

    def add(self, row: dict) -> None:
        with self.lock:
            replacing = row["ccn"] in self.rows
            self.rows[row["ccn"]] = row
            if replacing:
                self._write()
            else:
                with self.path.open("a", newline="", encoding="utf-8") as f:
                    csv.DictWriter(f, fieldnames=AUDIT_COLS, extrasaction="ignore").writerow(row)


def summary(path: Path) -> str:
    if not path.exists():
        return f"No audit yet ({path})."
    with path.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    lines = [f"# Hub audit: {len(rows)} hospitals checked", "",
             "Rows: the Hub's status. Columns: what the audit found.", ""]
    outcomes = [CONFIRMED, OUT_OF_DATE, FOUND_OTHER, PROBLEM, NO_FILE, BLOCKED, DEFERRED, EXEMPT]
    statuses = sorted({r["hub_status"] or "(none)" for r in rows})
    grid = Counter((r["hub_status"] or "(none)", r["audit"]) for r in rows)
    lines.append("| Hub status | " + " | ".join(outcomes) + " | total |")
    lines.append("| --- |" + " ---: |" * (len(outcomes) + 1))
    for s in statuses:
        cells = [grid[(s, o)] for o in outcomes]
        lines.append(f"| {s} | " + " | ".join(str(c) for c in cells) + f" | {sum(cells)} |")
    nxt = Counter(r.get("next_stage") or next_stage(r) for r in rows)
    lines += ["", f"Next stage: {nxt[SEMI]} for the semi-automatic review window, {nxt[AGAIN]} to finish "
                  f"automatically; {nxt['']} settled. Lists: python scripts/audit_hub.py --stage-lists"]
    deferred = sum(1 for r in rows if r["audit"] == DEFERRED)
    if deferred:
        lines += ["", f"{deferred} hospitals were left for later (deferred: over the time limit). "
                      f"Finish them with: python scripts/audit_hub.py --deferred"]
    agree = Counter(r["agrees"] for r in rows)
    lines += ["", f"Agrees with the Hub: {agree['yes']}. Disagrees: {agree['no']}. Can't say: {agree['']}.", ""]
    for title, which in (("Kinds of file problems", PROBLEM), ("Why some couldn't be checked", BLOCKED)):
        c = Counter(kind(r["detail"]) for r in rows if r["audit"] == which)
        if c:
            lines += ["", f"## {title}", ""] + [f"- {n} × {k}" for k, n in c.most_common(15)]
    sections = [
        ("Hub passes, but no good file for this hospital", lambda r: r["hub_status"] == "pass" and r["agrees"] == "no"),
        ("Hub doesn't pass, but the audit found a readable file for this hospital",
         lambda r: r["hub_status"] != "pass" and r["agrees"] == "no"),
        ("Hub's file link should change (another hospital's, a web page, ...): a good file found elsewhere",
         lambda r: r["audit"] == FOUND_OTHER),
        ("Out of date (last updated over a year ago)", lambda r: r["audit"] == OUT_OF_DATE),
    ]
    for title, test in sections:
        hit = [r for r in rows if test(r)]
        lines += ["", f"## {title}: {len(hit)}", ""]
        lines += [f"- {r['ccn']} {r['name']} ({r['state']}), Hub {r['hub_status'] or '-'}: {r['detail'][:170]}"
                  for r in hit[:25]]
        if len(hit) > 25:
            lines.append(f"- ... and {len(hit) - 25} more in audit.csv")
    return "\n".join(lines) + "\n"


def git_show(ref: str, path: str) -> str:
    import subprocess
    out = subprocess.run(["git", "-C", str(rh.ROOT), "show", f"{ref}:{path}"], capture_output=True, text=True,
                         encoding="utf-8")
    if out.returncode:
        raise SystemExit(f"Could not read {path} at {ref}: {out.stderr.strip()} (run: git fetch origin)")
    return out.stdout


def git_lines(*args: str) -> str:
    import subprocess
    out = subprocess.run(["git", "-C", str(rh.ROOT), *args], capture_output=True, text=True, encoding="utf-8")
    return out.stdout if out.returncode == 0 else ""


FINDINGS = (FOUND_OTHER, PROBLEM, OUT_OF_DATE, NO_FILE)


def still_current(rows: list[dict], now: dict[str, dict], touched: dict[str, list[str]]) -> list[dict]:
    """For each finding, whether the Hub still says what it said when the audit ran.
    now: the Hub's catalog rows today, by CCN. touched: CCN -> upstream commits or website edits that name it."""
    out = []
    for r in rows:
        if not (r["agrees"] == "no" or r["audit"] in FINDINGS):
            continue
        c = now.get(r["ccn"])
        was = (r["hub_status"], r["hub_file"], r["hub_website"])
        if c is None:
            state = "no longer on the Hub"
        else:
            is_ = (c.get("txt_check", ""), c.get("mrf_url", ""), c.get("hpt_txt_domain", ""))
            if is_ == was:
                state = "still current" if not touched.get(r["ccn"]) else "touched upstream, same result: check"
            elif r["audit"] != CONFIRMED and r.get("file_checked") and same_file(is_[1], r["file_checked"]) \
                    and r["audit"] in (FOUND_OTHER,):
                state = "fixed upstream: the Hub now lists the file the audit found"
            elif compare(is_[0], r["audit"]) == "yes" and r["agrees"] == "no":
                state = "fixed upstream: the Hub's status now matches the audit"
            else:
                state = "changed upstream: audit again"
            r = dict(r, now_status=is_[0], now_file=is_[1], now_website=is_[2])
        out.append(dict(r, result=state, upstream="; ".join(touched.get(r["ccn"], []))[:300]))
    return out


def upstream_touches(ref: str) -> tuple[dict[str, dict], dict[str, list[str]]]:
    """The Hub's catalog at `ref`, and which CCNs upstream commits since our fork touched by hand."""
    now = {}
    for c in csv.DictReader(io.StringIO(git_show(ref, "data/catalog.csv"))):
        now.setdefault(c["ccn"], c)
    base = git_lines("merge-base", "HEAD", ref).strip()
    touched: dict[str, list[str]] = {}
    if base:
        for line in git_lines("log", "--format=%h %s", f"{base}..{ref}").splitlines():
            for ccn in re.findall(r"\b(\d{2}[0-9A-Z]\d{3})\b", line):
                touched.setdefault(ccn, []).append(line)
        for path in ("data/registry/domains.csv", "data/registry/system_domains.csv"):
            diff = git_lines("diff", "-U0", f"{base}..{ref}", "--", path)
            for line in diff.splitlines():
                m = re.match(r"^[+-](\d{2}[0-9A-Z]\d{3}),", line)
                if m:
                    touched.setdefault(m.group(1), []).append(f"website on record edited in {path.split('/')[-1]}")
    return now, touched


LIVE_LABEL = {"pass": "Compliant", "fail": "Not compliant"}   # anything else shows as "Not machine readable"
SITE = "https://moqri-lab.org/hospitals/?q="


def live_compare(rows: list[dict], live: dict[str, dict]) -> list[dict]:
    """Each audited hospital beside what the live site shows for it, with a link that opens its row there."""
    out = []
    for r in rows:
        c = live.get(r["ccn"])
        if not c or r["audit"] in (EXEMPT, BLOCKED) or is_exempt(c):
            continue
        label = LIVE_LABEL.get(c.get("txt_check", ""), "Not machine readable")
        good = r["audit"] in (CONFIRMED, FOUND_OTHER, OUT_OF_DATE)
        if label == "Compliant" and not good:
            kind = "site says Compliant; no good file found"
        elif label != "Compliant" and good:
            kind = f"site says {label}; a readable file names the hospital"
        elif label == "Compliant" and r["audit"] == FOUND_OTHER:
            kind = "site says Compliant; its file link should change"
        elif label == "Compliant" and r["audit"] == OUT_OF_DATE:
            kind = "site says Compliant; file over a year old"
        else:
            continue
        out.append({"state": r["state"], "ccn": r["ccn"], "name": r["name"], "finding": kind, "site_shows": label,
                    "site_reason": c.get("txt_check_reason", ""), "site_file": c.get("mrf_url", ""),
                    "audit": r["audit"], "file_found": r.get("file_checked") or r.get("hub_file", ""),
                    "file_names": r.get("file_hospital_name", ""), "file_updated": r.get("file_last_updated_on", ""),
                    "audit_detail": r["detail"], "see_on_site": SITE + r["ccn"], "audited_on": r["checked_at"][:10]})
    return sorted(out, key=lambda x: (x["state"], x["finding"], x["name"]))


def live_report(found: list[dict], ref: str) -> str:
    kinds = Counter(x["finding"] for x in found)
    lines = [f"# Audit findings against the live Hub ({ref})", "",
             f"{len(found)} hospitals where the live site and the audit differ. Each row links to the hospital on the site.", ""]
    lines += [f"- {n} × {k}" for k, n in kinds.most_common()]
    order = [k for k, _ in kinds.most_common()]
    lines += ["", "| State | " + " | ".join(order) + " | Total |", "| --- |" + " ---: |" * (len(order) + 1)]
    for st in sorted({x["state"] for x in found}):
        c = Counter(x["finding"] for x in found if x["state"] == st)
        lines.append(f"| {st} | " + " | ".join(str(c[k]) for k in order) + f" | {sum(c.values())} |")
    for st in sorted({x["state"] for x in found}):
        lines += ["", f"## {st}", ""]
        for x in (x for x in found if x["state"] == st):
            lines.append(f"- [{x['name']}]({x['see_on_site']}) ({x['ccn']}): {x['finding']}. "
                         f"Site: {x['site_reason'][:90] or '-'}. Audit: {x['audit_detail'][:140]}")
    return "\n".join(lines) + "\n"


def timing(rows: list[dict], pause: float) -> str:
    """How fast the audit went, from the timed rows (runs before timing was added have none)."""
    t = [r for r in rows if r.get("seconds")]
    if not t:
        return "No timing yet: rows audited before timing was added have none (re-run with --redo to time them)."
    secs = sorted(float(r["seconds"]) for r in t)
    req = [int(r["requests"]) for r in t]
    most = max(int(r["most_requests_one_site"]) for r in t)
    mid = secs[len(secs) // 2]
    return "\n".join([
        f"# Audit timing: {len(t)} hospitals timed", "",
        f"- Requests to any one website were spaced at least {pause:g} s apart (one at a time per site, shared by all workers).",
        f"- Time per hospital: median {mid:.1f} s, 90% under {secs[int(len(secs) * .9) - 1 if len(secs) > 1 else 0]:.1f} s, longest {secs[-1]:.1f} s.",
        f"- Requests per hospital: median {sorted(req)[len(req) // 2]}, most {max(req)}; total {sum(req):,}.",
        f"- Most requests to one website for one hospital: {most}.",
        f"- Time spent waiting between requests (politeness): {sum(float(r['seconds_waiting']) for r in t) / 60:.0f} min in total.",
    ]) + "\n"


def window_results() -> tuple[dict[str, dict], dict[str, dict]]:
    """Decisions made in the review window, and hospitals skipped there (it couldn't get them done)."""
    dec, skip = {}, {}
    p = rh.REVIEW_DIR / "assisted-decisions.csv"
    if p.exists():
        with p.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                dec[r["ccn"].zfill(6)] = r
    p = rh.REVIEW_DIR / "skips.jsonl"
    if p.exists():
        import json
        for line in p.read_text(encoding="utf-8").splitlines():
            try:
                r = json.loads(line)
            except ValueError:
                continue
            skip[str(r.get("ccn", "")).zfill(6)] = r
    return dec, skip


def rows_for_lists(path: Path) -> list[dict]:
    with path.open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def stage_lists(rows: list[dict], folder: Path) -> tuple[Path, Path]:
    """next-semi-automatic.csv: what the automatic stage couldn't settle and the window hasn't seen yet.
    next-manual.csv: what the window couldn't settle either (skipped there, or saved as unsure), for a
    person to find in their own browser."""
    dec, skip = window_results()
    semi, manual = [], []
    for r in rows:
        stage = r.get("next_stage") or next_stage(r)
        if stage not in (SEMI, AGAIN):
            continue
        c = r["ccn"]
        d = dec.get(c)
        unsure = d is not None and (d.get("website_decision") == "unsure" or d.get("file_check") in ("", "unsure"))
        base = {"ccn": c, "name": r["name"], "state": r["state"], "audit": r["audit"], "why": r["detail"][:200],
                "time_note": r.get("time_note", ""), "hub_website": r.get("hub_website", ""),
                "see_on_site": "https://moqri-lab.org/hospitals/?q=" + c}
        if c in skip or unsure:
            why = "skipped in the review window" if c in skip else "saved as unsure in the review window"
            manual.append(dict(base, window=why, last_page=(skip.get(c) or {}).get("last_page", "")))
        elif d is None:
            semi.append(dict(base, stage=stage))
    out_s, out_m = folder / "next-semi-automatic.csv", folder / "next-manual.csv"
    for path, rows_, extra in ((out_s, semi, ["stage"]), (out_m, manual, ["window", "last_page"])):
        cols = ["ccn", "name", "state", "audit", "why", "time_note", "hub_website", *extra, "see_on_site"]
        with path.open("w", newline="", encoding="utf-8-sig") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(sorted(rows_, key=lambda x: (x["state"], x["name"])))
    return out_s, out_m


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ccn", nargs="*", help="only these CCNs")
    ap.add_argument("--state", default="", help="only one state, e.g. GA")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=16,
                    help="hospitals at a time (default 8); requests to any one website stay 1 s apart whatever this is")
    ap.add_argument("--time-limit", type=float, default=60,
                    help="seconds of work per hospital before it is left as a 'deferred' placeholder (0 = no limit)")
    ap.add_argument("--deferred", action="store_true",
                    help="finish the hospitals left as 'deferred', with no time limit")
    ap.add_argument("--deep", action="store_true", help="run the full website review for every hospital")
    ap.add_argument("--include-exempt", action="store_true",
                    help="also list exempt and possibly exempt hospitals (left out by default, as on the site)")
    ap.add_argument("--redo", action="store_true", help="check again hospitals already in audit.csv")
    ap.add_argument("--outcome", default="", help='with --redo: only hospitals with this audit result, e.g. "out of date"')
    ap.add_argument("--verbose", action="store_true", help="print every step")
    ap.add_argument("--summary", action="store_true", help="only print and save the summary of audit.csv")
    ap.add_argument("--spot-check", action="store_true",
                    help="pick a random sample of each finding for a person to check (spot-check.html)")
    ap.add_argument("--per", type=int, default=10, help="hospitals per finding for --spot-check")
    ap.add_argument("--seed", type=int, default=1, help="a different number gives a different sample")
    ap.add_argument("--spot-score", metavar="ANSWERS_CSV", help="score the answers exported from spot-check.html")
    ap.add_argument("--website-check", action="store_true",
                    help="list the website corrections the audit suggests, for a person to confirm (website-check.html)")
    ap.add_argument("--only-checked", metavar="ANSWERS_CSV",
                    help="with --website-check: only hospitals you marked 'Audit is right' in the spot check")
    ap.add_argument("--live", metavar="REF", nargs="?", const="upstream/prod",
                    help="after 'git fetch upstream': compare with what the live site shows (default upstream/prod)")
    ap.add_argument("--timing", action="store_true", help="how fast the audit went (timed rows only), to audit-timing.md")
    ap.add_argument("--still-current", metavar="REF", nargs="?", const="origin/main",
                    help="after 'git fetch origin': which findings the Hub at REF (default origin/main) still has")
    ap.add_argument("--stage-lists", action="store_true",
                    help="write next-semi-automatic.csv and next-manual.csv: who still needs the window or a person")
    ap.add_argument("--run", metavar="NAME", default="",
                    help="keep this run apart, in data/review/runs/NAME/ (its own audit.csv, summary and so on); "
                         "the other options then read that run")
    a = ap.parse_args(argv)
    global RUN_DIR
    RUN_DIR = None
    if a.run:
        RUN_DIR = run_dir(a.run)
        RUN_DIR.mkdir(parents=True, exist_ok=True)
        print(f"  Run '{a.run}': files in {RUN_DIR}")
    path = audit_path()
    if a.stage_lists:
        with path.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        out_s, out_m = stage_lists(rows, path.parent)
        n_s = sum(1 for _ in out_s.open(encoding="utf-8-sig")) - 1
        n_m = sum(1 for _ in out_m.open(encoding="utf-8-sig")) - 1
        print(f"{n_s} for the semi-automatic stage -> {out_s}\n{n_m} for a person in your own browser -> {out_m}")
        print(f"Start the window on them: python scripts/assist_review.py --from-audit {a.run or 'main'} --reviewer <you>")
        return
    if a.timing:
        with path.open(newline="", encoding="utf-8") as f:
            text = timing(list(csv.DictReader(f)), rh.PAUSE)
        log = rh.REVIEW_DIR / "run-log.csv"
        if log.exists():
            with log.open(newline="", encoding="utf-8") as f:
                mine = [r for r in csv.DictReader(f) if r["tool"] == "audit" and r["run"] == (a.run or "main")]
            if mine:
                text += "\n## Whole runs\n\n| Started | Wall time | Hospitals | Workers | Finished | Sum of hospital times | Speed-up |\n" \
                        "| --- | --- | ---: | ---: | --- | ---: | ---: |\n" + "\n".join(
                            f"| {r['started']} | {r['wall_time']} | {r['hospitals']} | {r['workers']} | {r['finished_ok']} | "
                            f"{rh.fmt_duration(float(r['sum_hospital_seconds'] or 0))} | {r['speedup']} |" for r in mine) + "\n"
        path.with_name("audit-timing.md").write_text(text, encoding="utf-8")
        print(text)
        return
    if a.live:
        if not path.exists():
            print(f"No audit yet ({path}).")
            return
        with path.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        live = {}
        for c in csv.DictReader(io.StringIO(git_show(a.live, "data/catalog.csv"))):
            live.setdefault(c["ccn"], c)
        found = live_compare(rows, live)
        if a.state:
            found = [x for x in found if x["state"] == a.state.upper()]
        out = path.with_name("live-comparison.csv")
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=list(found[0]) if found else ["ccn"])
            w.writeheader()
            w.writerows(found)
        text = live_report(found, a.live)
        path.with_name("live-comparison.md").write_text(text, encoding="utf-8")
        print("\n".join(text.splitlines()[:12]))
        print(f"-> {out}\n-> {path.with_name('live-comparison.md')}")
        return
    if a.website_check:
        if not path.exists():
            print(f"No audit yet ({path}).")
            return
        page, items = website_check.run(path, Path(a.only_checked).expanduser() if a.only_checked else None)
        print(f"{len(items)} website corrections to confirm -> {page}\nOpen it in your browser, decide each one, "
              f"Export decisions, then\n  python scripts/apply_review.py <website-decisions.csv> --domains <domains.csv>")
        return
    if a.still_current:
        if not path.exists():
            print(f"No audit yet ({path}).")
            return
        with path.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        now, touched = upstream_touches(a.still_current)
        res = still_current(rows, now, touched)
        cols = ["result", "ccn", "name", "state", "audit", "agrees", "hub_status", "now_status", "hub_file",
                "now_file", "file_checked", "detail", "upstream"]
        out = path.with_name("still-current.csv")
        with out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            w.writerows(res)
        c = Counter(r["result"] for r in res)
        print(f"{len(res)} findings compared with the Hub at {a.still_current}:")
        for k, n in c.most_common():
            print(f"  {n:5}  {k}")
        for r in [r for r in res if r["result"] != "still current"][:30]:
            print(f"  {r['ccn']} {r['name'][:40]:40} {r['result']}" + (f"  [{r['upstream'][:80]}]" if r["upstream"] else ""))
        print(f"-> {out}")
        return
    if a.spot_score:
        text = spot_check.score(Path(a.spot_score).expanduser())
        path.with_name("spot-check-score.md").write_text(text, encoding="utf-8")
        print(text)
        return
    if a.spot_check:
        if not path.exists():
            print(f"No audit yet ({path}).")
            return
        page, lst, items = spot_check.run(path, a.per, a.seed)
        print(f"{len(items)} hospitals to check -> {page}\n(the same list as a table: {lst})\n"
              f"Open the page in your browser; when done, Export answers, then\n"
              f"  python scripts/audit_hub.py --spot-score <the exported spot-check-answers.csv>")
        return
    if a.summary:
        text = summary(path)
        path.with_name("audit-summary.md").write_text(text, encoding="utf-8")
        print(text)
        return
    if a.deferred:
        a.outcome, a.time_limit = DEFERRED, 0
    ccns = set(a.ccn) if a.ccn else None
    if a.outcome:
        if not path.exists():
            print(f"No audit yet ({path}).")
            return
        with path.open(newline="", encoding="utf-8") as f:
            picked = {r["ccn"] for r in csv.DictReader(f) if r["audit"] == a.outcome}
        ccns = picked & ccns if ccns else picked
        print(f"  {len(ccns)} hospitals whose audit result is '{a.outcome}'")
        if not ccns:
            return
        a.redo = True
    hs = all_hospitals(ccns, a.state, a.include_exempt)
    done = done_ccns(path)
    if not a.redo:
        before = len(hs)
        hs = [h for h in hs if h["ccn"] not in done]
        if before - len(hs):
            print(f"  {before - len(hs)} already audited (in {path.name}); --redo to check them again")
    if a.limit:
        hs = hs[:a.limit]
    redo = {h["ccn"] for h in hs} if a.redo else set()    # only the ones this run checks again
    if not hs:
        print("Nothing left to audit.")
        print(summary(path))
        return
    leads, eins = rh.load_leads(), rh.load_eins()
    saver = Saver(path, redo)
    pol = rh.Polite()
    pol.verbose = a.verbose
    started: dict[str, float] = {}
    t0 = time.monotonic()

    def run_one(h):
        if rh.STOP.is_set():
            raise rh.Stopped()
        started[h["ccn"]] = time.monotonic()
        return audit_one(pol, h, leads.get(h["ccn"], []), eins.get(h["ccn"], set()), a.deep, a.time_limit)

    if a.time_limit:
        print(f"  A hospital still working after {a.time_limit:g} s is left as 'deferred'; finish those later with --deferred.")
    print(f"Auditing {len(hs)} hospitals, {a.workers} at a time. Saved as each finishes, to {path}. "
          f"Ctrl+C stops; run again to go on.", flush=True)
    rh.listen_for_stop("the audit")
    run_started = dt.datetime.now(dt.timezone.utc)
    ex = ThreadPoolExecutor(max_workers=a.workers)
    futs = {ex.submit(run_one, h): h for h in hs}
    tally: Counter = Counter()
    try:
        pending, i = set(futs), 0
        while pending:
            fin, pending = wait(pending, timeout=30, return_when=FIRST_COMPLETED)
            if not fin:
                now = time.monotonic()
                on = [f"{futs[f]['ccn']} {futs[f]['name'][:30]} ({(now - started[futs[f]['ccn']]) / 60:.1f} min)"
                      for f in pending if futs[f]["ccn"] in started and not f.done()]
                if on:
                    print("           still working on: " + "; ".join(on[:a.workers]), flush=True)
                continue
            for fu in fin:
                i += 1
                h = futs[fu]
                try:
                    row = fu.result()
                except rh.Stopped:
                    continue
                except Exception as e:  # noqa: BLE001  (one bad website must not stop the run)
                    print(f"  [{i}/{len(hs)}] {h['ccn']} {h['name'][:40]}: {type(e).__name__}: {e}",
                          file=sys.stderr, flush=True)
                    continue
                saver.add(row)
                tally[row["audit"]] += 1
                mark = {"yes": "agrees", "no": "DIFFERS", "": "?"}[row["agrees"]]
                print(f"  [{i}/{len(hs)}] {h['ccn']} {h['name'][:38]:38} Hub {row['hub_status'] or '-':8} "
                      f"audit: {row['audit']:22} {mark}", flush=True)
                if i % 25 == 0 and not rh.STOP.is_set():
                    per = (time.monotonic() - t0) / i
                    left = per * (len(hs) - i) / 60
                    eta = f"{left / 60:.1f} h" if left >= 90 else f"{left:.0f} min"
                    print(f"           {i} done; about {eta} left at this pace; "
                          + ", ".join(f"{k}: {n}" for k, n in tally.most_common()), flush=True)
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    if rh.STOP.is_set():
        print("Stopped. Everything finished is saved; run the same command again to go on.", flush=True)
    done_rows = [r for r in rows_for_lists(path) if r["ccn"] in {h["ccn"] for h in hs} and r.get("seconds")]
    rh.log_run("audit", a.run, run_started, sum(tally.values()), not rh.STOP.is_set(), workers=a.workers,
               time_limit=a.time_limit, settings=" ".join(x for x in (("--deep" if a.deep else ""),
                                                                      ("--redo" if a.redo else ""),
                                                                      (f"--outcome {a.outcome}" if a.outcome else ""),
                                                                      (f"--state {a.state}" if a.state else "")) if x),
               results="; ".join(f"{k}: {n}" for k, n in tally.most_common()),
               sum_hospital_seconds=sum(float(r["seconds"]) for r in done_rows))
    text = summary(path)
    path.with_name("audit-summary.md").write_text(text, encoding="utf-8")
    print(text)
    out_s, out_m = stage_lists(rows_for_lists(path), path.parent)
    print(f"audit -> {path}\nsummary -> {path.with_name('audit-summary.md')}\n"
          f"next: semi-automatic -> {out_s}; manual -> {out_m}")


if __name__ == "__main__":
    main()

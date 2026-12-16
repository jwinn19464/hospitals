"""Review unsure hospitals yourself in a browser window, with the machine checking what you find.

A browser window opens on each hospital's website (or a web search when no website is known).
You click around as you normally would. A small panel in the corner of every page lets you mark:

  - This site is the hospital's      -> the machine reads its cms-hpt.txt and says which hospitals it lists
  - This page is the price page
  - Pick the price-file link         -> your next click on a link is captured instead of followed
    (clicking a link that starts a download also captures it, and the download is stopped)
  - This page is the price file      -> for a file that opens in the tab, e.g. JSON

Then "Check": the machine reads the start of the file you picked (never the whole file) and
reports whether it is CMS's CSV or JSON template, which hospital and address it names, its age
and its file name. You confirm or change the result and save. Each saved hospital is a row in
data/review/assisted-decisions.csv, in the format scripts/apply_review.py reads.

The machine first fetches with the Hub's own user agent. If a site refuses that, it reads only the
file or cms-hpt.txt you picked, using this browser window's session, and says so in the notes. It
never moves through a site on its own: every page it looks at is one you chose.

When you've done the hospitals you want to do by hand, hand the rest to the crawler:
  python scripts/review_hospitals.py --reason "uncertain match" --skip-reviewed

Usage:
  pip install playwright && python -m playwright install chromium     (once)
  python scripts/assist_review.py                     # hospitals in data/review/queue.csv needing a person or blocked
  python scripts/assist_review.py --ccn 250042 370244
  python scripts/assist_review.py --chrome            # use your installed Chrome instead of Chromium
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html
import json
import re
import time
import sys
import urllib.parse as up
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import review_hospitals as rh  # noqa: E402
from hpthub import discover, http  # noqa: E402

OUT = rh.REVIEW_DIR / "assisted-decisions.csv"
PATHS = rh.REVIEW_DIR / "paths.jsonl"      # one line per saved hospital: the straight path to its price file
SKIPS = rh.REVIEW_DIR / "skips.jsonl"      # hospitals skipped in the window: they need a fully manual look
DOWNLOADS = rh.REVIEW_DIR / "downloads"    # files you download in the window, named <CCN>_<file name>
PROFILE = rh.REVIEW_DIR / "browser-profile"
COLS = ["ccn", "name", "website_decision", "website", "file_check", "notes", "reviewer", "reviewed_on",
        "price_page", "price_file", "cms_hpt_lists", "machine_said", "how_checked", "path", "method",
        "findings", "new_name", "source", "minutes", "minutes_active", "minutes_finding", "minutes_entering",
        "minutes_machine", "visits", "edited_by_hand"]
TIMING_COLS = ["ccn", "name", "state", "date", "visit", "outcome", "minutes", "minutes_active", "minutes_finding",
               "minutes_entering", "minutes_machine", "clicks"]
SEMI, HAND, BOTH = "semi-automatic", "by hand", "both"
SHARED_NOTE = "shared health-system website"
SEMI_DIR = rh.REVIEW_DIR / "semi-auto"     # semi-auto/results.csv: every hospital checked in the review window


def method_of(row: dict) -> str:
    """How a saved decision was made. Rows saved before the column existed: a file handed over or a
    manual-sheet row was by hand; anything else came from the review window."""
    if row.get("method"):
        return row["method"]
    if "from the manual sheet" in row.get("notes", "") or (row.get("how_checked") == "file you provided"
                                                           and not row.get("path")):
        return HAND
    return SEMI


def merged_method(old: str, new: str) -> str:
    return new if not old or old == new else BOTH
FINDINGS = {   # common findings to label a hospital with; more than one can apply
    "name_changed": "Hospital's name changed (put the new name in New name)",
    "merged": "Merged into or bought by another system",
    "closed": "Hospital closed or no longer a hospital",
    "moved": "Moved to a new address or campus",
    "new_website": "Website moved to a new address",
    "system_site": "Price file is on the health system's site",
    "vendor_site": "Price file is on a vendor's site",
    "other_hospital": "Linked file is another hospital's",
    "one_file_many": "One file covers several hospitals",
    "newer_file": "A newer file is on the price page",
    "old_file": "File last updated over a year ago",
    "not_template": "Not the CMS template (PDF, Excel, web page)",
    "dead_link": "Link is dead (404 or error page)",
    "not_secure": "Browser warns the site isn't secure",
    "blocks_bots": "Website blocks automated visitors",
    "no_price_page": "No price page or file on the website",
    "maybe_exempt": "Possibly exempt (federal, state forensic, ...)",
}


def split_list(v: str) -> list[str]:
    """Several location names or addresses, as the file gives them ('a|b|' in a CSV, a list in JSON)."""
    return list(dict.fromkeys(x.strip() for x in (v or "").split("|") if x.strip()))


def tidy_names(v: str) -> str:
    """'A / B|B|B|' as 'A / B': the file's names without a location repeated for each address."""
    return " / ".join(dict.fromkeys(" · ".join(split_list(p)) for p in (v or "").split(" / ") if split_list(p)))


def finding_labels(values) -> list[str]:
    """Findings as their labels; typed text (a key, a label, or a few of its words) is matched loosely,
    and anything else is kept as typed."""
    if isinstance(values, str):
        values = [v for v in re.split(r"[;,\n]", values)]
    out = []
    for v in (x.strip() for x in values):
        if not v:
            continue
        low = v.lower().replace(" ", "_")
        hit = FINDINGS.get(low) or next((t for t in FINDINGS.values() if t.lower().startswith(v.lower())), None)
        out.append((hit or v).split(" (put")[0])
    return list(dict.fromkeys(out))


FILE_CHECKS = {"readable": "Opens, CSV or JSON, has this hospital's prices",
               "other_hospital": "Belongs to another hospital or only the system",
               "not_readable": "Not machine readable (PDF, web page, broken)",
               "blocked": "Would not open",
               "none": "No file found"}


def domain_of(url: str) -> str:
    h = (up.urlparse(url).hostname or "").lower()
    return h.removeprefix("www.")


def suggested_file_check(verdict: str) -> str:
    """The machine's file result, as one of the review page's answers."""
    if verdict.startswith("yes"):
        return "readable"
    if verdict.startswith("readable, but"):
        return "other_hospital"
    if verdict.startswith("no"):
        return "not_readable"
    if verdict.startswith("couldn't"):
        return "blocked"
    return "none"


class Assist:
    """What has been marked for the current hospital, and the checks on it. No browser in here,
    so it can be tested on its own."""

    def __init__(self, hospitals: list[dict], reviewer: str = "", eins=None, sess=None, out: Path = OUT,
                 start: str = "search", method: str = SEMI):
        self.hs, self.i, self.reviewer, self.out, self.start = hospitals, 0, reviewer, out, start
        self.method = method
        self.eins = eins or {}
        self.pol = rh.Polite(sess, pause=0.5)
        self.browser_sess = None         # set by the window: a session carrying the browser's cookies
        self.reset()

    # -- state shown in the panel
    def reset(self):
        self.website = self.price_page = self.file = ""
        self.shared = False             # the site serves several hospitals (a health system's)
        self.log: list[str] = []        # what the machine did after "Take over from here"
        self.path: list[dict] = []      # straight line to the file: going back removes the steps after
        self.backtracks = 0
        self.last_click: dict | None = None
        self.running = False
        self.stop = False
        self.hpt = ""                   # what cms-hpt.txt lists
        self.result: dict = {}
        self.how = ""
        self.picking = False
        self.busy = ""
        self.seen: list[str] = []      # price-file-like downloads seen while the person browsed
        self.local: Path | None = None  # the file the person downloaded, saved in data/review/downloads
        self.local_url = ""
        self.findings: list[str] = []   # labels from FINDINGS, plus the new name and the source of the info
        self.new_name = self.source = ""
        self.by_hand = False            # the person also checked it in their own browser: method 'both'
        now = time.monotonic()           # timing of this visit: finding the file, then entering what you saw
        self.t_start = now
        self.t_file = None
        self.machine = 0.0
        self.break_start = None          # 'Take a break' is on: the clock is stopped from here
        self.paused = 0.0                # time on breaks so far
        self.paused_at_file = 0.0        # ... when the file was found
        self.edited: list[str] = []      # fields the person typed in by hand (website, price page, file)
        self.draft: dict | None = None   # findings and notes as typed so far: kept while pages change
        self.saved: dict = {}           # this hospital's decision saved before (going Back, or --redo)
        if getattr(self, "hs", None) and self.i < len(self.hs):
            self.load_saved()

    def set_draft(self, d: dict) -> None:
        """What the person has typed in Findings and notes so far, sent as they type. A new page
        brings the panel back with it, instead of empty."""
        self.draft = {"f": [k for k in (d.get("findings") or []) if k in FINDINGS], "name": d.get("new_name") or "",
                      "src": d.get("source") or "", "note": d.get("note") or "", "hand": bool(d.get("by_hand")),
                      "open": bool(d.get("open"))}

    def paused_now(self, now: float) -> float:
        return self.paused + (now - self.break_start if self.break_start is not None else 0)

    def take_break(self) -> None:
        """'Take a break': the clock stops until the person does something again."""
        if self.break_start is None:
            self.break_start = time.monotonic()
        else:
            self.resume()

    def resume(self) -> None:
        if self.break_start is not None:
            self.paused += time.monotonic() - self.break_start
            self.break_start = None

    def tick(self) -> None:
        """Notes the moment the file was first found (the end of 'finding the file')."""
        now = time.monotonic()
        if self.file and self.t_file is None:
            self.t_file = now
            self.paused_at_file = self.paused_now(now)

    def timing(self) -> dict:
        """This visit's minutes: in all; active (breaks left out); finding the file (start to file);
        entering (file to save, so a break still on when the file was found counts only once the person
        starts typing or ticking); and the machine's own time (Take over, Check)."""
        self.tick()
        now = time.monotonic()
        paused = self.paused_now(now)
        found = self.t_file if self.t_file is not None else now
        at_file = self.paused_at_file if self.t_file is not None else paused
        m = lambda x: round(max(x, 0) / 60, 2)  # noqa: E731
        return {"minutes": m(now - self.t_start), "minutes_active": m(now - self.t_start - paused),
                "minutes_finding": m(found - self.t_start - at_file),
                "minutes_entering": m(now - found - (paused - at_file)), "minutes_machine": m(self.machine)}

    def edit(self, d: dict) -> None:
        """Website, price page or file typed in by hand (Edit, then Save in the panel)."""
        for key, attr in (("website", "website"), ("price_page", "price_page"), ("file", "file")):
            if key not in d:
                continue
            v = (d.get(key) or "").strip()
            if key == "website" and v:
                v = domain_of(v if "://" in v else "https://" + v)
            if v != getattr(self, attr):
                setattr(self, attr, v)
                if key not in self.edited:
                    self.edited.append(key)
                if key == "file":                # a different file: its check no longer applies
                    self.result, self.how, self.local = {}, "", None

    def log_timing(self, outcome: str, t: dict, visit: int) -> None:
        path = self.out.parent / SEMI_DIR.name / "timings.csv"
        path.parent.mkdir(parents=True, exist_ok=True)
        new = not path.exists()
        with path.open("a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=TIMING_COLS)
            if new:
                w.writeheader()
            w.writerow({"ccn": self.h["ccn"], "name": self.h.get("name", ""), "state": self.h.get("state", ""),
                        "date": dt.date.today().isoformat(), "visit": visit, "outcome": outcome,
                        "clicks": len(self.path), **t})

    def load_saved(self) -> None:
        """Fill in what was saved for this hospital before, so it can be changed and saved again."""
        self.saved = {}
        if self.out and self.out.exists():
            with self.out.open(newline="", encoding="utf-8") as f:
                self.saved = next((r for r in csv.DictReader(f) if r["ccn"].zfill(6) == self.h["ccn"].zfill(6)), {})
        if not self.saved:          # skipped before? its notes and findings come back too
            skip = self.last_skip()
            if skip:
                self.saved = {"reviewed_on": skip.get("date", ""), "method": "skipped", "notes": skip.get("note", ""),
                              "findings": skip.get("findings", ""), "new_name": skip.get("new_name", ""),
                              "source": skip.get("source", ""), "website": skip.get("website", ""),
                              "price_page": skip.get("price_page", ""), "price_file": skip.get("file", "")}
        if not self.saved:
            return
        sv = self.saved
        self.website = self.website or sv.get("website", "")
        self.price_page = self.price_page or sv.get("price_page", "")
        self.file = self.file or sv.get("price_file", "")
        self.hpt = self.hpt or sv.get("cms_hpt_lists", "")
        self.shared = SHARED_NOTE in sv.get("notes", "")
        self.findings = finding_labels(sv.get("findings", ""))
        self.new_name, self.source = sv.get("new_name", ""), sv.get("source", "")
        self.by_hand = sv.get("method") != "skipped" and method_of(sv) in (HAND, BOTH)

    def last_skip(self) -> dict:
        p = (self.out.parent / SKIPS.name) if self.out else None
        last = {}
        if p and p.exists():
            for line in p.read_text(encoding="utf-8").splitlines():
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                if str(r.get("ccn", "")).zfill(6) == self.h["ccn"].zfill(6):
                    last = r
        return last

    def saved_note(self) -> str:
        """The person's own words in the saved note (without what the tool adds)."""
        parts = [p.strip() for p in self.saved.get("notes", "").split(";")]
        return "; ".join(p for p in parts if p and p != SHARED_NOTE and p != "from the manual sheet")

    def mark(self, d: dict) -> None:
        """Findings, new name and source sent with Save, Not sure or Skip."""
        self.by_hand = bool(d.get("by_hand"))
        self.note = (d.get("note") or "").strip()
        self.findings = finding_labels(d.get("findings") or [])
        self.new_name = (d.get("new_name") or "").strip()
        self.source = (d.get("source") or "").strip()

    @property
    def h(self) -> dict:
        return self.hs[self.i]

    def state(self) -> dict:
        h = self.h if self.i < len(self.hs) else {}
        return {"n": self.i + 1, "total": len(self.hs), "done": self.i >= len(self.hs),
                "name": h.get("name", ""), "ccn": h.get("ccn", ""),
                "address": ", ".join(x for x in (h.get("address"), h.get("city"), h.get("state"), h.get("zip")) if x),
                "now": h.get("website_now") or h.get("hpt_txt_domain", ""), "hint": h.get("auto_verdict", ""),
                "suggest": h.get("best_website", ""),
                "website": self.website, "shared": self.shared, "hpt": self.hpt, "price_page": self.price_page, "file": self.file,
                "picking": self.picking, "busy": self.busy, "log": self.log[-6:], "running": self.running,
                "local": self.local.name if self.local else "",
                "path": [step_label(x) for x in self.path], "backtracks": self.backtracks, "result": self.result, "seen": self.seen[-6:],
                "checks": FILE_CHECKS, "findings": list(FINDINGS.items()), "can_back": self.i > 0,
                "on_break": self.break_start is not None, "edited": self.edited,
                "saved": (f"{self.saved.get('reviewed_on', '')}, "
                          f"{'skipped' if self.saved.get('method') == 'skipped' else method_of(self.saved)}"
                          if self.saved else ""),
                "saved_fc": self.saved.get("file_check", ""),
                "prefill": self.draft or {"f": [k for k, t in FINDINGS.items() if t.split(" (put")[0] in self.findings],
                            "name": self.new_name, "src": self.source, "note": self.saved_note() if self.saved else "",
                            "hand": self.by_hand}}

    def hub_url(self) -> str:
        """The website the Hub has for this hospital."""
        d = (self.h.get("website_now") or self.h.get("hpt_txt_domain") or "").strip()
        if not d:
            return ""
        return d if "://" in d else (f"https://{d}/" if d.startswith("www.") else f"https://www.{d}/")

    def search_url(self, engine: str = "google") -> str:
        q = up.quote_plus(" ".join(x for x in (self.h.get("name"), self.h.get("city"), self.h.get("state")) if x))
        return f"https://www.bing.com/search?q={q}" if engine == "bing" else f"https://www.google.com/search?q={q}"

    def start_url(self) -> str:
        h = self.h
        if h.get("start_url"):
            return h["start_url"]
        if self.saved and (self.saved.get("price_page") or self.saved.get("website")):   # back to where you were
            return self.saved.get("price_page") or f"https://{self.saved['website']}/"
        if self.start == "hub":      # the Hub's own website (Google limiting searches); Bing when there is none
            return self.hub_url() or self.search_url("bing")
        if self.start == "bing":
            return self.search_url("bing")
        if self.start == "search":   # how a person starts: search the hospital's name
            return self.search_url()
        # Open a site only when the crawler found evidence for it. The website the Hub uses now is
        # what is in doubt (e.g. Delta Health System's for Northwest Mississippi), so never fall back to it.
        good = h.get("best_website") and (h.get("auto_verdict") or "") in ("better website found", "current website confirmed", "")
        if good:
            d = h["best_website"]
            return f"https://www.{d}/" if not d.startswith("www.") else f"https://{d}/"
        q = " ".join(x for x in (h.get("name"), h.get("city"), h.get("state")) if x)
        return "https://www.google.com/search?q=" + up.quote_plus(q)

    # -- the machine's checks
    def _sessions(self):
        yield self.pol, ""
        if self.browser_sess is not None:
            yield rh.Polite(self.browser_sess, pause=0), "read through your browser session (site refused the crawler)"

    def lookup_website(self, url: str, read=None):
        """`read(domain)`: how to fetch cms-hpt.txt (the window passes a reader that uses the browser;
        IU Health's answered the browser but never the script)."""
        self.website = domain_of(url)
        self.hpt = "checking cms-hpt.txt..."
        readers = [(read, "")] if read else [(lambda d, _p=pol: discover.fetch_domain(_p.sess, d), how)
                                             for pol, how in self._sessions()]
        issue = ""
        for fetch, how in readers:
            got = fetch(self.website)
            if got["entries"] or got["domain"]["source"] == "live":
                best = max(got["entries"], key=lambda e: rh.entry_score(self.h, e.get("location_name", "")), default=None)
                if best:
                    sc = rh.entry_score(self.h, best.get("location_name", ""))
                    more = f" (+{len(got['entries']) - 1} more)" if len(got["entries"]) > 1 else ""
                    self.hpt = f"lists {best.get('location_name', '')}{more}" + \
                        (" (matches this hospital)" if sc >= 0.8 else " (does not clearly match)")
                    if not self.file and best.get("mrf_url") and sc >= 0.6:
                        self.file = best["mrf_url"]
                else:
                    self.hpt = "cms-hpt.txt found but lists nothing readable"
                if how:
                    self.hpt += f" [{how}]"
                return
            issue = got["domain"]["access_issue"]
        self.hpt = f"no cms-hpt.txt ({issue})" if issue else "no cms-hpt.txt"

    def check(self):
        if self.local and self.local.exists() and self.file in (self.local_url, self.local.name):
            self.check_local(self.local, self.local_url or self.file)
            self.how = f"read from your download ({self.local.name})"
            return
        if not self.file:
            self.result = {"verdict": rh.file_verdict({}), "suggest": "none", "notes": []}
            return
        f, how = {}, ""
        for pol, how in self._sessions():
            f = rh.check_file(pol, self.file, self.h, self.eins.get(self.h["ccn"], set()))
            if not f.get("blocked"):
                break
        self.how = how
        v = rh.file_verdict(f)
        self.result = {"verdict": v, "suggest": suggested_file_check(v), "notes": f.get("notes", []),
                       "names": tidy_names(f.get("hospital_name", "")), "updated": f.get("last_updated_on", ""),
                       "template": f.get("template", ""), "locations": split_list(f.get("location_name", "")),
                       "addresses": split_list(f.get("address", "")), "version": f.get("version", "")}

    # -- the path: what the person (or the machine, after Take over) opened, in a straight line
    def clicked(self, text: str, href: str, where: str):
        self.last_click = {"text": " ".join((text or "").split())[:80], "href": href.split("#")[0], "where": where,
                           "t": time.monotonic()}

    def navigated(self, url: str, title: str = ""):
        if not url.startswith("http"):
            return
        u = url.split("#")[0]
        urls = [x["url"] for x in self.path]
        if u in urls:                       # back to a page already on the path: drop the detour
            i = urls.index(u)
            if i < len(self.path) - 1:
                self.backtracks += 1
                del self.path[i + 1:]
            return
        c = self.last_click
        via = c if c and (c["href"] == u or time.monotonic() - c["t"] < 6) else None
        self.last_click = None
        host = (up.urlparse(u).hostname or "").lower().removeprefix("www.")
        q = up.parse_qs(up.urlparse(u).query)
        kind = ("search engine" if re.search(r"(^|\.)(google|bing|duckduckgo|yahoo)\.", host) else
                "site search" if any(k in q for k in rh.SEARCH_NAMES) else "page")
        self.path.append({"url": u, "host": host, "title": (title or "")[:100], "kind": kind,
                          "via_text": via["text"] if via else "", "via_where": via["where"] if via else "",
                          "by": "machine" if self.running else "you",
                          "search_words": " ".join(sum((q[k] for k in rh.SEARCH_NAMES if k in q), []))[:80]})

    def reached_file(self, url: str, text: str = ""):
        """The last step: the price file (downloaded, picked, or found by the machine)."""
        self.path = [x for x in self.path if x["kind"] != "file"]
        c = self.last_click
        self.path.append({"url": url, "host": (up.urlparse(url).hostname or "").lower().removeprefix("www."),
                          "title": "", "kind": "file", "via_text": text or (c["text"] if c else ""),
                          "via_where": c["where"] if c else "", "by": "machine" if self.running else "you",
                          "search_words": ""})

    def confirm_file(self, link: dict | None):
        """On Save: a file the machine had found (from cms-hpt.txt) and the person confirmed without
        clicking still ends the path, with the matching link on the page if there is one."""
        if not self.file or any(x["kind"] == "file" for x in self.path):
            return
        self.path.append({"url": self.file, "host": (up.urlparse(self.file).hostname or "").lower().removeprefix("www."),
                          "title": "", "kind": "file",
                          "via_text": (link or {}).get("text") or "found through cms-hpt.txt",
                          "via_where": (link or {}).get("where", ""), "by": "you (confirmed, not clicked)",
                          "search_words": ""})

    def skipped(self):
        """Skip is a result too: the window could not get this hospital done (e.g. the site refused it)."""
        rec = {"ccn": self.h["ccn"], "name": self.h.get("name", ""), "date": dt.date.today().isoformat(),
               "reviewer": self.reviewer, "last_page": self.path[-1]["url"] if self.path else "",
               "machine_log": self.log[-3:], "took_over": any(x.get("by") == "machine" for x in self.path),
               "findings": "; ".join(self.findings), "new_name": self.new_name, "source": self.source,
               "note": getattr(self, "note", ""), "website": self.website, "price_page": self.price_page,
               "file": self.file}
        self.out.parent.mkdir(parents=True, exist_ok=True)
        with (self.out.parent / SKIPS.name).open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec) + "\n")
        if self.out:
            self.log_timing("skipped", self.timing(), 1 + int(bool(self.saved)))

    def undo_step(self):
        if self.path:
            self.path.pop()
            self.backtracks += 1

    def took_over(self, site: dict):
        """Fill in what the machine found after taking over on the hospital's site."""
        self.website = self.website or site["domain"]
        self.shared = self.shared or site.get("shared", False)
        if site.get("lists"):
            self.hpt = f"lists {site['lists']}" + (" (matches this hospital)" if site["score"] >= 0.8 else " (does not clearly match)")
        self.price_page = self.price_page or site.get("price_page", "")
        found = ([site["mrf"]] if site.get("mrf") and site["score"] >= 0.6 else []) + site.get("files", [])
        if found and not self.file:
            self.file = found[0]
        for u in found[1:5]:
            if u not in self.seen:
                self.seen.append(u)

    def saw(self, url: str):
        """The browser loaded something that looks like a price file."""
        if url in self.seen or url == self.file:
            return
        self.seen.append(url)
        if not self.file:
            self.file = url

    def check_local(self, path: Path, url: str = "") -> dict:
        """Check a file the person already has, from its start (inside a zip too)."""
        f = rh.check_file(LocalFile(path), path.resolve().as_uri(), self.h, self.eins.get(self.h["ccn"], set()))
        if f.get("notes"):   # the saved copy is named <CCN>_<name>; judge the hospital's own file name
            f["notes"] = [n for n in f["notes"] if not n.startswith("name does not follow")] + (
                ["name does not follow <EIN>_<hospital-name>_standardcharges"]
                if "standardcharges" not in (url or path.name).lower().replace("_", "").replace("-", "") else [])
        self.file, self.how = url or path.name, "file you provided"
        v = rh.file_verdict(f)
        self.result = {"verdict": v, "suggest": suggested_file_check(v), "notes": f.get("notes", []),
                       "names": tidy_names(f.get("hospital_name", "")), "updated": f.get("last_updated_on", ""),
                       "template": f.get("template", ""), "locations": split_list(f.get("location_name", "")),
                       "addresses": split_list(f.get("address", "")), "version": f.get("version", "")}
        return self.result

    # -- saving
    def decision(self, file_check: str, note: str = "", unsure: bool = False) -> dict:
        h = self.h
        if unsure or not self.website:
            wd = "unsure"
        elif self.website == (h.get("website_now") or h.get("hpt_txt_domain")):
            wd = "current"
        elif self.website == h.get("best_website"):
            wd = "suggested"
        else:
            wd = "other"
        if self.shared and wd != "unsure":
            note = "shared health-system website" + (f"; {note}" if note else "")
        return {"ccn": h["ccn"], "name": h.get("name", ""), "website_decision": wd,
                "website": self.website if wd != "unsure" else "", "file_check": file_check, "notes": note,
                "reviewer": self.reviewer, "reviewed_on": dt.date.today().isoformat(),
                "price_page": self.price_page, "price_file": self.file, "cms_hpt_lists": self.hpt,
                "machine_said": self.result.get("verdict", ""), "how_checked": self.how,
                "path": json.dumps(self.path_record()["steps"]),
                "method": BOTH if self.by_hand and self.method == SEMI else self.method,
                "findings": "; ".join(self.findings), "new_name": self.new_name, "source": self.source,
                "edited_by_hand": "; ".join(self.edited),
                **(self.timing() if self.method == SEMI else {})}

    def path_record(self) -> dict:
        """The path from the hospital's own site to the file (searches before it kept as one step)."""
        steps, i = self.path, 0
        while i < len(steps) - 1 and steps[i]["kind"] == "search engine":
            i += 1
        lead = steps[:i]
        return {"ccn": self.h["ccn"], "name": self.h.get("name", ""), "state": self.h.get("state", ""),
                "website": self.website, "shared": self.shared, "file": self.file,
                "verdict": self.result.get("verdict", ""), "searched": bool(lead),
                "search_words": next((x["search_words"] for x in lead if x["search_words"]), ""),
                "steps": [{k: v for k, v in x.items() if k != "search_words" or v} for x in steps[i:]],
                "backtracks": self.backtracks, "reviewer": self.reviewer, "date": dt.date.today().isoformat()}

    def save(self, row: dict, explicit: bool = False):
        """explicit: the method was chosen in the window (the 'by hand too' box, filled in from before),
        so it replaces the saved one; otherwise a by-hand save on top of a window one becomes 'both'."""
        self.out.parent.mkdir(parents=True, exist_ok=True)
        if any(x["kind"] != "search engine" for x in self.path):
            with (self.out.parent / PATHS.name).open("a", encoding="utf-8") as f:
                f.write(json.dumps(self.path_record()) + "\n")
        old = {}
        if self.out.exists():
            with self.out.open(newline="", encoding="utf-8") as f:
                old = {r["ccn"]: dict(r, method=method_of(r)) for r in csv.DictReader(f)}
        before = old.get(row["ccn"], {})
        prev = before.get("method", "")
        new = row.get("method") or SEMI
        row = dict(row, method=new if explicit else merged_method(prev, new))
        if row.get("minutes") not in (None, ""):          # a window visit: add to the minutes spent before
            visits = int(before.get("visits") or (1 if before.get("minutes") else 0)) + 1
            self.log_timing(row["website_decision"] if row["website_decision"] == "unsure" else row["file_check"] or "saved",
                            {k: row[k] for k in ("minutes", "minutes_active", "minutes_finding", "minutes_entering",
                                                 "minutes_machine")}, visits)
            for k in ("minutes", "minutes_active", "minutes_finding", "minutes_entering", "minutes_machine"):
                try:
                    row[k] = round(float(row[k]) + float(before.get(k) or 0), 2)
                except ValueError:
                    pass
            row["visits"] = visits
        else:
            for k in ("minutes", "minutes_active", "minutes_finding", "minutes_entering", "minutes_machine", "visits"):
                row[k] = before.get(k, "")
        old[row["ccn"]] = row
        with self.out.open("w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
            w.writeheader()
            w.writerows(old.values())
        write_semi_auto(old.values(), self.out.parent / SEMI_DIR.name / "results.csv")

    def next(self):
        self.i += 1
        self.reset()
        self.path, self.backtracks, self.last_click = [], 0, None

    def back(self):
        """The hospital before, with what was saved for it filled in."""
        if self.i > 0:
            self.i -= 1
            self.reset()
            self.path, self.backtracks, self.last_click = [], 0, None


class LocalFile(rh.Polite):
    """Reads a file on this computer the way the crawler reads a remote one: first bytes, or byte ranges."""

    def __init__(self, path: Path):
        super().__init__(pause=0)
        self.path = Path(path)

    def range(self, url, rng, cap):
        data_len = self.path.stat().st_size
        m = re.match(r"bytes=(\d*)-(\d*)", rng)
        a, b = m.groups() if m else ("0", "")
        start, end = (max(data_len - int(b), 0), data_len - 1) if not a else (int(a), min(int(b) if b else data_len - 1, data_len - 1))
        with self.path.open("rb") as f:
            f.seek(start)
            body = f.read(min(end - start + 1, cap))
        name = self.path.name
        return 206, {"Content-Range": f"bytes {start}-{end}/{data_len}",
                     "Content-Disposition": f'attachment; filename="{name}"'}, body


# ---------------------------------------------------------------- the browser window

PANEL_JS = r"""
(() => {
  if (window.top !== window || window.__hpt) return; window.__hpt = 1;
  const css = `:host{all:initial}*{box-sizing:border-box;font:13px/1.4 system-ui,sans-serif}
  .p{position:fixed;right:12px;bottom:12px;z-index:2147483647;width:330px;max-height:80vh;overflow:auto;background:#fff;color:#14202a;
     border:2px solid #2a6fdb;border-radius:12px;box-shadow:0 8px 30px rgba(0,0,0,.3);padding:10px 12px}
  .p.min{width:auto;max-height:none}.p.min .b{display:none}
  h3{margin:0;font-size:14px;font-weight:700}.s{color:#5c6a73;font-size:12px}
  .row{margin:6px 0;padding:6px 8px;background:#f2f5f8;border-radius:8px;word-break:break-all}
  .row b{display:block;font-size:11px;color:#5c6a73;text-transform:uppercase;letter-spacing:.04em}
  button{cursor:pointer;border:1px solid #c9d3da;background:#fff;color:#14202a;border-radius:8px;padding:5px 8px;margin:2px 2px 0 0;font-weight:600}
  button.p1{background:#2a6fdb;border-color:#2a6fdb;color:#fff}button.on{background:#b7791f;border-color:#b7791f;color:#fff}
  button[disabled]{opacity:.5;cursor:default}select,input,textarea{width:100%;margin-top:4px;padding:5px;border:1px solid #c9d3da;border-radius:6px}
  summary{cursor:pointer}label.f{display:flex;gap:6px;align-items:flex-start;margin:2px 0}label.f input{width:auto;margin:2px 0 0}
  .top{display:flex;justify-content:space-between;gap:8px;align-items:start}
  .y{color:#1f8a5b;font-weight:700}.n{color:#c0392b;font-weight:700}.m{color:#b7791f;font-weight:700}`;
  let S = {}, host, root, min = false, F = {ccn: null};   // F: findings being filled in, kept across redraws
  let E = {on: false};                                      // E: the three fields while edited by hand
  const form = () => JSON.stringify({file_check: (root.getElementById('fc') || {}).value, note: F.note,
                                     findings: F.f, new_name: F.name, source: F.src, by_hand: F.hand});
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  let waitMsg = '';
  const act = async (a, x) => {                    // a button that seems dead says why
    const t = setTimeout(() => { waitMsg = 'Waiting for the program… (busy; see the terminal)'; draw(); }, 4000);
    try { S = await window.hptAct(a, x ?? location.href); waitMsg = ''; }
    catch (e) { waitMsg = "Couldn't reach the program: " + (e && e.message || e); }
    finally { clearTimeout(t); }
    draw();
  };
  function draw() {
    if (!root) return;
    if (S.done) { root.innerHTML = `<style>${css}</style><div class="p"><h3>All done</h3><div class="s">You can close this window.</div></div>`; return; }
    const r = S.result || {}, v = r.verdict || '';
    if (E.on && E.ccn !== S.ccn) E = {on: false};
    if (F.ccn !== S.ccn) { const p = S.prefill || {};       // a hospital saved before comes back filled in
      F = {ccn: S.ccn, f: p.f || [], name: p.name || '', src: p.src || '', note: p.note || '', hand: !!p.hand,
           open: p.open !== undefined ? !!p.open : !!((p.f || []).length || p.name || p.src || p.note || p.hand)}; }
    const cls = /^yes/.test(v) ? 'y' : /^no/.test(v) ? 'n' : 'm';
    const ae = root.activeElement, keep = ae && ae.id ? [ae.id, ae.selectionStart, ae.selectionEnd] : null;
    root.innerHTML = `<style>${css}</style><div class="p ${min ? 'min' : ''}">
     <div class="top"><div><h3>${esc(S.name)}</h3><div class="s">${S.n} of ${S.total} · CCN ${esc(S.ccn)}</div></div>
      <div><button data-a="back" ${S.can_back ? '' : 'disabled'} title="Go back to the hospital before, to fix what you saved">◀ Back</button><button data-a="min">${min ? '▲' : '▼'}</button></div></div>
     <button data-a="break" class="${S.on_break ? 'on' : ''}" title="Stops the clock until you type, tick a box or press a button">${S.on_break ? 'On a break (clock stopped)' : 'Take a break'}</button>
     ${waitMsg ? `<div class="row n">${esc(waitMsg)}</div>` : ''}
     ${S.saved ? `<div class="row m">Saved before (${esc(S.saved)}): change anything, then Save again</div>` : ''}
     <div class="b">
      <div class="s">${esc(S.address)}</div>
      <div class="s">Hub uses: ${esc(S.now) || 'none'} · crawler said: ${esc(S.hint) || '-'}${S.suggest ? ' (' + esc(S.suggest) + ')' : ''}</div>
      <div>${S.now ? `<button data-a="hub_site" title="Open the website the Hub has for this hospital">Open the Hub's site</button>` : ''}<button data-a="bing" title="Search the hospital's name with Bing (when Google limits searches)">Search with Bing</button></div>
      ${S.running ? `<div class="row"><b>Machine is working</b>${(S.log || []).map(l => `<div class="s">· ${esc(l)}</div>`).join('')}
        <button data-a="stop">Stop, I'll take it from here</button></div>`
        : `<button class="p1" data-a="takeover" title="On the hospital's site: the machine looks for the price link (footer, menu, Contact, site search) and the file, in this window">Take over from here</button>
           ${(S.log || []).length ? `<details><summary class="s">What the machine did</summary>${S.log.map(l => `<div class="s">· ${esc(l)}</div>`).join('')}</details>` : ''}`}
      ${S.busy && !S.running ? `<div class="row m">${esc(S.busy)}</div>` : ''}
      ${(S.path || []).length ? `<div class="row"><b>Your path${S.backtracks ? ` (${S.backtracks} step${S.backtracks > 1 ? 's' : ''} taken back)` : ''}</b>
        ${S.path.map((l, i) => `<div class="s">${i + 1}. ${esc(l)}</div>`).join('')}
        <button data-a="undo">Undo last step</button></div>` : ''}
      ${E.on ? `<div class="row"><b>Edit by hand</b>
        <label class="s">Website<input id="ew" value="${esc(E.w)}" placeholder="hospital.org"></label>
        <label class="s">Price page<input id="ep" value="${esc(E.p)}" placeholder="https://…"></label>
        <label class="s">Price file<input id="ef" value="${esc(E.f)}" placeholder="https://…"></label>
        <button class="p1" data-a="edit_save">Save edits</button><button data-a="edit_cancel">Cancel</button></div>`
      : `<div class="row"><b>Website${(S.edited || []).includes('website') ? ' (edited)' : ''}</b>${esc(S.website) || '—'}${S.shared ? ' <span class="s">(shared health-system site)</span>' : ''}${S.hpt ? `<div class="s">cms-hpt.txt: ${esc(S.hpt)}</div>` : ''}</div>
      <button data-a="website">This site is the hospital's</button><button data-a="shared">Shared system site</button>
      <div class="row"><b>Price page${(S.edited || []).includes('price_page') ? ' (edited)' : ''}</b>${esc(S.price_page) || '—'}</div>
      <button data-a="price_page">This page is the price page</button>
      <div class="row"><b>Price file${(S.edited || []).includes('file') ? ' (edited)' : ''}</b>${esc(S.file) || '—'}${S.local ? `<div class="s">Saved: data/review/downloads/${esc(S.local)}</div>` : ''}</div>
      <button data-a="edit_open" title="Type the website, price page or file yourself">Edit these by hand</button>`}
      <button data-a="pick" class="${S.picking ? 'on' : ''}">${S.picking ? 'Now click the file link…' : 'Pick the price-file link'}</button>
      <button data-a="file">This page is the file</button>
      ${(S.seen || []).length ? `<div class="row"><b>Files seen while you browsed</b>${S.seen.map(u =>
        `<div style="margin-top:3px">${u === S.file ? '✓ ' : ''}<span class="s">${esc(u.split('/').pop().slice(0, 70))}</span>
         ${u === S.file ? '' : `<button data-a="use" data-u="${esc(u)}">Use</button>`}</div>`).join('')}</div>` : ''}
      <details class="row" id="fd" ${F.open ? 'open' : ''}><summary><b style="display:inline">Findings and notes</b>
        <span class="s">${F.f.length ? F.f.length + ' marked' : 'optional'}</span></summary>
        ${(S.findings || []).map(([k, t]) => `<label class="f s"><input type="checkbox" data-f="${k}" ${F.f.includes(k) ? 'checked' : ''}>${esc(t)}</label>`).join('')}
        <input id="nn" placeholder="New name (if the name changed)" value="${esc(F.name)}">
        <input id="src" placeholder="Source: a link, or where you found it" value="${esc(F.src)}">
        <textarea id="note" rows="3" placeholder="Notes and comments: quote the source, say what you saw">${esc(F.note)}</textarea>
        <label class="f s"><input type="checkbox" id="hand" ${F.hand ? 'checked' : ''}>I also checked this by hand in my own browser</label>
      </details>
      <div style="margin-top:8px"><button class="p1" data-a="check" ${S.busy ? 'disabled' : ''}>Check</button>
        <button data-a="skip">Skip</button></div>
      ${v ? `<div class="row"><b>Machine says</b><span class="${cls}">${esc(v)}</span>
        ${r.names ? `<div class="s">File names: ${esc(r.names)}</div>` : ''}
        ${(r.locations || []).length ? `<div class="s">Location${r.locations.length > 1 ? 's (' + r.locations.length + ')' : ''}: ${esc(r.locations.slice(0, 5).join(' · '))}${r.locations.length > 5 ? ' …' : ''}</div>` : ''}
        ${(r.addresses || []).length ? `<div class="s">Address${r.addresses.length > 1 ? 'es (' + r.addresses.length + ')' : ''}:${r.addresses.slice(0, 5).map(a => `<div>· ${esc(a)}</div>`).join('')}${r.addresses.length > 5 ? `<div>… and ${r.addresses.length - 5} more</div>` : ''}</div>` : ''}
        ${r.updated || r.version ? `<div class="s">Updated: ${esc(r.updated || '—')} · Version: ${esc(r.version || '—')}</div>` : ''}
        ${(r.notes || []).slice(0, 3).map(n => `<div class="s">· ${esc(n)}</div>`).join('')}</div>` : ''}
      ${v || S.saved ? `<label class="s">Your call on the file
        <select id="fc">${Object.entries(S.checks).map(([k, t]) => `<option value="${k}" ${k === (r.suggest || S.saved_fc) ? 'selected' : ''}>${esc(t)}</option>`).join('')}</select></label>
        <div style="margin-top:6px"><button class="p1" data-a="save">Save &amp; next</button><button data-a="unsure">Not sure &amp; next</button></div>` : ''}
     </div></div>`;
    wire(keep);
  }
  function press(b) {                       // a panel button, from the window-level listener below
      const a = b.dataset.a;
      if (a === 'min') { min = !min; return draw(); }
      if (a === 'use') return act('file', b.dataset.u);
      if (a === 'save' || a === 'unsure' || a === 'skip') return act(a, form());
      if (a === 'edit_open') { E = {on: true, ccn: S.ccn, w: S.website || '', p: S.price_page || '', f: S.file || ''}; return act('resume'); }
      if (a === 'edit_cancel') { E = {on: false}; return draw(); }          // nothing sent: what was found stays
      if (a === 'edit_save') { const d = {website: E.w, price_page: E.p, file: E.f}; E = {on: false}; return act('edit', JSON.stringify(d)); }
      act(a);
  }
  function wire(keep) {
    const fd = root.getElementById('fd');
    if (fd) fd.ontoggle = () => { F.open = fd.open; keepDraft(); };    // 'toggle' doesn't travel: it stays on the element
    if (keep) { const el = root.getElementById(keep[0]);      // a redraw keeps your place while you type
      if (el) { el.focus(); try { el.setSelectionRange(keep[1], keep[2]); } catch (e) {} } }
  }
  let draftTimer = null;
  const sendDraft = () => {                // kept by the program as you type, so a new page keeps it
    clearTimeout(draftTimer); draftTimer = null;
    try { window.hptAct('draft', JSON.stringify({findings: F.f, new_name: F.name, source: F.src, note: F.note,
                                                 by_hand: F.hand, open: F.open})); } catch (e) {}
  };
  const keepDraft = sendDraft;             // at every key: a page can change at any moment
  window.addEventListener('pagehide', () => { if (draftTimer) sendDraft(); });
  const going = () => { keepDraft(); if (S.on_break) act('resume'); };       // typing or ticking ends a break
  function typed(el) {                     // the panel's text boxes and tick boxes
    const id = el.id, k = {ew: 'w', ep: 'p', ef: 'f'}[id], f = {nn: 'name', src: 'src', note: 'note'}[id];
    if (k) { E[k] = el.value; return; }
    if (f) { F[f] = el.value; return going(); }
    if (id === 'hand') { F.hand = el.checked; return going(); }
    if (el.dataset && el.dataset.f) {
      F.f = el.checked ? [...new Set([...F.f, el.dataset.f])] : F.f.filter(x => x !== el.dataset.f); going(); }
  }
  // The panel's own events are taken at the window, before any of the site's scripts can see or stop
  // them: some sites stop clicks there (ochonline.net, 2026-12-15) and the panel's buttons looked dead.
  // These listeners are added before the page's scripts run, so they come first.
  const inPanel = e => host && e.composedPath().includes(host);
  window.addEventListener('click', e => {
    if (!inPanel(e)) return;
    e.stopImmediatePropagation();
    const b = e.composedPath().find(n => n && n.tagName === 'BUTTON' && n.dataset && n.dataset.a);
    if (b && !b.disabled) { e.preventDefault(); press(b); }
  }, true);
  ['input', 'change'].forEach(t => window.addEventListener(t, e => {
    if (!inPanel(e)) return;
    e.stopImmediatePropagation();
    typed(e.composedPath()[0]);
  }, true));
  ['pointerdown', 'pointerup', 'mousedown', 'mouseup', 'keydown', 'keyup', 'keypress', 'focusin', 'focusout',
   'selectstart', 'contextmenu', 'touchstart', 'touchend', 'wheel'].forEach(t =>
    window.addEventListener(t, e => { if (inPanel(e)) e.stopImmediatePropagation(); }, true));
  window.__hptRender = s => { S = s; draw(); };
  // Record every link the person clicks, with where it sat on the page.
  document.addEventListener('click', e => {
    if (!e.isTrusted || (host && e.composedPath().includes(host))) return;
    const a = e.target.closest && e.target.closest('a[href], button');
    if (!a) return;
    const where = a.closest('footer, [class*="footer" i]') ? 'footer' : a.closest('header, [class*="header" i]') ? 'header'
      : a.closest('nav, [role="navigation"], [class*="menu" i], [class*="nav" i]') ? 'menu' : 'page';
    const text = (a.innerText || a.getAttribute('aria-label') || a.title || '').trim();
    try { window.hptAct('click', JSON.stringify({text, href: a.href || '', where})); } catch (_) {}
  }, true);
  // In pick mode, the next click on a link is captured, not followed.
  document.addEventListener('click', e => {
    // Only the person's own clicks: a site's script "clicking" a hidden link to start a download is let through.
    if (!S.picking || !e.isTrusted || (host && e.composedPath().includes(host))) return;
    const a = e.target.closest && e.target.closest('a[href]');
    if (!a) return;
    const href = (a.getAttribute('href') || '').trim();
    // A button whose link is '#' or javascript: works through the site's own script: let it run,
    // and the download it starts is caught instead.
    if (!href || href.startsWith('#') || /^javascript:/i.test(href)) return;
    e.preventDefault(); e.stopPropagation(); act('picked', a.href);
  }, true);
  const mount = async () => {
    host = document.createElement('div'); root = host.attachShadow({mode: 'open'});
    document.documentElement.appendChild(host);
    try { S = await window.hptAct('state', location.href); } catch (e) {}
    draw();
  };
  // The panel shows once the page has finished loading. A slow site (ochonline.net took 35 s) can't
  // answer clicks while it loads, so a panel shown earlier looked dead. If 'load' never comes (a page
  // that keeps loading), it shows 45 s after the page's content arrived.
  let mounted = false;
  const go = () => { if (!mounted) { mounted = true; mount(); } };
  if (document.readyState === 'complete') go();
  else {
    window.addEventListener('load', go, {once: true});
    const later = () => setTimeout(go, 45000);
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', later, {once: true}); else later();
  }
})();
"""


FIND_LINK_JS = r"""f => {
  const norm = u => (u || '').split('#')[0].replace(/\/$/, '').toLowerCase();
  const a = [...document.querySelectorAll('a[href]')].find(a => norm(a.href) === norm(f));
  if (!a) return null;
  const where = a.closest('footer, [class*="footer" i]') ? 'footer' : a.closest('header, [class*="header" i]') ? 'header'
    : a.closest('nav, [role="navigation"], [class*="menu" i], [class*="nav" i]') ? 'menu' : 'page';
  return {text: (a.innerText || a.getAttribute('aria-label') || a.title || '').trim().slice(0, 80), where};
}"""


def step_label(x: dict) -> str:
    """One line for a path step, e.g. 'Price Transparency (footer) → nwmrmc.org/price.html'."""
    if x["kind"] == "search engine":
        return "Web search" + (f": {x['search_words']}" if x.get("search_words") else "")
    if x["kind"] == "site search":
        return f"Site search: {x.get('search_words', '')}"
    where = f" ({x['via_where']})" if x.get("via_where") else ""
    who = " [machine]" if x.get("by") == "machine" else ""
    target = "file" if x["kind"] == "file" else (x["host"] + up.urlparse(x["url"]).path)[:60]
    return (f"{x['via_text']}{where} → {target}" if x.get("via_text") else target) + who


def browser_session(context, page):
    """A requests session carrying this window's cookies and user agent, for reading a file the
    reviewer picked on a site that refuses the crawler."""
    s = http.session(retries=1)
    try:
        s.headers["User-Agent"] = page.evaluate("navigator.userAgent")
    except Exception:  # noqa: BLE001
        pass
    for c in context.cookies():
        s.cookies.set(c["name"], c["value"], domain=c.get("domain", ""), path=c.get("path", "/"))
    return s


def run(assist: Assist, headless: bool = False, chrome: bool = False, profile: Path = PROFILE, script=None,
        give_up_after: float = 0, step_delay: float = 0.8):
    """Open the window and go through the hospitals. `script` (tests only) stands in for the person:
    it is called with the page whenever the window is idle."""
    from playwright.sync_api import sync_playwright

    pending: list[tuple] = []
    gen = [0]     # which hospital an event belongs to: events from the one before are dropped
    import faulthandler
    dbg_path = (assist.out.parent if assist.out else rh.REVIEW_DIR) / "window-debug.log"
    dbg_path.parent.mkdir(parents=True, exist_ok=True)
    dbg = dbg_path.open("a", encoding="utf-8", buffering=1)

    def log(msg: str) -> None:
        """window-debug.log: what the window did and when, to find where it gets stuck."""
        try:
            dbg.write(f"{dt.datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")
        except Exception:  # noqa: BLE001
            pass
    log(f"--- session: {len(assist.hs)} hospitals")

    def queue(action, arg):
        pending.append((action, arg, gen[0]))

    def on_act(source, action, arg):
        if action == "draft":     # typed so far: kept at once, no redraw
            try:
                assist.set_draft(json.loads(arg))
            except (ValueError, TypeError):
                pass
            return assist.state()
        if action not in ("state",):
            log(f"panel: {action} {str(arg)[:120]}")
        if action == "click":     # recorded at once: the page may be leaving
            assist.resume()
            c = json.loads(arg)
            assist.clicked(c.get("text", ""), c.get("href", ""), c.get("where", ""))
            return assist.state()
        if action != "state":
            queue(action, arg)
        if action == "pick":
            assist.picking = not assist.picking
        if action == "stop":
            assist.stop = True
        return assist.state()

    with sync_playwright() as p:
        profile.mkdir(parents=True, exist_ok=True)
        ctx = p.chromium.launch_persistent_context(str(profile), headless=headless, accept_downloads=True,
                                                   channel="chrome" if chrome else None, no_viewport=not headless)
        ctx.expose_binding("hptAct", on_act)
        ctx.add_init_script(PANEL_JS)

        def on_download(d):
            queue("download", d)

        def on_response(r):
            # Watch what the person's browsing loads; flag anything that looks like a price file.
            try:
                if looks_like_price_file(r.url, r.headers):
                    queue("seen", r.url)
            except Exception:  # noqa: BLE001
                pass

        ctx.on("response", on_response)

        def keep_files_out_of_tabs(route):
            """A price file opened as a page (a CSV or JSON link the browser shows as text) can be hundreds
            of megabytes; drawing it froze the tab and the panel with it (Ozark, 2026-12-15). Such a page
            is replaced by a short note, and its link becomes the price file: Check reads its start."""
            req = route.request
            try:
                if req.is_navigation_request() and req.resource_type == "document":
                    try:                                  # a file the server sends as a download is left alone
                        head = route.fetch(method="HEAD", timeout=15000)
                        h = {k.lower(): v.lower() for k, v in head.headers.items()}
                        if head.ok and ("attachment" in h.get("content-disposition", "")
                                        or not re.search(r"text/|json", h.get("content-type", "text/"))):
                            return route.continue_()
                    except Exception:  # noqa: BLE001  (no answer to HEAD: show the note, to be safe)
                        pass
                    queue("file", req.url)
                    return route.fulfill(status=200, content_type="text/html; charset=utf-8", body=FILE_STUB.format(
                        url=html.escape(req.url), name=html.escape(up.unquote(req.url.split("?")[0].rsplit("/", 1)[-1]))))
            except Exception:  # noqa: BLE001
                pass
            try:
                route.continue_()
            except Exception:  # noqa: BLE001
                pass

        for pattern in ("**/*.csv", "**/*.csv?*", "**/*.json", "**/*.json?*"):   # matched in the browser:
            ctx.route(pattern, keep_files_out_of_tabs)                          # other requests never wait on Python

        helper = {"next": False, "pages": set()}

        def read_hpt_in_tab(domain, back_to):
            """cms-hpt.txt through the browser, in a tab of its own that is closed again."""
            import watch_browser as wb
            helper["next"] = True
            tab = ctx.new_page()
            try:
                got, tried = wb.read_hpt_in(tab, domain)
            finally:
                tab.close()
                helper["next"] = False
                try:
                    back_to.bring_to_front()
                except Exception:  # noqa: BLE001
                    pass
            if got:
                return got
            return {"domain": {"domain": domain, "access_issue": "; ".join(tried) or "not found", "source": ""},
                    "entries": []}

        def in_background(fn, pg):
            """Slow work off the window's thread: the window and its buttons keep working meanwhile."""
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(max_workers=1) as ex:
                fut = ex.submit(fn)
                while not fut.done():
                    try:
                        pg.wait_for_timeout(200)
                    except Exception:  # noqa: BLE001  (tab closed)
                        ctx.pages[0].wait_for_timeout(200) if ctx.pages else time.sleep(0.2)
                return fut.result()

        def watch_nav(pg):
            if helper["next"]:          # a helper tab (cms-hpt.txt): not part of the person's path
                helper["pages"].add(id(pg))
                return
            pg.on("framenavigated", lambda fr: fr == pg.main_frame and queue("nav", (fr.url, "")))
            # A link that opens a new tab: the tab has often loaded its first page before we see it,
            # so record that page now, and again once it has its final address.
            if pg.url.startswith("http"):
                queue("nav", (pg.url, ""))
            pg.once("domcontentloaded", lambda: queue("nav", (pg.url, "")))
            try:
                opener = pg.opener()
            except Exception:  # noqa: BLE001
                opener = None
            if opener is not None:
                # Closing the tab and carrying on in the one before it is like going back.
                def back_to_opener(_p=pg, _o=opener):
                    if not _o.is_closed() and _o.url.startswith("http"):
                        queue("nav", (_o.url, ""))
                pg.on("close", lambda _pg: back_to_opener())

        ctx.on("page", watch_nav)
        ctx.on("page", lambda pg: pg.on("download", on_download))
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page.on("download", on_download)
        watch_nav(page)

        def push():
            for pg in ctx.pages:
                try:
                    pg.evaluate("s => window.__hptRender && window.__hptRender(s)", assist.state())
                except Exception:  # noqa: BLE001  (page navigating or closed)
                    pass

        def busy(msg):
            assist.busy = msg
            push()

        while assist.i < len(assist.hs):
            # A clean start for each hospital: close the tabs the one before opened (Take over reads the
            # newest tab, so an old one left open made it read the hospital before), and drop the events
            # still on their way from them (a late price-file response filled in the old file).
            if page.is_closed():
                page = next((pg for pg in ctx.pages if not pg.is_closed()), None) or ctx.new_page()
                page.on("download", on_download)
            for pg in list(ctx.pages):
                if pg is not page and not pg.is_closed():
                    try:
                        pg.close()
                    except Exception:  # noqa: BLE001
                        pass
            try:
                page.wait_for_timeout(150)          # let the closing tabs' last events arrive, then drop them
            except Exception:  # noqa: BLE001
                pass
            gen[0] += 1
            pending.clear()
            log(f"hospital {assist.i + 1}: {assist.h['ccn']} {assist.h.get('name', '')} -> {assist.start_url()[:120]}")
            try:
                page.goto(assist.start_url(), wait_until="domcontentloaded", timeout=45000)
            except Exception:  # noqa: BLE001  (the reviewer can still type an address)
                pass
            moved = False
            t0 = time.monotonic()
            while not moved:
                if rh.STOP.is_set():      # q + Enter in the terminal: end the session, keep what is saved
                    try:
                        ctx.close()
                    except Exception:  # noqa: BLE001
                        pass
                    return
                if give_up_after and time.monotonic() - t0 > give_up_after:
                    raise TimeoutError(f"stuck on {assist.h['ccn']}: {assist.state()}")
                if not ctx.pages:
                    return
                if not pending and script:
                    script(page)
                    page.wait_for_timeout(100)
                    continue
                if not pending:
                    page.wait_for_timeout(200) if not page.is_closed() else ctx.pages[0].wait_for_timeout(200)
                    continue
                action, arg, g = pending.pop(0)
                if g != gen[0]:
                    continue
                log(f"do: {action} ({assist.h['ccn']}) {str(arg)[:100] if action in ('nav', 'seen', 'file') else ''}")
                # Stuck for 30 s on one action? Write where the program is to the log, again every 30 s.
                faulthandler.dump_traceback_later(30, repeat=True, file=dbg)
                if action not in ("break", "seen", "nav", "download", "picked"):
                    assist.resume()        # doing something ends a break ('resume': typing or ticking a note)
                assist.tick()
                t_action = time.monotonic()
                cur = next((pg for pg in reversed(ctx.pages) if not pg.is_closed()), page)
                if action == "takeover":
                    import watch_browser as wb
                    assist.running, assist.stop, assist.log = True, False, []
                    push()

                    def narrate(msg, _a=assist):
                        _a.log.append(msg)
                        push()
                    pol = wb.WatchPolite.attach(ctx, cur, narrate, lambda: assist.stop, delay=step_delay)
                    try:   # start from the page the person is on (e.g. this hospital's page on a system site)
                        site = rh.read_site(pol, assist.h, domain_of(cur.url), home_url=cur.url)
                        assist.took_over(site)
                        if assist.file:
                            assist.reached_file(assist.file, "found by the machine")
                        if assist.file:
                            narrate("Checking the file…")
                            assist.browser_sess = browser_session(ctx, cur)
                            assist.check()
                            narrate("Done: " + assist.result.get("verdict", ""))
                        else:
                            narrate("No price file found; over to you")
                    except wb.WatchPolite.Closed:
                        assist.log.append("Stopped; over to you")
                    except Exception as e:  # noqa: BLE001
                        assist.log.append(f"Stopped on an error: {type(e).__name__}: {str(e)[:120]}")
                    assist.running, assist.stop = False, False
                    assist.machine += time.monotonic() - t_action
                    pending[:] = [x for x in pending if x[0] in ("picked", "seen")]
                if action == "shared":
                    assist.shared = True
                    action = "website"
                if action == "website":
                    busy("Reading cms-hpt.txt…")
                    assist.browser_sess = browser_session(ctx, cur)
                    assist.lookup_website(arg, read=lambda d: read_hpt_in_tab(d, cur))
                elif action == "price_page":
                    assist.price_page = arg
                elif action == "download":
                    d = arg
                    name = re.sub(r"[^\w.\- ]", "_", d.suggested_filename or "download")
                    path = DOWNLOADS / f"{assist.h['ccn']}_{name}"
                    busy(f"Saving your download as {path.name}…")
                    try:
                        DOWNLOADS.mkdir(parents=True, exist_ok=True)
                        d.save_as(path)
                        assist.local, assist.local_url = path, d.url if d.url.startswith("http") else ""
                    except Exception as e:  # noqa: BLE001
                        assist.log.append(f"Could not save the download: {type(e).__name__}")
                    assist.reached_file(d.url if d.url.startswith("http") else str(path.name))
                    if d.url.startswith("http"):
                        assist.file, assist.picking = d.url, False
                        assist.website = assist.website or domain_of(cur.url)
                    elif assist.local:
                        assist.file, assist.picking = assist.local.name, False
                elif action == "nav":
                    assist.navigated(*arg)
                elif action == "undo":
                    assist.undo_step()
                elif action == "seen":
                    assist.saw(arg)
                elif action in ("picked", "file"):
                    assist.file, assist.picking = arg, False
                    assist.reached_file(arg)
                    assist.website = assist.website or domain_of(cur.url if action == "picked" else arg)
                elif action == "check":
                    busy("Reading the start of the file…")
                    assist.browser_sess = browser_session(ctx, cur)
                    in_background(assist.check, cur)
                    assist.machine += time.monotonic() - t_action
                elif action in ("save", "unsure"):
                    d = json.loads(arg) if arg and arg.startswith("{") else {}
                    try:   # the link to the file on this page, if any (the person may have only hovered it)
                        link = cur.evaluate(FIND_LINK_JS, assist.file) if assist.file else None
                    except Exception:  # noqa: BLE001
                        link = None
                    assist.confirm_file(link)
                    assist.mark(d)
                    assist.save(assist.decision(d.get("file_check", "none"), d.get("note", ""), unsure=action == "unsure"),
                                explicit=True)
                    assist.next()
                    moved = True
                elif action == "skip":
                    assist.mark(json.loads(arg) if arg and arg.startswith("{") else {})
                    assist.skipped()
                    assist.next()
                    moved = True
                elif action in ("hub_site", "bing"):
                    # Google limits searches after a while (bot checks): start from the Hub's site, or Bing
                    url = assist.hub_url() if action == "hub_site" else assist.search_url("bing")
                    if url:
                        try:
                            cur.goto(url, wait_until="domcontentloaded", timeout=45000)
                        except Exception:  # noqa: BLE001
                            pass
                elif action == "back":
                    assist.back()
                    moved = True
                elif action == "break":
                    assist.take_break()
                elif action == "edit":
                    assist.edit(json.loads(arg) if arg and arg.startswith("{") else {})
                faulthandler.cancel_dump_traceback_later()
                assist.busy = ""
                if not moved:
                    assist.tick()          # notes the moment a file was found by this action
                push()
        push()
        if not headless and not script:
            try:
                ctx.pages[0].wait_for_timeout(1500)
            except Exception:  # noqa: BLE001
                pass
        ctx.close()


PRICE_EXT = re.compile(r"\.(csv|json|zip|xlsx?|txt|gz)(\?|$)", re.I)
TEXT_FILE = re.compile(r"^https?://[^?]+\.(csv|json)(\?|$)", re.I)     # files a browser would draw as text
FILE_STUB = """<!doctype html><html><head><title>Price file: {name}</title></head>
<body style="font:15px system-ui;margin:40px;max-width:640px;line-height:1.5">
<h2>Price file found: {name}</h2>
<p>This link is set as the price file in the panel. It isn't opened here, because a price file can be
hundreds of megabytes and drawing it as text freezes the browser.</p>
<p>Press <b>Check</b> in the panel to read its start, or <b>Back</b> in the browser to return to the page.</p>
<p style="word-break:break-all;color:#555">{url}</p></body></html>"""


def looks_like_price_file(url: str, headers: dict) -> bool:
    """A response the browser loaded that is probably a hospital price file (not the site's own
    scripts or data): a download of a data file, or a CSV/ZIP, or anything named like standard charges."""
    if not url.startswith("http"):
        return False
    low = up.unquote(url).lower()
    ctype = headers.get("content-type", "").lower()
    disp = headers.get("content-disposition", "").lower()
    named = bool(re.search(r"standard[_-]?charges|chargemaster|charge[_-]?master|machine[_-]?readable", low + disp))
    if "attachment" in disp and (PRICE_EXT.search(disp.split("filename")[-1]) or named):
        return True
    if any(t in ctype for t in ("text/csv", "application/zip", "application/x-zip", "spreadsheetml", "ms-excel")):
        return True
    return named and ("json" in ctype or bool(PRICE_EXT.search(low)))


def write_semi_auto(rows, path: Path) -> None:
    """semi-auto/results.csv: the hospitals checked in the review window (alone or as well as by hand)."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(r for r in rows if method_of(r) in (SEMI, BOTH))


UNSETTLED = ("couldn't check", "no file found", "deferred")


def priority_queue(rows: list[dict], per_result: int) -> list[dict]:
    """Every hospital the audit couldn't settle first (by state), then a sample of each result it did
    settle, to see whether the window confirms them. The sample is drawn the same way every time, so
    hospitals already done keep counting towards it."""
    import random
    rng = random.Random(42)
    first = sorted((r for r in rows if r["audit"] in UNSETTLED), key=lambda r: (r["state"], r["name"]))
    sample = []
    for outcome in sorted({r["audit"] for r in rows} - set(UNSETTLED)):
        group = sorted((r for r in rows if r["audit"] == outcome), key=lambda r: r["ccn"])
        rng.shuffle(group)
        sample += group[:per_result]
    return first + sorted(sample, key=lambda r: (r["state"], r["name"]))


def skipped_in_window(skips: Path = SKIPS) -> set[str]:
    out = set()
    if skips.exists():
        for line in skips.read_text(encoding="utf-8").splitlines():
            try:
                out.add(str(json.loads(line).get("ccn", "")).zfill(6))
            except ValueError:
                pass
    return out


def make_batches(queue: list[dict], size: int, run: str, sample: int) -> dict:
    """Numbered batches of the queue, in order (unsettled hospitals first, then the sample)."""
    batches, hospitals = {}, {}
    for i, r in enumerate(queue):
        n = i // size + 1
        part = "couldn't be settled automatically" if r["audit"] in UNSETTLED else "sample of settled results"
        batches.setdefault(str(n), []).append(r["ccn"])
        hospitals[r["ccn"]] = {"batch": n, "name": r["name"], "state": r["state"], "audit": r["audit"], "part": part}
    return {"run": run, "batch_size": size, "sample_per_result": sample, "made_on": dt.date.today().isoformat(),
            "batch_count": len(batches), "hospitals": hospitals, "batches": batches}


def load_batches(folder: Path, queue: list[dict], size: int, run: str, sample: int, remake: bool = False) -> dict:
    """runs/<RUN>/batches.json. Made once and then kept, so a batch number always means the same
    hospitals; --rebatch makes it again (after a re-run of the audit, say)."""
    path = folder / "batches.json"
    if path.exists() and not remake:
        return json.loads(path.read_text(encoding="utf-8"))
    b = make_batches(queue, size, run, sample)
    path.write_text(json.dumps(b, indent=1), encoding="utf-8")
    print(f"Made {b['batch_count']} batches of {size} -> {path}")
    return b


def batch_progress(b: dict, done: set[str]) -> list[tuple[int, int, int, str]]:
    """(batch, done, total, what it holds) for each batch."""
    out = []
    for n, ccns in sorted(b["batches"].items(), key=lambda kv: int(kv[0])):
        parts = {b["hospitals"][c]["part"] for c in ccns}
        states = sorted({b["hospitals"][c]["state"] for c in ccns})
        what = " + ".join(sorted(parts)) + f" ({', '.join(states[:4])}{' ...' if len(states) > 4 else ''})"
        out.append((int(n), sum(c in done for c in ccns), len(ccns), what))
    return out


def done_semi_auto(out: Path = OUT) -> set[str]:
    if not out.exists():
        return set()
    with out.open(newline="", encoding="utf-8") as f:
        return {r["ccn"].zfill(6) for r in csv.DictReader(f) if method_of(r) in (SEMI, BOTH)}


def hospitals_to_review(ccns=None, verdicts=("needs a person", "blocked: check in a browser")) -> list[dict]:
    rows = []
    if rh.OUT.exists():
        with rh.OUT.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
    if ccns:
        have = {r["ccn"]: r for r in rows}
        extra = [dict(h, website_now=h.get("hpt_txt_domain", "")) for h in rh.unsure_hospitals(set(ccns))
                 if h["ccn"] not in have]
        return [have[c] for c in ccns if c in have] + extra
    done = rh.reviewed_by_hand()
    return [r for r in rows if r["auto_verdict"] in verdicts and r["ccn"] not in done]


def files_to_hand_off(folder: Path) -> list[tuple[str, Path]]:
    """(CCN, file) for files named <CCN>_anything, or kept in a folder named <CCN>."""
    out = []
    for p in sorted(Path(folder).rglob("*")):
        if not p.is_file():
            continue
        m = re.match(r"^([0-9A-Z]{6})(?=[_\-. ])", p.name) or re.fullmatch(r"[0-9A-Z]{6}", p.parent.name)
        if m:
            out.append((m.group(1) if m.re.pattern.startswith("^") else m.group(0), p))
    return out


def typed_path(text: str, website: str, file_url: str = "") -> list[dict]:
    """A path the person typed, for a site that blocks the review window (AdventHealth's Akamai
    'Access Denied'): 'Billing (menu) > Price Estimates (page) > Standard Charges (page)'. Each
    part is the words of a link, optionally with where it sat; the last part is the file's link."""
    home = f"https://{website}/" if website else ""
    steps = [{"url": home, "host": website, "title": "", "kind": "page", "via_text": "", "via_where": "",
              "by": "you (typed)"}]
    parts = [x.strip() for x in re.split(r"\s*>\s*", text or "") if x.strip()]
    for i, part in enumerate(parts):
        m = re.match(r"^(.*?)\s*\((header|menu|footer|page|nav|navigation|top|bottom|sidebar)\)\s*$", part, re.I)
        words, where = (m.group(1), m.group(2).lower()) if m else (part, "")
        where = {"nav": "menu", "navigation": "menu", "sidebar": "menu", "top": "header", "bottom": "footer"}.get(where, where)
        last = i == len(parts) - 1
        steps.append({"url": file_url if last else "", "host": (up.urlparse(file_url).hostname or website or "").lower()
                      .removeprefix("www.") if last else website, "title": "", "kind": "file" if last else "page",
                      "via_text": words, "via_where": where, "by": "you (typed)"})
    return steps


def hand_off(pairs, reviewer: str = "", website: str = "", url: str = "", out: Path = OUT, path_text: str = "",
             note: str = "", marks: dict | None = None) -> list[dict]:
    """Check files the person downloaded and record a decision for each hospital."""
    rows = []
    eins = rh.load_eins()
    for ccn, path in pairs:
        hs = hospitals_to_review([ccn])
        if not hs:
            print(f"  {path.name}: CCN {ccn} not found in the catalog; skipped", file=sys.stderr)
            continue
        a = Assist(hs, reviewer, eins, out=out, method=HAND)
        a.mark(marks or {})
        a.website = website.lower().removeprefix("https://").removeprefix("http://").removeprefix("www.").split("/")[0]
        r = a.check_local(path, url)
        if path_text:
            a.path = typed_path(path_text, a.website, url or path.name)
        row = a.decision(r["suggest"], "; ".join(x for x in (note, f"file provided by the reviewer: {path.name}") if x),
                         unsure=not a.website)
        a.save(row)
        rows.append(row)
        print(f"  {ccn} {hs[0].get('name', '')[:40]:40} {r['verdict']}")
    return rows


SHEET_COLS = ["ccn", "name", "state", "hub_website", "why", "see_on_site",
              "website", "file_url", "downloaded_file", "links_clicked", "findings", "new_name", "source", "note",
              "prefilled"]
FILL_IN = ["website", "file_url", "downloaded_file", "links_clicked", "findings", "new_name", "source", "note"]
SHEET_TAG = "from the manual sheet"


def read_sheet_rows(path: Path) -> list[dict]:
    """The sheet as saved by Excel (UTF-8 or Windows encoding), with CCNs given back their leading zeros."""
    raw = Path(path).read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", errors="replace")
    rows = list(csv.DictReader(text.splitlines()))
    for r in rows:
        r["ccn"] = (r.get("ccn") or "").strip().zfill(6)
        for k in FILL_IN:
            r[k] = (r.get(k) or "").strip()
    return [r for r in rows if r["ccn"].strip("0")]


def write_sheet(manual_csv: Path | None, sheet: Path, extra: list[dict] = ()) -> tuple[int, int]:
    """manual-sheet.csv: the manual list with empty columns to fill in, plus any extra rows (already
    holding a file link, marked prefilled). Rows already in the sheet are kept as they are."""
    todo = []
    if manual_csv and Path(manual_csv).exists():
        with Path(manual_csv).open(newline="", encoding="utf-8-sig") as f:
            todo = [{k: r.get(k, "") for k in SHEET_COLS} | {k: "" for k in FILL_IN} for r in csv.DictReader(f)]
    todo += list(extra)
    kept = {r["ccn"]: r for r in read_sheet_rows(sheet)} if Path(sheet).exists() else {}
    rows, added, seen = [], 0, set()
    for r in todo:
        c = r["ccn"].zfill(6)
        if c in seen:
            continue
        seen.add(c)
        if c in kept:
            rows.append(kept.pop(c))
        else:
            rows.append(dict(r, ccn=c))
            added += 1
    rows += kept.values()                         # filled in before, no longer on the list: keep them
    with Path(sheet).open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=SHEET_COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    return len(rows), added


def rows_on_host(audit_csv: Path, host: str) -> list[dict]:
    """Unsettled hospitals whose price file is on this host, with the file link filled in: for a
    vendor the crawler can't read (apps.para-hcfs.com's certificate) but a browser can."""
    with Path(audit_csv).open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    out = []
    for r in rows:
        url = r.get("file_checked", "")
        if r.get("audit") in ("confirmed", "out of date") or domain_of(url) != host.lower().removeprefix("www."):
            continue
        out.append({"ccn": r["ccn"], "name": r["name"], "state": r["state"], "hub_website": r.get("hub_website", ""),
                    "why": r.get("detail", "")[:200], "see_on_site": "https://moqri-lab.org/hospitals/?q=" + r["ccn"],
                    "website": r.get("website_found") or r.get("hub_website", ""), "file_url": url,
                    "downloaded_file": "", "links_clicked": "", "note": "", "prefilled": "yes"})
    return sorted(out, key=lambda x: (x["state"], x["name"]))


def find_download(name: str, folder: Path) -> Path | None:
    """The downloaded file: a full path, or a name in the folder. 'x (1).csv' counts as 'x.csv';
    the newest wins."""
    if not name:
        return None
    p = Path(name).expanduser()
    if p.is_absolute() or p.parent != Path("."):
        return p if p.is_file() else None
    want = re.sub(r" \(\d+\)(?=\.[^.]+$|$)", "", p.name).lower()
    hits = [x for x in Path(folder).expanduser().rglob("*") if x.is_file() and
            re.sub(r" \(\d+\)(?=\.[^.]+$|$)", "", x.name).lower() == want]
    return max(hits, key=lambda x: x.stat().st_mtime) if hits else None


PRICE_FILE = re.compile(r"\.(csv|json|txt)$", re.I)


class Downloads:
    """The files in the downloads folder, so a file whose name the link doesn't give (a link like
    Reports.aspx?dbName=...) can be matched to its hospital by the name inside it."""

    def __init__(self, folder: Path):
        self.folder, self._text, self.claimed = Path(folder).expanduser(), None, set()

    def text(self) -> dict[Path, str]:
        if self._text is None:
            self._text = {}
            for p in self.folder.rglob("*") if self.folder.exists() else []:
                if p.is_file() and PRICE_FILE.search(p.name):
                    try:
                        with p.open("rb") as f:
                            self._text[p] = http.decode_text(f.read(65536)).lower()
                    except OSError:
                        pass
        return self._text

    def by_content(self, hospital_name: str) -> Path | None:
        from find_websites import name_shown
        hits = [p for p, t in self.text().items() if p not in self.claimed and "hospital_name" in t
                and name_shown(t, hospital_name)]          # only CMS-template files, which carry hospital_name
        return max(hits, key=lambda x: x.stat().st_mtime) if len(hits) == 1 else None


def from_sheet(sheet: Path, downloads: Path, reviewer: str = "", out: Path = OUT, redo: bool = False) -> dict:
    """Save a decision for every filled-in row of the sheet. A row with a file is checked like --file;
    a row with only a note (no file found, site blocked) is saved as having no file. A prefilled row
    whose file isn't downloaded yet is left for next time without a fuss."""
    done = {}
    if out.exists() and not redo:
        with out.open(newline="", encoding="utf-8") as f:
            done = {r["ccn"]: r for r in csv.DictReader(f) if SHEET_TAG in r.get("notes", "")}
    got = {"saved": [], "already": [], "missing": [], "empty": 0, "waiting": 0}
    dl = Downloads(downloads)
    for r in read_sheet_rows(sheet):
        prefilled = (r.get("prefilled") or "").strip().lower() == "yes"
        touched = any(r[k] for k in ("downloaded_file", "links_clicked", "findings", "new_name", "source", "note"))
        marks = {"findings": r["findings"], "new_name": r["new_name"], "source": r["source"]}
        if not any(r[k] for k in FILL_IN):
            got["empty"] += 1
            continue
        c = r["ccn"]
        if c in done:
            got["already"].append(c)
            continue
        name = r["downloaded_file"] or up.unquote(up.urlparse(r["file_url"]).path.rsplit("/", 1)[-1])
        note = "; ".join(x for x in (r["note"], SHEET_TAG) if x)
        if r["downloaded_file"] or r["file_url"]:
            path = find_download(name, downloads)
            if path and not r["downloaded_file"] and not PRICE_FILE.search(path.name) and not path.suffix == ".zip":
                path = None                       # 'Reports.aspx' is the link, not the file
            if not path and not r["downloaded_file"]:
                path = dl.by_content(r.get("name", ""))
            if not path:
                if prefilled and not touched:
                    got["waiting"] += 1
                    continue
                got["missing"].append((c, name))
                print(f"  {c} {r.get('name', '')[:40]:40} can't find '{name}' in {downloads}; "
                      "put the file's name in downloaded_file", file=sys.stderr)
                continue
            dl.claimed.add(path)
            got["saved"] += hand_off([(c, path)], reviewer, r["website"], r["file_url"], out=out,
                                     path_text=r["links_clicked"], note=note, marks=marks)
        else:
            hs = hospitals_to_review([c])
            if not hs:
                print(f"  {c}: not found in the catalog; skipped", file=sys.stderr)
                continue
            a = Assist(hs, reviewer, out=out, method=HAND)
            a.mark(marks)
            a.website = r["website"].lower().removeprefix("https://").removeprefix("http://") \
                .removeprefix("www.").split("/")[0]
            a.how = "your own browser"
            if r["links_clicked"]:
                a.path = typed_path(r["links_clicked"], a.website)
            no_file = not a.findings or FINDINGS["no_price_page"] in a.findings
            row = a.decision("none" if no_file else "", note, unsure=not a.website)   # a label alone says nothing of the file
            a.save(row)
            got["saved"].append(row)
            print(f"  {c} {hs[0].get('name', '')[:40]:40} no file: {r['note'][:40]}")
    return got


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--manual-sheet", metavar="RUN",
                    help="make (or top up) manual-sheet.csv from that run's next-manual.csv, to fill in as you go")
    ap.add_argument("--from-sheet", metavar="CSV", help="save a decision for every filled-in row of a manual sheet")
    ap.add_argument("--downloads", default="~/Downloads", help="with --from-sheet: where your browser saves files")
    ap.add_argument("--host", default="", help="with --manual-sheet: also add every unsettled hospital whose price file "
                    "is on this host, with its file link filled in (e.g. apps.para-hcfs.com)")
    ap.add_argument("--ccn", nargs="*", help="these CCNs (from the queue, or the catalog if not in it)")
    ap.add_argument("--from-audit", metavar="RUN", default="",
                    help="the hospitals an audit run sent on to the semi-automatic stage ('main' or a --run name)")
    ap.add_argument("--state", default="", help="with --from-audit: only one state, e.g. GA")
    ap.add_argument("--every", action="store_true", help="with --from-audit: every hospital in that run (confirmed "
                    "ones too), not only those the audit couldn't settle; skips those already done in the window")
    ap.add_argument("--sample", type=int, default=0, help="with --every: first every hospital the audit couldn't "
                    "settle, then this many picked at random (the same each time) from each result it did settle")
    ap.add_argument("--batch", type=int, nargs="+", default=[], help="with --from-audit: run these numbered "
                    "batches of the queue (unsettled hospitals first, then a sample of settled ones), e.g. --batch 1 6")
    ap.add_argument("--batches", action="store_true", help="with --from-audit: list the batches and how far each got")
    ap.add_argument("--batch-size", type=int, default=25, help="hospitals per batch when the batches are made (25)")
    ap.add_argument("--rebatch", action="store_true", help="make the batches again (batch numbers change)")
    ap.add_argument("--all", action="store_true", help="every hospital in the queue not yet decided, not only unsure ones")
    ap.add_argument("--reviewer", default="", help="your GitHub name, saved with each decision")
    ap.add_argument("--chrome", action="store_true", help="use your installed Google Chrome")
    ap.add_argument("--redo", action="store_true", help="with --ccn: include hospitals already saved")
    ap.add_argument("--start", choices=["search", "hub", "bing", "site"], default="search",
                    help="open each hospital with a Google search of its name (default), the website the Hub has "
                         "(hub), a Bing search (bing), or the crawler's best website (site)")
    ap.add_argument("--step-delay", type=float, default=0.8,
                    help='seconds between the machine\'s steps after "Take over from here", so you can follow them')
    ap.add_argument("--hand-off", metavar="FOLDER",
                    help="check price files you already downloaded: name each <CCN>_... or put it in a folder named <CCN>")
    ap.add_argument("--file", help="check one file you downloaded (with --ccn and, if you know them, --url and --website)")
    ap.add_argument("--url", default="", help="with --file: where you got it")
    ap.add_argument("--website", default="", help="with --file: the hospital's website you confirmed")
    ap.add_argument("--path", default="", help='with --file: the links you followed in your own browser, e.g. '
                    '"Billing (menu) > Price Transparency (page) > Standard Charges file". Where: header, menu, footer, page.')
    ap.add_argument("--note", default="", help="with --file: a note saved with the decision")
    a = ap.parse_args(argv)
    if a.manual_sheet:
        import audit_hub as ah
        folder = rh.REVIEW_DIR if a.manual_sheet == "main" else ah.run_dir(a.manual_sheet)
        if not (folder / "next-manual.csv").exists() and not a.host:
            print(f"No {folder / 'next-manual.csv'} yet. Run: python scripts/audit_hub.py --run {a.manual_sheet} --stage-lists")
            return
        sheet = folder / "manual-sheet.csv"
        extra = rows_on_host(folder / "audit.csv", a.host) if a.host else []
        if a.host:
            print(f"{len(extra)} unsettled hospitals with their price file on {a.host}")
        n, added = write_sheet(folder / "next-manual.csv", sheet, extra)
        print("Findings you can put in the findings column (separate several with ;), by short name or the start of "
              "their words:\n" + "\n".join(f"  {k:15} {t}" for k, t in FINDINGS.items()))
        print(f"{sheet}: {n} hospitals ({added} new). Fill in the columns website to note, save as CSV, then:\n"
              f"  python scripts/assist_review.py --from-sheet \"{sheet}\" --reviewer {a.reviewer or '<you>'}")
        return
    if a.from_sheet:
        downloads = Path(a.downloads).expanduser()
        got = from_sheet(Path(a.from_sheet), downloads, a.reviewer, redo=a.redo)
        print(f"{len(got['saved'])} saved, {len(got['already'])} already saved before (--redo to redo), "
              f"{len(got['missing'])} files not found in {downloads}, {got['empty'] + got['waiting']} rows not done yet.")
        return
    if a.hand_off or a.file:
        pairs = files_to_hand_off(Path(a.hand_off)) if a.hand_off else [(a.ccn[0], Path(a.file))] if a.ccn else []
        if not pairs:
            print("No files found. Name each file <CCN>_..., put it in a folder named <CCN>, or use --file with --ccn.")
            return
        rows = hand_off(pairs, a.reviewer, a.website, a.url, path_text=a.path, note=a.note)
        print(f"{len(rows)} decision(s) saved in {OUT}. Apply: python scripts/apply_review.py {OUT.relative_to(rh.ROOT)}")
        return
    if a.from_audit:
        import audit_hub as ah
        path = rh.REVIEW_DIR / "audit.csv" if a.from_audit == "main" else ah.run_dir(a.from_audit) / "audit.csv"
        with path.open(newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        out_s, _ = ah.stage_lists(rows, path.parent)
        if a.batch or a.batches:
            a.every = True
            a.sample = a.sample or 10
        if a.every:
            done = set() if a.redo else done_semi_auto() | skipped_in_window()
            pool = [r for r in sorted(rows, key=lambda r: (r["state"], r["name"]))
                    if (not a.state or r["state"] == a.state.upper())]
            if a.sample:
                pool = priority_queue(pool, a.sample)
            if a.batch or a.batches:
                b = load_batches(path.parent, priority_queue(rows, a.sample), a.batch_size, a.from_audit, a.sample,
                                 a.rebatch)
                prog = batch_progress(b, done_semi_auto() | skipped_in_window())
                if a.batches:
                    print(f"{'batch':>5} {'done':>9}  holds")
                    for n, d, t, what in prog:
                        print(f"{n:>5} {d:>4}/{t:<4}  {what}")
                    return
                missing = [n for n in a.batch if str(n) not in b["batches"]]
                if missing:
                    print(f"No batch {', '.join(map(str, missing))}: there are {b['batch_count']} (see --batches)")
                    return
                want = [c for n in a.batch for c in b["batches"][str(n)]]
                pool = [r for c in want for r in rows if r["ccn"] == c]
                print(f"Batch {', '.join(map(str, a.batch))}: {len(want)} hospitals, "
                      f"{sum(c in done for c in want)} done before")
            a.ccn = [r["ccn"] for r in pool if r["ccn"] not in done]
            print(f"{len(a.ccn)} hospitals in run '{a.from_audit}'{' in ' + a.state.upper() if a.state else ''} "
                  f"not yet checked in the window ({len(done)} done before)")
            a.redo = True                    # hand-checked ones get a window check too: they become 'both'
        else:
            with out_s.open(newline="", encoding="utf-8-sig") as f:
                a.ccn = [r["ccn"] for r in csv.DictReader(f) if r["stage"] == ah.SEMI and
                         (not a.state or r["state"] == a.state.upper())]
            print(f"{len(a.ccn)} hospitals the audit sent on to this stage (list: {out_s})")
        if not a.ccn:
            return
    hs = hospitals_to_review(a.ccn, verdicts=("better website found", "needs a person", "blocked: check in a browser",
                                                "current website confirmed") if a.all else
                             ("needs a person", "blocked: check in a browser"))
    if a.ccn and not a.redo:
        done = rh.reviewed_by_hand()
        skipped = [h["ccn"] for h in hs if h["ccn"] in done]
        hs = [h for h in hs if h["ccn"] not in done]
        if skipped:
            print(f"Already saved, skipping: {' '.join(skipped)} (add --redo to include them)")
    if not hs:
        print("Nothing to review. Run scripts/review_hospitals.py first, or pass --ccn.")
        return
    print(f"{len(hs)} hospitals. A browser window will open; use the panel in its corner. Decisions -> {OUT}")
    rh.listen_for_stop("the review window")
    assist = Assist(hs, a.reviewer, rh.load_eins(), start=a.start)
    started = dt.datetime.now(dt.timezone.utc)
    closed = False
    try:
        run(assist, chrome=a.chrome, step_delay=a.step_delay)
    except Exception as e:  # noqa: BLE001
        if "closed" not in str(e).lower():
            raise
        closed = True                 # the browser window was closed: not a crash, what was saved is kept
    finally:
        rh.log_run("review window", a.from_audit, started, len(hs), not rh.STOP.is_set(),
                   settings=(f"--from-audit {a.from_audit}" + (" --every" if a.every else "")
                             + (f" --batch {' '.join(map(str, a.batch))}" if a.batch else "")
                             + (f" --state {a.state.upper()}" if a.state else "")) if a.from_audit else "")
    if closed:
        print(f"The browser window was closed at {assist.h['name'] if assist.i < len(assist.hs) else 'the end'}. "
              "Everything saved before that is kept; run the same command to carry on.")
    print(f"Saved {sum(1 for _ in open(OUT, encoding='utf-8')) - 1 if OUT.exists() else 0} decisions in {OUT}.\n"
          f"Apply them:      python scripts/apply_review.py {OUT.relative_to(rh.ROOT)}\n"
          f"Hand off the rest: python scripts/review_hospitals.py --reason \"uncertain match\" --skip-reviewed")


if __name__ == "__main__":
    main()

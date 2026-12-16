"""Re-check hospitals the catalog is unsure about, and line them up for a person to confirm.

For each hospital whose result is not "pass" or "fail" (the site shows these as "Not machine
readable"), this script:

1. Gathers candidate websites: every lead in data/registry/domain_leads.csv, the website columns of
   the registry, and the website the catalog uses now.
2. On each candidate, reads cms-hpt.txt and scores its entries against the CMS hospital name and city.
3. Reads the home page and looks where hospitals put price transparency: links in the menu or footer
   named "Price Transparency", "Standard Charges", "Chargemaster", "Hospital Charges Listing
   (machine readable format)", "Pricing Estimator", "Patient Liability Estimator" and the like. It
   follows those links (at most three pages per site) and collects price-file links, estimator links,
   and whether the page claims a machine-readable file.
4. Checks each price file from its first bytes only (the whole file is never downloaded): does it
   answer, is it data or a web page/PDF, is it CMS's CSV or JSON template, does its name follow
   <EIN>_<name>_standardcharges, which hospital and address does it name, and how old is its
   last_updated_on. ZIP files are opened with two small range requests (the zip directory at the end,
   then the start of the first CSV or JSON inside).
5. Gives an automatic verdict, a suggested data/registry/domains.csv row when another website fits
   better, and a list of things a person still has to check.

It writes data/review/queue.csv (one row per hospital) and data/review/review.html, a page for
manual review: open the website, price page and file, then confirm or reject each suggestion and
export the decisions. scripts/apply_review.py turns those decisions into domains.csv rows.

Politeness: our usual user agent, robots.txt is respected for every page except cms-hpt.txt (which
CMS requires to be open to automated access), one request at a time per website with a pause, and
nothing is retried around bot protection: a refusal is recorded and left for a person to check in a
browser. The first bytes of each price file are kept in data/review/samples/ (not committed) so a
reviewer can look at them.

Usage:
  python scripts/review_hospitals.py                       # every unsure hospital
  python scripts/review_hospitals.py --reason "uncertain match" --limit 50
  python scripts/review_hospitals.py --ccn 250042 451301   # specific hospitals
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import html as htmlmod
import io
import json
import re
import struct
import sys
import threading
import time
import urllib.parse as up
import urllib.robotparser

import requests
import zlib
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from find_websites import address_shown, name_shown  # noqa: E402
from hpthub import discover, ein, http  # noqa: E402
from hpthub.registry import REG_DIR, ROOT  # noqa: E402

CATALOG = ROOT / "data" / "catalog.csv"
REVIEW_DIR = ROOT / "data" / "review"
OUT = REVIEW_DIR / "queue.csv"
PAGE = REVIEW_DIR / "review.html"
SAMPLES = REVIEW_DIR / "samples"

SAMPLE_BYTES = 65_536      # bytes read from the start of each price file
LONG_LINE_BYTES = 1_048_576  # read up to this much when a CSV's first lines are longer than SAMPLE_BYTES
PAGE_BYTES = 1_500_000     # most of a web page we read
MAX_PAGES = 3              # price-transparency pages followed per website
MAX_FILES = 3              # price files checked per hospital
PAUSE = 1.0                # seconds between requests to the same website
STALE_DAYS = 365

# Words hospitals use for the price transparency link and the file link.
PRICE_LINK = re.compile(r"price[\s_-]*transparen|standard[\s_-]*charge|charge[\s_-]*master|chargemaster|"
                        r"machine[\s_-]*readable|price[\s_-]*(list|estimat|information)|pricing|"
                        r"(cost|price|liability)[\s_-]*estimat|billable[\s_-]*services|shoppable|"
                        r"hospital[\s_-]*charges|patient[\s_-]*(cost|price|financial)", re.I)
FILE_LINK = re.compile(r"\.(csv|json|zip|xlsx?|txt)(\?|#|$)|standard[_-]?charges|charge[_-]?master|"
                       r"fileType=(csv|json)|/download", re.I)
FILE_TEXT = re.compile(r"machine[\s-]*readable|standard\s*charges?(\s*file)?|charges?\s*listing|charge\s*master|"
                       r"chargemaster|download", re.I)
ESTIMATOR = re.compile(r"estimat|shoppable", re.I)
# CMS's second requirement: a consumer-friendly list of shoppable services (or an estimator tool).
# Banner Lassen links both 'hospital price transparency' and 'shoppable services price transparency'.
SHOPPABLE = re.compile(r"shoppable|estimat|out[\s_-]*of[\s_-]*pocket", re.I)
CLAIM = re.compile(r"machine[\s-]*readable", re.I)
NOT_FILE = re.compile(r"\.(pdf|docx?|png|jpe?g|gif|svg|mp4)(\?|#|$)|^mailto:|^tel:|^javascript:", re.I)

QUEUE_COLS = [
    "ccn", "name", "address", "city", "state", "zip", "status_now", "reason_now", "website_now",
    "website_now_lists", "website_now_score",
    "best_website", "best_lists", "best_score", "best_evidence", "home_page_shows",
    "price_page", "price_page_claims_machine_readable", "estimator", "price_file", "file_format",
    "file_template", "file_names_hospital", "file_hospital_name", "file_address", "file_ein",
    "file_last_updated_on", "file_age_days", "file_notes", "sample",
    "auto_verdict", "machine_readable", "suggested_domains_row", "to_check", "blocked", "shared_site", "price_link_found_by", "search_hits", "candidates",
    "checked_at",
]


# ---------------------------------------------------------------- polite fetching

_current = threading.local()     # which hospital this thread is on, for --verbose lines

# Stopping. Ctrl+C is handled here: it sets STOP, which every request checks first, so finished
# hospitals are saved instead of worker threads and the browser keeping the program waiting; a
# second Ctrl+C exits at once. Typing q and Enter also works in terminals that pass typed lines to
# Python (Git Bash on Windows may not).
STOP = threading.Event()


class Stopped(Exception):
    """The person asked to stop."""


class OverTime(Exception):
    """This hospital has used its time budget (the audit's --time-limit); it is left for later."""


def listen_for_stop(what: str = "the crawler"):
    """Type q + Enter to stop; Ctrl+C does the same, twice exits at once."""
    import os
    import signal

    def on_line():
        try:
            for line in sys.stdin:
                if line.strip().lower() in ("q", "quit", "stop", "exit"):
                    request_stop()
                    return
        except Exception:  # noqa: BLE001  (no terminal)
            pass

    def on_ctrl_c(*_):
        if STOP.is_set():
            print("\nStopping now.", flush=True)
            os._exit(130)
        request_stop()

    def request_stop():
        print(f"\nStopping {what}: finishing the request in progress and saving what is done "
              "(Ctrl+C again to quit at once)...", flush=True)
        STOP.set()

    threading.Thread(target=on_line, daemon=True).start()
    try:
        signal.signal(signal.SIGINT, on_ctrl_c)
    except ValueError:  # not the main thread (tests)
        pass
    print(f"  (to stop: press Ctrl+C once; it saves what is done. Twice quits at once. Process {os.getpid()})", flush=True)


MAX_REQUEST_SECONDS = 45   # no single request may take longer, however slowly the server keeps sending
DEAD_AFTER = 2             # a site that times out or drops the connection this many times is skipped for a while
DEAD_FOR = 300             # ... for this many seconds after its last failure; then it is tried again


def note(kind: str, host: str, seconds: float) -> None:
    """Tell the audit's timing what happened to one request: done, timeout, cut_off or skipped."""
    st = getattr(_current, "stats", None)
    if st is None:
        return
    if seconds > st.get("slowest", 0):
        st["slowest"], st["slowest_site"] = seconds, host
    if kind != "done":
        st[kind] = st.get(kind, 0) + 1


def _hard_stop(r) -> threading.Timer:
    """Cut a response off after MAX_REQUEST_SECONDS by shutting its socket from another thread. The
    check between chunks isn't enough: a server that sends a few bytes at a time keeps one chunk's read
    waiting for its 64 KB, and each trickle resets the 30 s read timeout (Loma Linda ran ~50 min)."""
    def cut():
        try:
            sock = r.raw._fp.fp.raw._sock          # http.client's socket under urllib3
            sock.shutdown(__import__("socket").SHUT_RDWR)
        except Exception:  # noqa: BLE001
            try:
                r.close()
            except Exception:  # noqa: BLE001
                pass
    t = threading.Timer(MAX_REQUEST_SECONDS, cut)
    t.daemon = True
    t.start()
    return t


class Polite:
    """One session for the run; requests to the same host are spaced PAUSE seconds apart,
    and robots.txt is read once per host. No request runs longer than MAX_REQUEST_SECONDS, and a
    site that stops answering is skipped for the rest of the run (a site that never answers held
    three Loma Linda hospitals for an hour each, and sthealth.com cost each of its hospitals ~4 min)."""

    def __init__(self, sess=None, pause: float = PAUSE):
        self.sess = sess or http.session(retries=1)
        self.pause = pause
        self._last: dict[str, float] = {}
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._lock = threading.Lock()
        self._dead: dict[str, list] = {}       # host -> [failures, time of the last one, last error]

    def _gone(self, host: str) -> str:
        with self._lock:
            d = self._dead.get(host)
            if d and time.monotonic() - d[1] > DEAD_FOR:      # a while has passed: give the site another try
                del self._dead[host]
                d = None
        if d and d[0] >= DEAD_AFTER:
            note("skipped", host, 0)
            return f"skipped: {host} did not answer {d[0]} times in the last few minutes ({d[2]})"
        return ""

    def _failed(self, host: str, error: str) -> None:
        """Count a failure that says the site isn't answering. A certificate error is the site
        answering with a bad certificate: it keeps its own reason and doesn't mark the site dead
        (apps.para-hcfs.com: 322 hospitals reported as 'did not answer' on 2026-12-11)."""
        if "SSL" in error or "CERTIFICATE" in error.upper():
            return
        if any(w in error for w in ("Timeout", "timed out", "ConnectionError", "too slow", "Max retries")):
            short = "too slow" if "too slow" in error else "timed out" if ("imeout" in error or "timed out" in error) \
                else "connection failed"
            with self._lock:
                d = self._dead.setdefault(host, [0, 0.0, ""])
                d[0], d[1], d[2] = d[0] + 1, time.monotonic(), short

    @staticmethod
    def _chunks(r, cap: int, t0: float):
        """Chunks up to cap bytes, stopping early once past MAX_REQUEST_SECONDS."""
        n = 0
        for chunk in r.iter_content(chunk_size=16384):
            yield chunk
            n += len(chunk)
            if n >= cap:
                return
            if time.monotonic() - t0 > MAX_REQUEST_SECONDS:
                raise requests.Timeout(f"too slow: stopped after {MAX_REQUEST_SECONDS} s")

    def _get(self, url: str, max_bytes: int, timeout: float, verify=True) -> http.Fetched:
        """Like hpthub.http.fetch_head, with an overall time limit per request and dead sites skipped."""
        host = up.urlparse(url).netloc.lower()
        gone = self._gone(host)
        if gone:
            return http.Fetched(url, url, None, "", None, "", b"", False, error=gone)
        t0 = time.monotonic()
        try:
            with self.sess.get(url, stream=True, timeout=timeout, allow_redirects=True, verify=verify) as r:
                chunks, n, truncated = [], 0, False
                stop = _hard_stop(r)
                try:
                    body = list(self._chunks(r, max_bytes, t0))
                except Exception as e:  # noqa: BLE001  (a cut socket shows up as one of several errors)
                    if time.monotonic() - t0 >= MAX_REQUEST_SECONDS - 0.5:
                        raise requests.Timeout(f"too slow: stopped after {MAX_REQUEST_SECONDS} s") from e
                    if isinstance(e, requests.RequestException):
                        raise
                    raise requests.ConnectionError(f"{type(e).__name__}: {e}") from e
                finally:
                    stop.cancel()
                for chunk in body:
                    chunks.append(chunk)
                    n += len(chunk)
                    if n >= max_bytes:
                        truncated = True
                        break
                cl = r.headers.get("Content-Length")
                note("done", host, time.monotonic() - t0)
                return http.Fetched(url=url, final_url=r.url, status=r.status_code,
                                    content_type=r.headers.get("Content-Type", ""),
                                    content_length=int(cl) if cl and cl.isdigit() else None,
                                    last_modified=r.headers.get("Last-Modified", ""), body=b"".join(chunks)[:max_bytes],
                                    truncated=truncated)
        except requests.RequestException as e:
            err = type(e).__name__ + ": " + str(e)[:200]
            if "SSL" in err and "CERTIFICATE_VERIFY_FAILED" in err and verify is True:
                bundle = http.aia_bundle(up.urlparse(url).hostname or "")
                if bundle:
                    return self._get(url, max_bytes, timeout, verify=bundle)
            self._failed(host, err)
            note("cut_off" if "too slow" in err else ("timeout" if "imeout" in err or "timed out" in err else "done"),
                 host, time.monotonic() - t0)
            return http.Fetched(url, url, None, "", None, "", b"", False, error=err)

    def _wait(self, host: str):
        if STOP.is_set():
            raise Stopped()
        with self._lock:
            t = self._last.get(host, 0) + self.pause - time.monotonic()
            self._last[host] = time.monotonic() + max(t, 0)
        dl = getattr(_current, "deadline", None)
        if dl is not None:
            if time.monotonic() > dl[0]:
                raise OverTime()
            dl[0] += max(t, 0)      # waiting our turn for a busy site doesn't count against the budget
        st = getattr(_current, "stats", None)
        if st is not None:      # timing for the audit: requests per site and time spent waiting politely
            st["requests"] += 1
            st["by_host"][host] = st["by_host"].get(host, 0) + 1
            st["waited"] += max(t, 0)
        if t > 0:
            time.sleep(t)

    verbose = False

    def show(self, msg: str, url: str | None = None) -> None:
        """Narrate a step: printed with --verbose; the watch window (scripts/watch_browser.py) shows it."""
        if self.verbose:
            print(f"    {getattr(_current, 'ccn', '')} {msg[:150]}", flush=True)

    def fetch_hpt(self, domain: str, timeout: float = 20) -> dict:
        """cms-hpt.txt for a website, in the shape discover.fetch_domain returns. One try per address:
        the Hub's own crawl retries slow sites for 90 s, which held a review run for minutes on a site
        that never answers scripts (iuhealth.org). The watch window reads it in the window instead."""
        from hpthub import hpttxt
        issues = []
        for host in ("www." + domain.removeprefix("www."), domain.removeprefix("www.")):
            url = f"https://{host}/cms-hpt.txt"
            self._wait(host)
            f = self._get(url, max_bytes=5_000_000, timeout=timeout)
            issue = discover.access_issue(f.status, f.error, f.body)
            if not issue:
                parsed = hpttxt.parse(http.decode_text(f.body))
                entries = [dict(domain=domain, **e.as_dict()) for e in parsed.entries] if parsed.ok else []
                return {"domain": {"domain": domain, "url": url, "final_url": f.final_url, "http_status": f.status,
                                   "access_issue": "", "source": "live"}, "entries": entries}
            issues.append(issue)
        best = next((i for i in issues if i.startswith(("refused", "rate-limited", "TLS", "timed out"))), issues[-1])
        return {"domain": {"domain": domain, "access_issue": best, "source": ""}, "entries": []}

    def allowed(self, url: str) -> bool:
        p = up.urlparse(url)
        host = p.netloc.lower()
        if host not in self._robots:
            self._wait(host)
            f = self._get(f"{p.scheme}://{host}/robots.txt", max_bytes=200_000, timeout=20)
            rp = None
            if f.status == 200 and f.body and b"<html" not in f.body[:500].lower():
                rp = urllib.robotparser.RobotFileParser()
                rp.parse(http.decode_text(f.body).splitlines())
            self._robots[host] = rp
        rp = self._robots[host]
        return rp is None or rp.can_fetch(http.USER_AGENT, url)

    def page(self, url: str, robots: bool = True) -> http.Fetched | None:
        if robots and not self.allowed(url):
            return None
        self._wait(up.urlparse(url).netloc.lower())
        return self._get(url, max_bytes=PAGE_BYTES, timeout=30)

    def first_bytes(self, url: str, n: int = SAMPLE_BYTES) -> tuple[int | None, dict, bytes]:
        """(status, headers, at most n bytes) from the start of url."""
        return self.range(url, f"bytes=0-{n - 1}", n)

    def range(self, url: str, rng: str, cap: int) -> tuple[int | None, dict, bytes]:
        host = up.urlparse(url).netloc.lower()
        gone = self._gone(host)
        if gone:
            return None, {"error": gone}, b""
        self._wait(host)
        buf, t0 = b"", time.monotonic()
        try:
            with self.sess.get(url, allow_redirects=True, timeout=30, stream=True, headers={"Range": rng}) as g:
                stop = _hard_stop(g)
                try:
                    body = list(self._chunks(g, cap, t0))
                except Exception as e:  # noqa: BLE001  (a cut socket shows up as one of several errors)
                    if time.monotonic() - t0 >= MAX_REQUEST_SECONDS - 0.5:
                        raise requests.Timeout(f"too slow: stopped after {MAX_REQUEST_SECONDS} s") from e
                    if isinstance(e, requests.RequestException):
                        raise
                    raise requests.ConnectionError(f"{type(e).__name__}: {e}") from e
                finally:
                    stop.cancel()
                for chunk in body:
                    buf += chunk
                    if len(buf) >= cap:
                        break
                note("done", host, time.monotonic() - t0)
                return g.status_code, dict(g.headers), buf[:cap]
        except Exception as e:  # noqa: BLE001
            err = f"{type(e).__name__}: {str(e)[:150]}"
            self._failed(host, err)
            note("cut_off" if "too slow" in err else ("timeout" if "imeout" in err or "timed out" in err else "done"),
                 host, time.monotonic() - t0)
            return None, {"error": err}, b""


# ---------------------------------------------------------------- web pages

class Link(tuple):
    """(url, text), plus `context`: the words just before the link since the previous one. In a file
    list, that is the row's hospital name next to a bare "Download" link."""
    context = ""


class _Links(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[tuple[str, str]] = []
        self._since: list[str] = []
        self._href = None
        self._text: list[str] = []
        self.text: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style"):
            self._skip += 1
        if tag == "a" and a.get("href"):
            self._href, self._text = a["href"], [a.get("title") or a.get("aria-label") or ""]
        if tag == "img" and self._href and a.get("alt"):
            self._text.append(a["alt"])

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        if tag == "a" and self._href is not None:
            ln = Link((self._href, " ".join(" ".join(self._text).split())))
            ln.context = " ".join(" ".join(self._since).split())[-200:]
            self.links.append(ln)
            self._href, self._since = None, []

    def handle_data(self, data):
        if self._skip:
            return
        self.text.append(data)
        if self._href is not None:
            self._text.append(data)
        else:
            self._since.append(data)


def parse_page(body: bytes, base: str) -> tuple[list[tuple[str, str]], str]:
    """(absolute links with their text, the page's visible text in lower case)."""
    p = _Links()
    try:
        p.feed(http.decode_text(body))
    except Exception:  # noqa: BLE001  (broken markup: keep what was read)
        pass
    links = []
    for raw in p.links:
        href, text = raw
        href = htmlmod.unescape(href.strip())
        if not href or href.startswith("#") or href.lower().startswith("javascript:"):
            continue   # a button run by the site's script (e.g. creekhealth.org's "View Standard Charge File")
        if NOT_FILE.search(href) and not href.lower().endswith(".pdf"):
            continue
        ln = Link((up.urljoin(base, href), text))
        ln.context = raw.context
        links.append(ln)
    return links, " ".join(" ".join(p.text).lower().split())


def same_site(url: str, domain: str) -> bool:
    h = (up.urlparse(url).hostname or "").lower()
    return h == domain or h.endswith("." + domain)


STRONG_PRICE = re.compile(r"price[\s_-]*transparen|standard[\s_-]*charge|price[\s_-]*information|"
                          r"charge[\s_-]*master|chargemaster|machine[\s-]*readable", re.I)
# Menu sections where price links live, in the order a person tries them (Billing > Price Information).
BILLING_SECTION = re.compile(r"^(billing|financial|insurance|paying|pay\s+(my|your)\s+bill|patient\s+financial|"
                             r"patients?\s*(&|and)\s*visitors|patient\s+(information|resources))", re.I)


# How much a link's words suggest the way to price information. Sites order these differently
# (Patient Services > Billing > Pricing, Billing > Patient Information > Price Transparency, ...),
# so the crawler always opens the most promising link it has seen, wherever it was.
LEAD_WORDS = [
    (6, re.compile(r"pric(e|es|ing)|estimat|cost[\s_-]*of[\s_-]*care|shoppable|good[\s_-]*faith|no[\s_-]*surprises", re.I)),
    (4, re.compile(r"billing|financ|insurance|payment|pay[\s_-]*(my|your|a)?[\s_-]*bill|charges", re.I)),
    (2, re.compile(r"patient|visitor|for[\s_-]*patients|resources|services|information|about|contact", re.I)),
]
NOT_A_LEAD = re.compile(r"career|job|news|event|blog|donat|foundation|volunteer|log[\s_-]*in|sign[\s_-]*in|portal|"
                        r"mychart|find[\s_-]*a[\s_-]*(doctor|provider)|physician[\s_-]*directory|privacy|accessib|"
                        r"sitemap|gallery|video|facebook|twitter|linkedin|instagram|youtube|\.(jpg|png|gif|mp4)$", re.I)
NOT_A_PRICE_PAGE = re.compile(r"/(blog|blogs|news|newsroom|article|articles|press|press-releases|insights|stories|story|"
                              r"podcasts?|webinars?|events?|case-stud(y|ies))/|guidance|announce|webinar|whitepaper|"
                              r"view pdf|\.pdf(\?|$)|/\d{4}/\d{2}/", re.I)
HUNT_PAGES = 8      # most pages opened per site while hunting
HUNT_DEPTH = 3      # most clicks from the first page


def lead_score(url: str, text: str) -> int:
    words = f"{text} {up.unquote(up.urlparse(url).path)}".replace("/", " ").replace("-", " ").replace("_", " ")
    if NOT_A_LEAD.search(words):
        return 0
    return max((w for w, rx in LEAD_WORDS if rx.search(words)), default=0)


def hunt_price_pages(pol, links, domain: str, start: str = "") -> tuple[list[str], list[str]]:
    """Best-first search for a price link: open the most price-like link seen so far (any page,
    any order), up to HUNT_DEPTH clicks deep and HUNT_PAGES pages. Returns (price pages, the link
    words followed to get there)."""
    import heapq
    seen = {start.split("#")[0]} if start else set()
    queue, n = [], 0

    def add(lks, depth, trail, warmth=0.0):
        nonlocal n
        for u, t in lks:
            u = u.split("#")[0]
            if u in seen or not same_site(u, domain) or FILE_LINK.search(u) or NOT_A_PRICE_PAGE.search(u + " " + t):
                continue
            sc = lead_score(u, t)
            if sc:
                seen.add(u)
                n += 1
                # A link inside a promising page (Patient Information under Billing) beats an equally
                # weak link elsewhere (About): a trail that is getting warmer is followed first.
                heapq.heappush(queue, (-(sc + warmth), depth, n, u, trail + [t.strip()[:40] or up.urlparse(u).path], sc))

    add(links, 1, [])
    opened = 0
    while queue and opened < HUNT_PAGES:
        _p, depth, _n, u, trail, sc = heapq.heappop(queue)
        pol.show(f"No price link yet; trying {' > '.join(trail)} ({u})")
        f = pol.page(u)
        opened += 1
        if not (f and f.status == 200 and f.body):
            continue
        sl, _ = parse_page(f.body, f.final_url)
        pages = price_links(sl, domain)[:MAX_PAGES]
        if pages:
            return pages, trail
        if depth < HUNT_DEPTH:
            add(sl, depth + 1, trail, warmth=sc * 0.5)
    return [], []


def price_links(links, domain: str, offsite: bool = True) -> list[str]:
    """Links to price-transparency pages, best first (menu and footer included). A link to another
    site counts only when its words are unmistakable, e.g. a hospital's 'Price Information' going to
    its parent system's site (freemanhealthnw.com -> freemanhealth.com)."""
    out = []
    for url, text in links:
        if FILE_LINK.search(url) or url.lower().endswith(".pdf") or NOT_A_PRICE_PAGE.search(up.unquote(url) + " " + text):
            continue
        if not same_site(url, domain):
            host = (up.urlparse(url).hostname or "").lower().removeprefix("www.")
            if not (offsite and STRONG_PRICE.search(text) and host and not NOT_HOSPITAL_SITES.search(host)):
                continue
        if PRICE_LINK.search(text) or PRICE_LINK.search(up.unquote(up.urlparse(url).path + "?" + up.urlparse(url).query)):
            rank = (0 if re.search(r"transparen|standard charge|chargemaster", text, re.I) else 1) + \
                (0 if same_site(url, domain) else 0.5) + \
                (3 if SHOPPABLE.search(text + " " + url) else 0)   # the consumer list or estimator, not the file
            out.append((rank, url.split("#")[0]))
    return list(dict.fromkeys(u for _, u in sorted(out, key=lambda x: x[0])))


def file_links(links) -> list[tuple[str, str]]:
    """Links that look like a price file: by the address, or by text such as
    "Hospital Charges Listing (machine readable format)" or "Download"."""
    out = []
    for link in links:
        url, text = link
        low = url.lower()
        if low.endswith(".pdf") or ".pdf?" in low:
            if FILE_TEXT.search(text) or "standardcharge" in low.replace("_", "").replace("-", ""):
                out.append((url, text or "PDF"))
            continue
        if FILE_LINK.search(url) or FILE_TEXT.search(text):
            if low.endswith("cms-hpt.txt"):
                continue
            ln = Link((url, text))
            ln.context = getattr(link, "context", "")
            out.append(ln)
    return list(dict.fromkeys(out))


def files_name_hospital(found, h: dict) -> bool:
    """Does a file link, or the row text next to it, name this hospital or its town?"""
    city = (h.get("city") or "").lower()
    for ln in found:
        url, text = ln
        fname = up.unquote(up.urlparse(url).path.rsplit("/", 1)[-1]).replace("-", " ").replace("_", " ")
        parts = [getattr(ln, "context", "")[-120:], text, re.sub(r"^\d+\s*|standardcharges.*$", "", fname, flags=re.I)]
        around = " ".join(parts).lower()
        if (city and len(city) > 3 and city in around) or \
                any(p and name_score(h["name"], h.get("city", ""), p) >= 0.8 for p in parts):
            return True
    return False


def rank_files(found, h: dict) -> list[str]:
    """File links, this hospital's first: by its city or name in the link, its row, or the address."""
    city = (h.get("city") or "").lower()

    def score(ln):
        url, text = ln
        around = f"{getattr(ln, 'context', '')} {text} {up.unquote(url)}".lower().replace("-", " ").replace("_", " ")
        return (2 if city and city in around else 0) + name_score(h["name"], h.get("city", ""), around[-160:])
    ranked = sorted(found, key=score, reverse=True)   # stable: equal scores keep page order
    return list(dict.fromkeys(u for u, _ in ranked))


# ---------------------------------------------------------------- price files

def zip_first_member(pol: Polite, url: str, size: int | None) -> tuple[str, bytes, str]:
    """(member name, its first bytes, note) for the first CSV or JSON inside a remote ZIP,
    using range requests: the directory at the end of the file, then the member's start.
    Handles ZIP64, which large price files and some servers' ZIP writers use."""
    st, hdr, tail = pol.range(url, "bytes=-262144", 262_144)
    if st == 206 and not tail.count(b"PK\x05\x06"):
        return "", b"", "zip: no zip directory in the last 256 KB, contents not listed"
    if st != 206:
        return "", b"", ("zip: server ignores range requests" if st == 200 else f"zip: end of file answered HTTP {st}") \
            + ", contents not listed"
    m = re.search(r"/(\d+)$", hdr.get("Content-Range", ""))
    total = int(m.group(1)) if m else size
    if not total:
        return "", b"", "zip: server did not say how big the file is, contents not listed"
    base = total - len(tail)          # file offset of tail[0]
    e = tail.rfind(b"PK\x05\x06")
    try:
        _sig, _d, _cd, _n1, n, cd_size, cd_off, _cl = struct.unpack("<IHHHHIIH", tail[e:e + 22])
    except struct.error:
        return "", b"", "zip: unreadable directory"
    if cd_off == 0xFFFFFFFF or n == 0xFFFF or cd_size == 0xFFFFFFFF:
        loc = tail.rfind(b"PK\x06\x07", 0, e)
        if loc < 0:
            return "", b"", "zip: ZIP64 locator not found"
        rec = struct.unpack("<IIQI", tail[loc:loc + 20])[2] - base
        if rec < 0 or tail[rec:rec + 4] != b"PK\x06\x06":
            return "", b"", "zip: ZIP64 directory record outside the bytes read"
        cd_size, cd_off = struct.unpack("<QQ", tail[rec + 40:rec + 56])
    i = cd_off - base
    if i < 0:
        return "", b"", "zip: directory larger than the bytes read (very many files in the zip)"
    names, pick = [], None
    while i + 46 <= len(tail) and tail[i:i + 4] == b"PK\x01\x02":
        method = struct.unpack("<H", tail[i + 10:i + 12])[0]
        csize, usize = struct.unpack("<II", tail[i + 20:i + 28])
        ln, lx, lc = struct.unpack("<HHH", tail[i + 28:i + 34])
        off = struct.unpack("<I", tail[i + 42:i + 46])[0]
        nm = tail[i + 46:i + 46 + ln].decode("utf-8", "replace")
        if off == 0xFFFFFFFF:     # real offset is in the ZIP64 extra field, after any 64-bit sizes
            ex, j = tail[i + 46 + ln:i + 46 + ln + lx], 0
            while j + 4 <= len(ex):
                tag, sz = struct.unpack("<HH", ex[j:j + 4])
                if tag == 1:
                    k = j + 4 + 8 * (usize == 0xFFFFFFFF) + 8 * (csize == 0xFFFFFFFF)
                    off = struct.unpack("<Q", ex[k:k + 8])[0]
                    break
                j += 4 + sz
        names.append(nm)
        if pick is None and re.search(r"\.(csv|json)$", nm, re.I) and not nm.startswith("__MACOSX"):
            pick = (nm, method, off)
        i += 46 + ln + lx + lc
    if not names:
        return "", b"", "zip: directory could not be read"
    if pick is None:
        return "", b"", "zip holds no CSV or JSON: " + ", ".join(names[:5])
    nm, method, off = pick
    st, _h, local = pol.range(url, f"bytes={off}-{off + 2048 + SAMPLE_BYTES}", 2048 + SAMPLE_BYTES)
    if st != 206 or local[:4] != b"PK\x03\x04":
        return nm, b"", "zip: could not read the start of " + nm
    ln, lx = struct.unpack("<HH", local[26:30])
    data = local[30 + ln + lx:]
    try:
        body = zlib.decompressobj(-15).decompress(data, SAMPLE_BYTES) if method == 8 else data[:SAMPLE_BYTES]
    except zlib.error:
        return nm, b"", f"zip: {nm} uses a compression this check can't read"
    if method not in (0, 8):
        return nm, b"", f"zip: {nm} uses compression method {method}, which this check can't read"
    extra = f" (+{len(names) - 1} more files)" if len(names) > 1 else ""
    return nm, body, f"zip holds {nm}{extra}"


def kind_of(body: bytes, ctype: str = "") -> str:
    body = body.removeprefix(b"\xef\xbb\xbf")      # a UTF-8 byte-order mark before '{' (Baptist Health's JSON)
    b = body.lstrip()[:600].lower()
    if body[:4] == b"%PDF":
        return "pdf"
    if body[:2] == b"PK":
        return "zip"
    if body[:2] == b"\x1f\x8b":
        return "gzip"
    if b.startswith((b"<!doctype", b"<html", b"<?xml")) or b"<head" in b or "html" in ctype.lower():
        return "html"
    if b[:1] in (b"{", b"["):
        return "json"
    if b"," in b or b"\t" in b or b"|" in b:
        return "csv"
    return "unknown" if body else "empty"


def template(kind: str, body: bytes) -> dict:
    """What the first bytes say about the file: CMS template or not, and the hospital it names."""
    out = {"template": "", "hospital_name": "", "location_name": "", "address": "", "last_updated_on": "", "npis": "",
           "version": ""}
    text = http.decode_text(body.removeprefix(b"\xef\xbb\xbf"))
    if kind == "json":
        m = re.search(r'"type_2_npi"\s*:\s*(\[[^\]]{0,3000}\]|"[^"]{0,300}"|\d{10})', text)
        if m:
            out["npis"] = " ".join(dict.fromkeys(re.findall(r"\b\d{10}\b", m.group(1))))
        for k in ("hospital_name", "last_updated_on", "location_name", "hospital_address", "version"):
            m = re.search(rf'"{k}"\s*:\s*(\[[^\]]{{0,3000}}\]|"[^"]{{1,300}}")', text)
            if m:                                  # a list of several (location names, addresses) is kept whole
                vals = re.findall(r'"((?:[^"\\]|\\.){1,300})"', m.group(1))
                out[{"hospital_address": "address"}.get(k, k)] = " | ".join(v.strip() for v in vals if v.strip())
        has = [k for k in ("hospital_name", "last_updated_on", "version") if f'"{k}"' in text]
        out["template"] = "CMS JSON template" if len(has) == 3 else (
            "JSON, CMS template fields not seen in the first 64 KB" if has else "JSON, not the CMS template")
        return out
    if kind != "csv":
        return out
    rows = [r for r in csv.reader(io.StringIO(text, newline="")) if any(c.strip() for c in r)][:4]
    if len(rows) < 2:
        out["template"] = "CSV, too short to read"
        return out
    head = [c.strip().lower() for c in rows[0]]
    vals = rows[1]
    get = lambda k: next((vals[i].strip() for i, h in enumerate(head) if h == k and i < len(vals)), "")  # noqa: E731
    out.update(hospital_name=get("hospital_name"), location_name=get("location_name"),
               address=get("hospital_address"), last_updated_on=get("last_updated_on"), version=get("version"),
               npis=" ".join(dict.fromkeys(re.findall(r"\b\d{10}\b", get("type_2_npi")))))
    cols = [c.strip().lower() for c in rows[2]] if len(rows) > 2 else []
    cms_head = {"hospital_name", "last_updated_on", "version"} <= set(head)
    cms_cols = "description" in cols and any(c.startswith("standard_charge") for c in cols)
    if cms_head and cms_cols:
        wide = any(c.count("|") >= 3 and c.startswith("standard_charge") for c in cols)
        out["template"] = "CMS CSV template (" + ("wide" if wide else "tall") + ")"
    elif cms_head:
        out["template"] = "CMS CSV header, but the charge columns are not CMS's"
    elif any(re.search(r"charge|price|rate|cpt|hcpcs|drg", c) for c in head):
        out["template"] = "CSV with charges, not the CMS template"
    else:
        out["template"] = "CSV, not the CMS template"
    return out


def age_days(s: str) -> int | None:
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%Y/%m/%d", "%m-%d-%Y", "%d-%b-%Y", "%B %d, %Y"):
        try:
            return (dt.date.today() - dt.datetime.strptime(s.strip()[:20], fmt).date()).days
        except ValueError:
            continue
    return None


def stale(f: dict) -> bool:
    """Last updated over a year ago (CMS asks for an update at least once a year)."""
    return f.get("age") is not None and f["age"] > STALE_DAYS


def check_file(pol: Polite, url: str, h: dict, eins: set[str]) -> dict:
    """Automatic checks of one price file, from its first bytes."""
    notes = []
    pol.show(f"Reading the first 64 KB of {url}")
    st, hdr, body = pol.first_bytes(url)
    ctype = hdr.get("Content-Type", "")
    if st is None:
        return {"url": url, "status": "", "kind": "", "ok": False, "notes": [hdr.get("error", "no answer")]}
    if st in (403, 202, 429):
        return {"url": url, "status": st, "kind": "", "ok": False, "blocked": True,
                "notes": [f"file link refused automated access (HTTP {st}); open it in a browser"]}
    if st >= 400:
        return {"url": url, "status": st, "kind": "", "ok": False, "notes": [f"file link answers HTTP {st}"]}
    cd = hdr.get("Content-Disposition", "")
    m = re.search(r"filename\*?=(?:UTF-8'')?\"?([^\";]+)", cd, re.I)
    fname = m.group(1).strip() if m else up.unquote(up.urlparse(url).path.rsplit("/", 1)[-1])
    kind = kind_of(body, ctype)
    member = ""
    if kind == "zip":
        size = None
        cr = re.search(r"/(\d+)$", hdr.get("Content-Range", ""))
        if cr:
            size = int(cr.group(1))
        elif st == 200 and hdr.get("Content-Length", "").isdigit():
            size = int(hdr["Content-Length"])
        member, inner, note = zip_first_member(pol, url, size)
        notes.append(note)
        if inner:
            body, kind = inner, kind_of(inner)
        elif re.search(r"\[Content_Types\]\.xml|xl/", note):
            kind = "xlsx"
    if kind == "gzip":
        try:
            body, kind = zlib.decompressobj(16 + 15).decompress(body, SAMPLE_BYTES), ""
            kind = kind_of(body)
            notes.append("gzip-compressed file")
        except zlib.error:
            notes.append("gzip: could not read its start")
    unchecked = kind in ("zip", "gzip")      # could not see inside
    tpl = template(kind, body)
    if kind == "csv" and tpl["template"] == "CSV, too short to read" and len(body) >= SAMPLE_BYTES and not member:
        # A wide CSV's header lines can be longer than 64 KB: read a little more of the start (never the whole file).
        pol.show(f"The first lines are longer than 64 KB; reading up to 1 MB of {url}")
        st2, _h2, more = pol.range(url, f"bytes=0-{LONG_LINE_BYTES - 1}", LONG_LINE_BYTES)
        if st2 in (200, 206) and len(more) > len(body):
            body, tpl = more, template(kind, more)
        if tpl["template"] == "CSV, too short to read":
            unchecked = True
            notes.append("the first lines are longer than 1 MB; open the file to check it")
    if kind == "json" and tpl["template"] != "CMS JSON template" and len(body) >= SAMPLE_BYTES and not member:
        # CMS does not fix the order of the JSON keys: the hospital's details can come after the charges.
        pol.show(f"Reading the last 64 KB of {url}")
        cr = re.search(r"/(\d+)$", hdr.get("Content-Range", ""))
        total = int(cr.group(1)) if cr else None
        # Some servers ignore a suffix range (bytes=-N) but honour an explicit one, so use the size when known.
        rng = f"bytes={total - SAMPLE_BYTES}-{total - 1}" if total and total > SAMPLE_BYTES else f"bytes=-{SAMPLE_BYTES}"
        st3, _h3, tail = pol.range(url, rng, SAMPLE_BYTES)
        if st3 == 206 and tail:
            both = template(kind, body + b"\n" + tail)
            if both["template"] == "CMS JSON template":
                tpl = both
                notes.append("the hospital's details are at the end of the JSON file")
        else:   # the server sent the start again (or nothing): the details may still be at the end
            unchecked = True
            notes.append("the end of the JSON file: the server would not send just the end; open the file to check it")
    e, _npi = ein.from_parts(url, fname)
    if not e and member:
        e, _npi = ein.from_parts("https://x/" + member)
    if not re.search(r"standardcharges", (fname + " " + member).lower().replace("_", "").replace("-", "")):
        notes.append("name does not follow <EIN>_<hospital-name>_standardcharges")
    if re.search(r"\.(csv|json)\.(csv|json)$", fname, re.I):
        notes.append(f"double extension in the file name ({fname})")
    if e and eins and e.replace("-", "") not in eins:
        notes.append(f"EIN {e} differs from the EIN we know for this CCN ({', '.join(sorted(eins))})")
    named = " / ".join(dict.fromkeys(n for n in (tpl["hospital_name"], tpl["location_name"]) if n))
    locs = [x.strip() for x in re.split(r"\s*\|\s*", tpl["location_name"]) if x.strip()]
    sc = max([name_score(h["name"], h["city"], n) for n in [tpl["hospital_name"], *locs] if n] or [0])
    if len(locs) > 1:
        notes.append(f"file lists {len(locs)} locations" + (" including this hospital" if sc >= 0.8 else ""))
    z = str(h["zip"]).split("-")[0].zfill(5)[:5]
    addr_ok = bool(tpl["address"]) and z in tpl["address"]
    names_hospital = "yes" if sc >= 0.8 or addr_ok else ("no" if named.strip() and sc < 0.5 else "")
    if names_hospital == "no":
        notes.append(f"file names another hospital: {named.strip()[:120]}")
    age = age_days(tpl["last_updated_on"]) if tpl["last_updated_on"] else None
    if age is not None and age > STALE_DAYS:
        notes.append(f"last_updated_on is {age} days old")
    if kind == "html":
        notes.append("link opens a web page, not a data file")
    if kind == "pdf":
        notes.append("PDF: CMS requires its CSV or JSON template")
    if kind == "xlsx":
        notes.append("Excel workbook: CMS requires its CSV or JSON template")
    readable = tpl["template"].startswith("CMS")
    return {"url": url, "status": st, "kind": kind, "ok": readable, "unchecked": unchecked, "template": tpl["template"],
            "filename": fname, "member": member, "ein": e, "hospital_name": named.strip(),
            "address": tpl["address"], "location_name": tpl.get("location_name", ""), "version": tpl.get("version", ""),
            "names_hospital": names_hospital, "score": sc,
            "last_updated_on": tpl["last_updated_on"], "age": age, "npis": tpl.get("npis", ""),
            "notes": [n for n in notes if n],
            "body": body}


def file_verdict(f: dict) -> str:
    """One line on a checked price file: starts with yes / no / readable, but / couldn't check / not checked."""
    if not f:
        return "not checked: no price file found"
    if f.get("blocked") or f.get("status") in ("", None):
        return "couldn't check: " + (f["notes"][0] if f.get("notes") else "no answer")
    if f.get("unchecked"):
        return "couldn't check: " + next((n for n in f["notes"] if n.startswith(("zip", "gzip", "the first lines", "the end of"))),
                                         "could not read inside")
    if f.get("ok") and f.get("names_hospital") == "no":
        return "readable, but names another hospital: " + f.get("hospital_name", "")[:100]
    if f.get("ok"):
        return "yes: " + f["template"]
    plain = {"xlsx": "Excel workbook (.xlsx); CMS requires its CSV or JSON template",
             "pdf": "PDF; CMS requires its CSV or JSON template",
             "html": "the link opens a web page, not a data file"}
    if f.get("kind") in plain:
        return "no: " + plain[f["kind"]]
    return "no: " + "; ".join(x for x in (f.get("template") or f.get("kind"), (f.get("notes") or [""])[0]) if x)


def _typo_of(a: str, b: str) -> bool:
    """Same word, but for a typo: a few letters added or dropped ('missississippi' / 'mississippi'),
    or two neighbouring letters in each other's place ('tuscon' / 'tucson'). A letter changed for
    another is a different word ('northwest' / 'northeast')."""
    if a == b:
        return True
    if len(a) == len(b) >= 5:
        diff = [i for i in range(len(a)) if a[i] != b[i]]
        return len(diff) == 2 and diff[1] == diff[0] + 1 and a[diff[0]] == b[diff[1]] and a[diff[1]] == b[diff[0]]
    short, long_ = sorted((a, b), key=len)
    if len(short) < 5 or len(long_) - len(short) > 3:
        return False
    it = iter(long_)
    return all(c in it for c in short)


def name_score(name: str, city: str, other: str) -> float:
    """How well `other` names this hospital: the Hub's own score, forgiving small misspellings on
    either side (CMS lists 'Northwest Missississippi Regional Medical Center')."""
    base = discover.hospital_score(name, city, other)
    a = re.findall(r"[a-z0-9]+", (name or "").lower())
    b = re.findall(r"[a-z0-9]+", (other or "").lower())
    if len(a) >= 2 and len(a) == len(b) and a != b and all(_typo_of(x, y) for x, y in zip(a, b)):
        return max(base, 0.9)
    return base


# ---------------------------------------------------------------- web search (step 1 of the manual routine)

SEARCH_API = "https://api.search.brave.com/res/v1/web/search"
# Sites that come up for a hospital's name but are never its own website.
NOT_HOSPITAL_SITES = re.compile(
    r"(^|\.)(wikipedia\.org|wikidata\.org|healthgrades\.com|usnews\.com|yelp\.com|facebook\.com|linkedin\.com|"
    r"instagram\.com|twitter\.com|x\.com|youtube\.com|tiktok\.com|mapquest\.com|yellowpages\.com|medicare\.gov|"
    r"cms\.gov|hhs\.gov|npiregistry\.cms\.hhs\.gov|npino\.com|npiprofile\.com|hospitalsafetygrade\.org|ahd\.com|"
    r"vitals\.com|webmd\.com|glassdoor\.com|indeed\.com|ziprecruiter\.com|zocdoc\.com|bbb\.org|google\.com|bing\.com|"
    r"apple\.com|guidestar\.org|propublica\.org|causeiq\.com|definitivehc\.com|beckershospitalreview\.com|"
    r"leapfroggroup\.org|medicaid\.gov|hospitalpricingfiles\.org|turquoise\.health|moqri-lab\.org)$", re.I)


def search_hits(h: dict, key: str, sess=None, count: int = 10) -> list[dict]:
    """Search the hospital's name like a person would, and keep results whose title matches the
    hospital, skipping directories (Healthgrades, Wikipedia, ...). Best first, at most two.
    Uses the Brave Search API, made for programs; needs an API key."""
    sess = sess or http.session(retries=1)
    q = f"{h['name']} {h.get('city', '')} {h.get('state', '')}".strip()
    try:
        r = sess.get(SEARCH_API, params={"q": q, "count": count, "country": "us"}, timeout=20,
                     headers={"Accept": "application/json", "X-Subscription-Token": key})
        results = r.json().get("web", {}).get("results", []) if r.status_code == 200 else []
    except Exception:  # noqa: BLE001
        return []
    out = []
    for i, res in enumerate(results, 1):
        host = (up.urlparse(res.get("url", "")).hostname or "").lower().removeprefix("www.")
        if not host or NOT_HOSPITAL_SITES.search(host) or any(o["domain"] == host for o in out):
            continue
        title = htmlmod.unescape(re.sub(r"<[^>]+>", "", res.get("title", "")))
        sc = max(name_score(h["name"], h.get("city", ""), title),
                 name_score(h["name"], h.get("city", ""), title.split(" | ")[0].split(" - ")[0].split(":")[0]))
        if sc >= 0.5 or name_shown(title.lower(), h["name"]):
            out.append({"domain": host, "title": title, "rank": i, "score": round(sc, 2)})
        if len(out) == 2:
            break
    return out


# ---------------------------------------------------------------- one hospital

def entry_score(h: dict, loc: str) -> float:
    return max(name_score(h["name"], h["city"], loc),
               name_score(h.get("pos_name") or h["name"], h["city"], loc))


SEARCH_NAMES = ("s", "q", "query", "search", "keyword", "keywords", "term", "k", "searchtext", "search_api_fulltext")


def site_search_urls(body: bytes, base: str, words=("price transparency", "price")) -> list[str]:
    """Search URLs for the site's own search box: its form if the page has one, else WordPress's ?s=."""
    text = http.decode_text(body)
    for m in re.finditer(r"<form\b([^>]*)>(.*?)</form>", text, re.I | re.S):
        attrs, inner = m.group(1), m.group(2)
        if re.search(r'method\s*=\s*["\']?post', attrs, re.I):
            continue
        name = next((n for n in re.findall(r'<input\b[^>]*\bname\s*=\s*["\']([^"\']+)', inner, re.I)
                     if n.lower() in SEARCH_NAMES), None)
        if name:
            act = re.search(r'action\s*=\s*["\']([^"\']*)', attrs, re.I)
            url = up.urljoin(base, htmlmod.unescape(act.group(1)) if act and act.group(1) else base)
            return [url + ("&" if "?" in url else "?") + up.urlencode({name: w}) for w in words]
    if "wp-content" in text or "wp-json" in text:
        root = up.urljoin(base, "/")
        return [root + "?" + up.urlencode({"s": w}) for w in words]
    return []


NOT_THE_HOSPITAL = re.compile(r"counsel|clinic|pharmac|urgent|imaging|laborator|\blab\b|physician|practice|primary care|"
                              r"family medicine|therapy|dental|wellness|fitness|foundation|career|volunteer|auxiliary|"
                              r"home health|hospice|nursing home|senior living|pediatrics|express care|walk[- ]in", re.I)


def hospital_page(links, h: dict, domain: str) -> str:
    """On a health system's site, its link for this hospital (e.g. a Hospitals menu item). A clinic,
    counseling centre, pharmacy... in the same town is not the hospital ('Corry Counseling of LECOM
    Health' scored 0.91 for LECOM Health Corry Memorial Hospital, the town being Corry)."""
    best, best_sc = "", 0.0
    own = h["name"].lower()
    for u, t in links:
        if any(m.group(0).lower() not in own for m in NOT_THE_HOSPITAL.finditer(t)):
            continue
        if same_site(u, domain) and 3 <= len(t) <= 120:
            sc = name_score(h["name"], h.get("city", ""), t)
            if sc > best_sc:
                best, best_sc = u.split("#")[0], sc
    return best if best_sc >= 0.8 else ""


def read_site(pol: Polite, h: dict, domain: str, home_url: str = "") -> dict:
    """What a candidate website says about this hospital. `home_url`: start from this address
    (the site the person handed over) instead of https://www.<domain>/."""
    site = {"domain": domain, "lists": "", "score": 0.0, "mrf": "", "issue": "", "shows": "",
            "price_page": "", "claims": False, "estimator": "", "files": [], "shared": False, "hospital_page": "",
            "entry_files": [], "file_match": False,
            "found_by": ""}
    pol.show(f"Reading cms-hpt.txt on {domain}")
    got = pol.fetch_hpt(domain)  # cms-hpt.txt: required to be open, so no robots.txt check
    site["issue"] = got["domain"]["access_issue"] if got["domain"]["source"] != "live" else ""
    best = max(got["entries"], key=lambda e: entry_score(h, e.get("location_name", "")), default=None)
    if best:
        site.update(lists=best.get("location_name", ""), score=entry_score(h, best.get("location_name", "")),
                    mrf=best.get("mrf_url", ""))
        if len(got["entries"]) > 1:
            site["lists"] += f" (+{len(got['entries']) - 1} other entries)"
        # A system's cms-hpt.txt lists a file per hospital: keep them, closest name first.
        ranked = sorted(got["entries"], key=lambda e: -entry_score(h, e.get("location_name", "")))
        site["entry_files"] = list(dict.fromkeys(e["mrf_url"] for e in ranked if e.get("mrf_url")))
    pol.show(f"cms-hpt.txt on {domain}: " + (f"lists {site['lists']} (match {site['score']:.2f})" if site["lists"]
             else (site["issue"] or "nothing usable")))
    home = None
    for start in ([home_url] if home_url else [f"https://www.{domain}/", f"https://{domain}/"]):
        f = pol.page(start)
        if f and f.status == 200 and f.body:
            home = f
            break
        if f and f.status in (403, 202, 429):
            site["issue"] = site["issue"] or f"home page refused automated access (HTTP {f.status})"
    if not home:
        return site
    links, text = parse_page(home.body, home.final_url)
    site["shows"] = address_shown(text, h) or ("home page shows the hospital's name" if name_shown(text, h["name"]) else "")
    pol.show(f"Home page: {site['shows'] or 'no address or name of this hospital found'}")
    # A health system's site (several hospitals): note its page for this hospital, and look there too.
    others = [e for e in got["entries"] if entry_score(h, e.get("location_name", "")) < 0.6]
    hp = hospital_page(links, h, domain)
    if hp and (len(got["entries"]) > 1 or others or site["score"] < 0.8):
        site.update(shared=True, hospital_page=hp)
        pol.show(f"Shared health-system site; it has a page for this hospital: {hp}")
        f = pol.page(hp)
        if f and f.status == 200 and f.body:
            hl, htext = parse_page(f.body, f.final_url)
            links = hl + links
            if not site["shows"].startswith("home page shows") or "name" in site["shows"]:
                site["shows"] = (address_shown(htext, h) or site["shows"]).replace("home page", "hospital's page")
    pages = price_links(links, domain)[:MAX_PAGES]
    if pages:
        site["found_by"] = "link on the page"
    # Search deeper only on a site with some sign it is this hospital's: centaurihs.com, a vendor's
    # site wrongly listed for two hospitals, was hunted through blog pages, a PDF and 'Talk to an expert'.
    evidence = site["score"] >= 0.6 or bool(site["shows"]) or bool(site["hospital_page"])
    if not pages and not evidence:
        pol.show(f"No price link on {domain}, and nothing shows it is this hospital's site; not searching it further")
    if not pages and evidence:   # as a person does: follow whatever looks most like the way to prices, in any order
        pages, trail = hunt_price_pages(pol, links, domain, start=home.final_url)
        if pages:
            site["found_by"] = "followed " + " > ".join(trail) if trail else "billing or patients section"
            pol.show(f"Found a price link via {' > '.join(trail)}: {pages[0]}")
    if not pages and evidence:   # last resort, as a person does: the site's own search box
        for su in site_search_urls(home.body, home.final_url)[:2]:
            pol.show(f"No price link found; using the site's search: {su}")
            f = pol.page(su)
            if not (f and f.status == 200 and f.body):
                continue
            sl, _ = parse_page(f.body, f.final_url)
            pages = [u for u in price_links(sl, domain) if "?" not in u or "s=" not in u][:MAX_PAGES]
            if pages:
                site["found_by"] = "site search"
                pol.show(f"Site search found: {pages[0]}")
                break
    pol.show(f"Price-transparency links on the home page: {len(pages)}" + (f" (first: {pages[0]})" if pages else ""))
    found = file_links([(u, t) for u, t in links if PRICE_LINK.search(t) or FILE_TEXT.search(t)])
    est = [u for u, t in links if ESTIMATOR.search(t)]
    pages, followed = list(pages), set()
    for p in pages:
        if p in followed or len(followed) >= MAX_PAGES + 2:
            continue
        followed.add(p)
        f = pol.page(p)
        if not (f and f.status == 200 and f.body):
            continue
        pl, ptext = parse_page(f.body, f.final_url)
        if not file_links(pl):   # e.g. a 'Pricing' page whose file is one click on, under 'Price Transparency'
            more = [u for u, t in pl if STRONG_PRICE.search(t) and u not in followed and u not in pages]
            pages.extend(price_links([(u, t) for u, t in pl if u in more], domain)[:2])
        pol.show(f"Price page: {len(file_links(pl))} file link(s)" + ("; it says the file is machine readable"
                 if CLAIM.search(ptext) else ""))
        site["price_page"] = site["price_page"] or f.final_url
        site["claims"] = site["claims"] or bool(CLAIM.search(ptext))
        found += file_links(pl)
        est += [u for u, t in pl if ESTIMATOR.search(t)]
        if found:
            break
    site["files"] = rank_files(found, h)   # this hospital's first, e.g. among a system's 8 'Download' rows
    site["file_match"] = files_name_hospital(found, h)
    if site["file_match"] and not evidence:
        pol.show("The price page lists a file for this hospital")
    site["estimator"] = est[0] if est else ""
    return site


def review(pol: Polite, h: dict, leads: list[str], eins: set[str], search_key: str = "") -> dict:
    _current.ccn = h["ccn"]
    now = (h.get("hpt_txt_domain") or "").lower()
    hits = []
    if search_key:
        hits = search_hits(h, search_key, pol.sess)
        pol.show("Search: " + ("; ".join(f"#{x['rank']} {x['domain']} ({x['title'][:60]})" for x in hits)
                               or "no result matching the hospital's name"))
    cands = list(dict.fromkeys(d for d in [now, *[x["domain"] for x in hits], *leads] if d))
    sites = [read_site(pol, h, d) for d in cands]
    by = {s["domain"]: s for s in sites}

    def by_address(s):
        return bool(s["shows"]) and "hospital's name" not in s["shows"]

    def strength(s):
        return (s["score"] >= 0.8) * 3 + by_address(s) * 2 + bool(s["shows"]) + (s["score"] >= 0.6) + s["score"] + \
            s.get("file_match", False) * 2

    # Only a website with some evidence can be "best": its cms-hpt.txt names the hospital, or its home
    # page shows the address or name. A site we could not read is never picked for lack of a rival.
    best = max((s for s in sites if s["score"] >= 0.6 or s["shows"] or s.get("file_match")), key=strength, default=None)
    cur = by.get(now, {})
    files = []
    # Check the best website's files; with no best, the current website's, so a reviewer can see
    # whose file the Hub is pointing at (e.g. a parent system's or another hospital's).
    src = best or (cur if cur and (cur.get("mrf") or cur.get("files")) else None)
    if src:
        # On a system site the first file may be a sister hospital's (Freeman Neosho for Siloam Springs):
        # keep checking until a file names this hospital.
        many = src.get("shared") or len(src.get("entry_files", [])) > 1 or len(src.get("files", [])) > MAX_FILES
        for u in dict.fromkeys([src["mrf"]] * bool(src["score"] >= 0.6 or src is cur) + src["files"]
                               + src.get("entry_files", [])[:6 if many else 0]):
            if not u or len(files) >= (MAX_FILES + 3 if many else MAX_FILES):
                continue
            files.append(check_file(pol, u, h, eins))
            # A good file ends the search, unless it is over a year old: cms-hpt.txt often still points at
            # last year's file while the price page has the new one (Troy, Atmore, Caldwell, Wyandot).
            if files[-1].get("ok") and files[-1].get("names_hospital") == "yes" and not stale(files[-1]):
                break
    named = [x for x in files if x.get("ok") and x.get("names_hospital") == "yes"]
    f = (min(named, key=lambda x: (stale(x), x.get("age") if x.get("age") is not None else STALE_DAYS), default=None)
         or next((x for x in files if x.get("ok") and x.get("names_hospital") != "no"), None)
         or next((x for x in files if x.get("ok")), None)
         or (files[0] if files else {}))
    sample = ""
    if f.get("body"):
        SAMPLES.mkdir(parents=True, exist_ok=True)
        ext = "json" if f["kind"] == "json" else "csv" if f["kind"] == "csv" else "txt"
        p = SAMPLES / f"{h['ccn']}.{ext}"
        p.write_bytes(f["body"])
        sample = str(p.relative_to(ROOT))

    # verdicts
    # Confirmed means: cms-hpt.txt names this hospital, or the home page shows its street address and
    # the site has a price file. The name alone is weak: a system's site lists all its hospitals.
    best_ok = bool(best) and (best["score"] >= 0.8 or (by_address(best) and bool(best["files"] or best["mrf"])))
    switch = bool(best) and best["domain"] != now and best_ok and strength(best) > strength(cur) if cur else best_ok
    blocked = [f"{s['domain']}: {s['issue']}" for s in sites if s["issue"]] + \
        [x["notes"][0] for x in files if x.get("blocked")]
    if switch:
        verdict = "better website found"
    elif best_ok and best["domain"] == now:
        verdict = "current website confirmed"
    elif blocked and not best_ok:
        verdict = "blocked: check in a browser"
    else:
        verdict = "needs a person"
    mr = file_verdict(f)
    pol.show(f"File: {mr}")
    todo = []
    if verdict != "current website confirmed":
        todo.append("Confirm the website belongs to this hospital (name and address on the site)")
    if best and best["score"] < 0.8 and (best["files"] or best["mrf"]) and f.get("names_hospital") == "":
        todo.append("Confirm the price file is this hospital's, not a sister hospital's or the parent system's")
    if f and (not f.get("ok") or f.get("names_hospital") == "no"):
        todo.append("Open the file: is it readable data with this hospital's prices?")
    if best and best["claims"] and f and not f.get("ok") and not f.get("unchecked") and not f.get("blocked"):
        todo.append("The price page says the file is machine readable, but the automatic check did not agree")
    if not files:
        todo.append("Find the price transparency page by hand (menu, footer, or Patients/Billing section)")
    if best and best["shared"]:
        todo.append("Shared health-system site: check that the system's price file covers this hospital, "
                    "or that its own page links a file")
    if blocked:
        todo.append("Website or file refused our crawler: check it in a browser")
    row_suggest = ""
    if switch:
        row_suggest = (f"{h['ccn']},{best['domain']},manual,\"hospital website; its "
                       + ("cms-hpt.txt lists " + best["lists"].split(" (+")[0] if best["score"] >= 0.8 else best["shows"])
                       + f" (checked {dt.date.today()})\"")
    return {
        "ccn": h["ccn"], "name": h["name"], "address": h["address"], "city": h["city"], "state": h["state"],
        "zip": h["zip"], "status_now": h.get("txt_check", ""), "reason_now": h.get("txt_check_reason", ""),
        "website_now": now, "website_now_lists": cur.get("lists", ""), "website_now_score": cur.get("score", ""),
        "best_website": best["domain"] if best else "", "best_lists": best["lists"] if best else "",
        "best_score": best["score"] if best else "",
        "best_evidence": ("cms-hpt.txt lists the hospital" if best and best["score"] >= 0.8 else "")
        or (best["shows"] if best else ""),
        "home_page_shows": best["shows"] if best else "", "price_page": best["price_page"] if best else "",
        "price_page_claims_machine_readable": "yes" if best and best["claims"] else "",
        "estimator": best["estimator"] if best else "", "price_file": f.get("url", ""),
        "file_format": f.get("kind", ""), "file_template": f.get("template", ""),
        "file_names_hospital": f.get("names_hospital", ""), "file_hospital_name": f.get("hospital_name", ""),
        "file_address": f.get("address", ""), "file_ein": f.get("ein", ""),
        "file_last_updated_on": f.get("last_updated_on", ""), "file_age_days": f.get("age", "") if f else "",
        "file_notes": "; ".join(f.get("notes", [])), "sample": sample, "auto_verdict": verdict,
        "machine_readable": mr, "suggested_domains_row": row_suggest, "to_check": " | ".join(todo),
        "blocked": "; ".join(blocked),
        "shared_site": ("yes; page for this hospital: " + best["hospital_page"]) if best and best["shared"] else "",
        "price_link_found_by": best["found_by"] if best else "",
        "search_hits": "; ".join(f"#{x['rank']} {x['domain']}" for x in hits),
        "candidates": json.dumps([{k: s[k] for k in ("domain", "lists", "score", "shows", "issue", "price_page")}
                                  | {"files": s["files"][:5]} for s in sites]),
        "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
    }


# ---------------------------------------------------------------- inputs and outputs

def unsure_hospitals(ccns=None, reason: str = "") -> list[dict]:
    seen, out = set(), []
    with CATALOG.open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["ccn"] in seen:
                continue
            seen.add(r["ccn"])
            if ccns:
                if r["ccn"] in ccns:
                    out.append(r)
                continue
            if r["hpt_exempt"] == "True" or r.get("exempt_note", "").startswith("possibly"):
                continue
            if r["txt_check"] in ("pass", "fail"):
                continue
            if reason and reason.lower() not in r["txt_check_reason"].lower():
                continue
            out.append(r)
    return out


RUN_LOG_COLS = ["tool", "run", "started", "finished", "wall_seconds", "wall_time", "hospitals", "finished_ok",
                "workers", "time_limit", "settings", "results", "sum_hospital_seconds", "speedup"]


def fmt_duration(sec: float) -> str:
    h, rem = divmod(int(round(sec)), 3600)
    m, s_ = divmod(rem, 60)
    return f"{h}:{m:02d}:{s_:02d}"


def log_run(tool: str, run: str, started: "dt.datetime", hospitals: int, finished_ok: bool, **extra) -> Path:
    """One line per run of a tool in data/review/run-log.csv: when it started and finished, the whole
    run's wall-clock time, and its settings, so runs can be compared (8 against 32 workers, say)."""
    import datetime as _dt
    end = _dt.datetime.now(_dt.timezone.utc)
    wall = (end - started).total_seconds()
    summed = extra.pop("sum_hospital_seconds", "")
    row = {"tool": tool, "run": run or "main", "started": started.isoformat(timespec="seconds"),
           "finished": end.isoformat(timespec="seconds"), "wall_seconds": f"{wall:.0f}", "wall_time": fmt_duration(wall),
           "hospitals": hospitals, "finished_ok": "yes" if finished_ok else "stopped",
           "sum_hospital_seconds": f"{summed:.0f}" if summed != "" else "",
           "speedup": f"{summed / wall:.1f}" if summed != "" and wall > 0 else "", **extra}
    path = REVIEW_DIR / "run-log.csv"
    new = not path.exists()
    REVIEW_DIR.mkdir(parents=True, exist_ok=True)
    with path.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=RUN_LOG_COLS, extrasaction="ignore")
        if new:
            w.writeheader()
        w.writerow(row)
    print(f"Run time: {fmt_duration(wall)} for {hospitals} hospitals -> {path}", flush=True)
    return path


def reviewed_by_hand() -> set[str]:
    """CCNs with a decision from the review page or the assisted browser."""
    out = set()
    for p in (REVIEW_DIR / "manual_checks.csv", REVIEW_DIR / "assisted-decisions.csv"):
        if p.exists():
            with p.open(newline="", encoding="utf-8") as f:
                out |= {r["ccn"].zfill(6) for r in csv.DictReader(f) if r.get("ccn")}
    return out


def load_leads() -> dict[str, list[str]]:
    leads: dict[str, list[str]] = {}
    with (REG_DIR / "domain_leads.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            leads.setdefault(r["ccn"], []).extend(r["domains"].split())
    with (REG_DIR / "hospitals.csv").open(newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            for c in ("domains", "web_claude", "web_system_rule", "web_wikidata", "web_tpafs", "web_sutton",
                      "web_osm", "web_inferred", "web_llm"):
                leads.setdefault(r["ccn"], []).extend((r.get(c) or "").split())
    return {k: list(dict.fromkeys(d.lower().removeprefix("www.") for d in v)) for k, v in leads.items()}


def load_eins() -> dict[str, set[str]]:
    out: dict[str, set[str]] = {}
    p = ROOT / "data" / "ccn_ein.csv"
    if p.exists():
        with p.open(newline="", encoding="utf-8") as f:
            for r in csv.DictReader(f):
                if r.get("ein"):
                    out.setdefault(r["ccn"], set()).add(r["ein"].replace("-", ""))
    return out


def write_queue(rows: list[dict], path: Path | None = None) -> None:
    path = path or OUT
    path.parent.mkdir(parents=True, exist_ok=True)
    old = {}
    if path.exists():
        with path.open(newline="", encoding="utf-8") as f:
            old = {r["ccn"]: r for r in csv.DictReader(f)}
    old.update({r["ccn"]: r for r in rows})  # a partial run updates its hospitals and keeps the rest
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=QUEUE_COLS, extrasaction="ignore")
        w.writeheader()
        order = {"better website found": 0, "needs a person": 1, "blocked: check in a browser": 2,
                 "current website confirmed": 3}
        for r in sorted(old.values(), key=lambda r: (order.get(r["auto_verdict"], 9), r["state"], r["name"])):
            w.writerow(r)


def write_page(path: Path | None = None, queue: Path | None = None) -> None:
    path, queue = path or PAGE, queue or OUT
    with queue.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    tpl = (Path(__file__).resolve().parent / "review_template.html").read_text(encoding="utf-8")
    data = json.dumps(rows, ensure_ascii=False).replace("</", "<\\/")
    path.write_text(tpl.replace("/*DATA*/[]", data), encoding="utf-8")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ccn", nargs="*", help="only these CCNs (any status)")
    ap.add_argument("--reason", default="", help='only hospitals whose reason contains this, e.g. "uncertain match"')
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--verbose", action="store_true", help="print every step (sites tried, links followed, files read)")
    ap.add_argument("--watch", action="store_true",
                    help="show the crawler's steps in a browser window you can pause (one hospital at a time)")
    ap.add_argument("--watch-delay", type=float, default=1.5, help="seconds to hold each step in watch mode")
    ap.add_argument("--chrome", action="store_true", help="watch mode: use your installed Google Chrome")
    ap.add_argument("--search", action="store_true",
                    help="also search each hospital's name (Brave Search API; set BRAVE_SEARCH_API_KEY)")
    ap.add_argument("--skip-reviewed", action="store_true",
                    help="leave out hospitals already decided by hand (review page or assist_review.py)")
    ap.add_argument("--page-only", action="store_true", help="rebuild review.html from queue.csv without crawling")
    a = ap.parse_args(argv)
    if a.page_only:
        write_page()
        print(f"review page -> {PAGE}")
        return
    hs = unsure_hospitals(set(a.ccn) if a.ccn else None, a.reason)
    if a.skip_reviewed:
        done = reviewed_by_hand()
        hs = [h for h in hs if h["ccn"] not in done]
        print(f"  skipping {len(done)} hospitals already reviewed by hand")
    if a.limit:
        hs = hs[:a.limit]
    leads, eins = load_leads(), load_eins()
    key = ""
    if a.search:
        import os
        key = os.environ.get("BRAVE_SEARCH_API_KEY", "")
        if not key:
            sys.exit("--search needs a Brave Search API key in BRAVE_SEARCH_API_KEY (https://brave.com/search/api/)")
    rows = []
    if a.watch:
        from watch_browser import WatchPolite
        listen_for_stop()
        with WatchPolite(delay=a.watch_delay, chrome=a.chrome) as pol:
            for i, h in enumerate(hs, 1):
                if STOP.is_set():
                    break
                pol.hospital(h, i, len(hs))
                try:
                    rows.append(review(pol, h, leads.get(h["ccn"], []), eins.get(h["ccn"], set()), key))
                    pol.show(f"Result: {rows[-1]['auto_verdict']}")
                except (pol.Closed, Stopped):
                    print("  stopped; saving what is done", file=sys.stderr)
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"  {h['ccn']} {h['name']}: {type(e).__name__}: {e}", file=sys.stderr)
        write_queue(rows)
        write_page()
        print(f"{len(rows)} hospitals checked\nqueue -> {OUT}\nreview page -> {PAGE}")
        return
    pol = Polite()
    pol.verbose = a.verbose
    t0 = time.monotonic()
    started: dict[str, float] = {}

    def run_one(h):
        if STOP.is_set():
            raise Stopped()
        started[h["ccn"]] = time.monotonic()
        print(f"  started  {h['ccn']} {h['name'][:45]}", flush=True)
        return review(pol, h, leads.get(h["ccn"], []), eins.get(h["ccn"], set()), key)

    print(f"Checking {len(hs)} hospitals, {a.workers} at a time. Each can take a minute or two "
          f"(several websites, a pause between requests, slow sites). --verbose shows every step.", flush=True)
    listen_for_stop()
    ex = ThreadPoolExecutor(max_workers=a.workers)
    futs = {ex.submit(run_one, h): h for h in hs}
    from concurrent.futures import FIRST_COMPLETED, wait

    def finished():
        pending, i = set(futs), 0
        while pending:
            done, pending = wait(pending, timeout=30, return_when=FIRST_COMPLETED)
            if not done:      # nothing finished for 30 s: say what it is still on
                now = time.monotonic()
                on = [f"{futs[f]['ccn']} {futs[f]['name'][:30]} ({(now - started[futs[f]['ccn']]) / 60:.1f} min)"
                      for f in pending if futs[f]["ccn"] in started]
                if on:
                    print("           still working on: " + "; ".join(on), flush=True)
                continue
            for f in done:
                i += 1
                yield i, f
    try:
        for i, fu in finished():
            h = futs[fu]
            took = time.monotonic() - started.get(h["ccn"], t0)
            try:
                r = fu.result()
                rows.append(r)
                print(f"  [{i}/{len(hs)}] {h['ccn']} {h['name'][:40]:40} {r['auto_verdict']}; "
                      f"file: {r['machine_readable'][:45]} ({took:.0f} s)", flush=True)
            except Stopped:
                continue
            except Exception as e:  # noqa: BLE001  (one bad website must not stop the run)
                print(f"  [{i}/{len(hs)}] {h['ccn']} {h['name'][:40]}: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            left = len(hs) - i
            if left and i >= 2 and not STOP.is_set():
                est = (time.monotonic() - t0) / i * left / 60
                if est >= 1:
                    print(f"           about {est:.0f} min left, if the rest go like these", flush=True)
    finally:
        ex.shutdown(wait=False, cancel_futures=True)
    if STOP.is_set():
        print(f"Stopped. Saved the {len(rows)} hospital(s) finished; run again to check the rest.", flush=True)
    write_queue(rows)
    write_page()
    from collections import Counter
    print(Counter(r["auto_verdict"] for r in rows))
    print(f"queue -> {OUT}\nreview page -> {PAGE}")


if __name__ == "__main__":
    main()

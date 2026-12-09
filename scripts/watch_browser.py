"""Watch the review crawler work, in a browser window.

Used by `python scripts/review_hospitals.py --watch`. The crawler opens each web page (home pages,
price-transparency pages, cms-hpt.txt) in a visible window instead of in the background, and a bar
across the top of the window says what it is doing and what it found. You can pause it, step one
action at a time, and slow it down or speed it up.

The window identifies itself with the Hub's user agent, as the background crawler does, and the same
rules hold: robots.txt is respected, one hospital at a time, and a page that refuses the crawler or
asks to prove you're human is recorded as refused, never worked around. Price files are not opened in
the window (that would start a download); the crawler reads their first 64 KB in the background and
the bar shows the result.
"""

from __future__ import annotations

import sys
import time
import urllib.parse as up
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import review_hospitals as rh  # noqa: E402
from concurrent.futures import ThreadPoolExecutor  # noqa: E402

from hpthub import hpttxt, http  # noqa: E402

_BG = ThreadPoolExecutor(max_workers=2)

BAR_JS = r"""
(() => {
  if (window.top !== window || window.__hptw) return; window.__hptw = 1;
  const css = `:host{all:initial}*{box-sizing:border-box;font:13px/1.4 system-ui,sans-serif}
  .bar{position:fixed;left:0;right:0;top:0;z-index:2147483647;background:#14202a;color:#fff;padding:8px 12px;
       box-shadow:0 2px 12px rgba(0,0,0,.35);display:flex;gap:12px;align-items:flex-start}
  .main{flex:1;min-width:0}.h{font-weight:700}.step{color:#9fd3ff;margin-top:2px;word-break:break-word}
  .log{color:#c5ced4;font-size:12px;max-height:70px;overflow:auto;margin-top:4px}
  button{cursor:pointer;border:1px solid #51606b;background:#22313c;color:#fff;border-radius:7px;padding:4px 9px;font-weight:600;margin-left:4px}
  button.on{background:#b7791f;border-color:#b7791f}.ctl{white-space:nowrap}.s{color:#c5ced4;font-size:12px}`;
  let host, root, S = {};
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  function draw() {
    if (!root) return;
    root.innerHTML = `<style>${css}</style><div class="bar"><div class="main">
      <div class="h">${esc(S.hospital)} <span class="s">${esc(S.where)}</span></div>
      <div class="step">${esc(S.step)}</div>
      <div class="log">${(S.log || []).slice(-6, -1).reverse().map(l => '· ' + esc(l)).join('<br>')}</div></div>
      <div class="ctl"><span class="s">${S.paused ? 'paused' : (S.delay + ' s/step')}</span>
       <button data-a="pause" class="${S.paused ? 'on' : ''}">${S.paused ? 'Resume' : 'Pause'}</button>
       <button data-a="step" ${S.paused ? '' : 'disabled'}>Next step</button>
       <button data-a="slower">Slower</button><button data-a="faster">Faster</button>
       <button data-a="hide">Hide bar</button></div></div>`;
    root.querySelectorAll('button[data-a]').forEach(b => b.onclick = async e => {
      e.preventDefault(); e.stopPropagation();
      if (b.dataset.a === 'hide') { host.style.display = 'none'; return; }
      S = await window.hptWatch(b.dataset.a); draw();
    });
  }
  window.__hptwRender = s => { S = s; draw(); };
  const mount = async () => {
    host = document.createElement('div'); root = host.attachShadow({mode: 'open'});
    document.documentElement.appendChild(host);
    try { S = await window.hptWatch('state'); } catch (e) {}
    draw();
  };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount); else mount();
})();
"""


def read_hpt_in(page, domain: str, urls=None, check=lambda: None, wait=lambda host: None) -> tuple[dict | None, list]:
    """Read cms-hpt.txt through a browser page (sites that ignore scripts' requests answer browsers):
    (the result as discover.fetch_domain gives it, or None; what was tried)."""
    tried = []
    for host, url in urls or [(h, f"https://{h}/cms-hpt.txt") for h in ("www." + domain, domain)]:
        try:
            wait(host)
            resp = page.goto(url, wait_until="domcontentloaded", timeout=20000)
        except Exception as e:  # noqa: BLE001
            tried.append(f"{host}: {type(e).__name__}")
            continue
        check()
        st = resp.status if resp else None
        try:
            body = resp.body() if resp else b""
        except Exception:  # noqa: BLE001
            body = page.inner_text("body").encode()
        text = http.decode_text(body)
        if st == 200 and "location-name" in text.lower():
            parsed = hpttxt.parse(text)
            entries = [dict(domain=domain, **e.as_dict()) for e in parsed.entries] if parsed.ok else []
            return {"domain": {"domain": domain, "url": url, "final_url": page.url, "http_status": st,
                               "access_issue": "", "source": "live"}, "entries": entries}, tried
        tried.append(f"{host}: HTTP {st}" + ("" if st != 200 else " but no cms-hpt.txt entries"))
    return None, tried


class WatchPolite(rh.Polite):
    """The crawler's fetcher, showing its web pages and steps in a visible window."""

    class Closed(Exception):
        """The person closed the window."""

    def __init__(self, delay: float = 1.5, chrome: bool = False, headless: bool = False, pause: float = rh.PAUSE):
        super().__init__(pause=pause)
        self.delay, self.chrome, self.headless = delay, chrome, headless
        self.paused, self.stepping = False, False
        self.state = {"hospital": "", "where": "", "step": "Starting…", "log": []}

    @classmethod
    def attach(cls, ctx, page, narrate, stopped, delay: float = 0.8):
        """Drive a window the person already has open (assisted mode's "Take over from here").
        Steps are narrated through `narrate(msg)`; `stopped()` true means hand control back."""
        self = cls(delay=delay)
        self._ctx, self.win, self._closed = ctx, page, False
        self._narrate, self._stopped = narrate, stopped
        return self

    # -- window
    def __enter__(self):
        from playwright.sync_api import sync_playwright
        self._pw = sync_playwright().start()
        self._browser = self._pw.chromium.launch(headless=self.headless, channel="chrome" if self.chrome else None)
        self._ctx = self._browser.new_context(user_agent=http.USER_AGENT, accept_downloads=False,
                                              no_viewport=not self.headless)
        self._ctx.expose_binding("hptWatch", self._on_control)
        self._ctx.add_init_script(BAR_JS)
        self.win = self._ctx.new_page()
        self.win.on("download", lambda d: d.cancel())
        self.win.on("close", lambda _p: setattr(self, "_closed", True))
        self._closed = False
        return self

    def __exit__(self, *exc):
        for x in (getattr(self, "_ctx", None), getattr(self, "_browser", None)):
            try:
                x and x.close()
            except Exception:  # noqa: BLE001
                pass
        try:
            self._pw.stop()
        except Exception:  # noqa: BLE001
            pass
        return False

    def _on_control(self, _source, action):
        if action == "pause":
            self.paused = not self.paused
        elif action == "step":
            self.stepping = True
        elif action == "slower":
            self.delay = min(round(self.delay * 1.5 + 0.25, 1), 20)
        elif action == "faster":
            self.delay = max(round(self.delay / 1.5, 1), 0)
        return self._snapshot()

    def _snapshot(self):
        return {**self.state, "paused": self.paused, "delay": self.delay}

    def _render(self):
        if getattr(self, "_narrate", None):
            return
        try:
            self.win.evaluate("s => window.__hptwRender && window.__hptwRender(s)", self._snapshot())
        except Exception:  # noqa: BLE001  (navigating)
            pass

    def _hold(self, seconds: float):
        """Keep the window responsive for `seconds`, then wait while paused until Resume or Next step."""
        end = time.monotonic() + seconds
        while time.monotonic() < end or (self.paused and not self.stepping):
            self._check_stop()
            self.win.wait_for_timeout(100)
        self.stepping = False

    # -- background requests (robots.txt, the start of a file) while the window stays responsive
    def _bg(self, fn, *args):
        """Run a slow request off the window's thread, checking for Stop every fifth of a second, so
        a site that never answers cannot freeze the window (IU Health's cms-hpt.txt did)."""
        fut = _BG.submit(fn, *args)
        while not fut.done():
            self._check_stop()
            self.win.wait_for_timeout(200)
        return fut.result()

    def range(self, url, rng, cap):
        return self._bg(rh.Polite.range, self, url, rng, cap)

    def allowed(self, url: str) -> bool:
        return self._bg(rh.Polite.allowed, self, url)

    def _hpt_urls(self, domain: str):
        return [(h, f"https://{h}/cms-hpt.txt") for h in ("www." + domain, domain)]

    def fetch_hpt(self, domain: str) -> dict:
        """Read cms-hpt.txt in the window (where the person can see it) and parse what the window got.
        Falls back to a background fetch, which Stop can interrupt."""
        got, tried = read_hpt_in(self.win, domain, self._hpt_urls(domain), self._check_stop, self._wait)
        self._render()
        if got:
            return got
        got = self._bg(rh.discover.fetch_domain, self.sess, domain)
        if not got["entries"] and not got["domain"]["access_issue"]:
            got["domain"]["access_issue"] = "; ".join(tried)
        return got

    # -- what the crawler calls
    def hospital(self, h: dict, i: int, n: int):
        self.state.update(hospital=f"{h['name']} (CCN {h['ccn']})",
                          where=f"{h.get('city', '')}, {h.get('state', '')} · {i} of {n}", log=[])
        self.show("Starting")

    def _check_stop(self):
        if self._closed or self.win.is_closed() or rh.STOP.is_set() or (getattr(self, "_stopped", None) and self._stopped()):
            raise self.Closed()

    def show(self, msg: str, url: str | None = None) -> None:
        self._check_stop()          # before every step, so Stop works even with no delay between steps
        self.state["step"] = msg
        self.state["log"] = (self.state["log"] + [msg])[-30:]
        if getattr(self, "_narrate", None):
            self._narrate(msg)
        if url:   # e.g. cms-hpt.txt: a small text file, shown in the window
            try:
                self._wait(up.urlparse(url).netloc.lower())
                self.win.goto(url, wait_until="domcontentloaded", timeout=20000)
            except Exception:  # noqa: BLE001
                pass
        self._render()
        self._hold(self.delay)

    def page(self, url: str, robots: bool = True) -> http.Fetched | None:
        """Open a web page in the window and hand its HTML to the crawler."""
        if robots and not self.allowed(url):
            self.show(f"robots.txt asks crawlers not to open {url}; skipped")
            return None
        self.show(f"Opening {url}")
        self._wait(up.urlparse(url).netloc.lower())
        try:
            resp = self.win.goto(url, wait_until="domcontentloaded", timeout=30000)
        except Exception as e:  # noqa: BLE001
            return http.Fetched(url, url, None, "", None, "", b"", False, f"{type(e).__name__}: {str(e)[:150]}")
        if self._closed:
            raise self.Closed()
        st = resp.status if resp else None
        ctype = (resp.headers.get("content-type", "") if resp else "")
        try:
            self.win.wait_for_load_state("load", timeout=8000)   # let menus that are built by script appear
        except Exception:  # noqa: BLE001
            pass
        if st == 200 and not _challenge(self.win.content().encode("utf-8")[:20000]):
            self._open_menus()
        body = self.win.content().encode("utf-8")
        if st in (403, 429, 503) or (st == 200 and _challenge(body)):
            self.show(f"{up.urlparse(url).netloc} refused the crawler (HTTP {st}) or asks to prove you're human; "
                      "over to you" if getattr(self, "_narrate", None) else
                      f"{up.urlparse(url).netloc} refused the crawler (HTTP {st}); left for a person")
            st = 403
        self._render()
        return http.Fetched(url, self.win.url, st, ctype, len(body), "", body, False)


    # -- step 3 of the manual routine: the price link is often inside the ☰ menu, under Contact
    def _has_price_link(self) -> bool:
        return self.win.evaluate(f"() => [...document.querySelectorAll('a[href]')].some(a => {PRICE_RE}.test(a.textContent))")

    def _open_menus(self):
        if self._has_price_link():
            return
        if self.win.evaluate(OPEN_MENU_JS):
            self.show("No price link on the page; opening the ☰ menu")
            self.win.wait_for_timeout(700)
            if self._has_price_link():
                self.show("Price link found in the menu")
                return
        for word in SECTIONS:
            how = self.win.evaluate(OPEN_SECTION_JS, word)
            if not how:
                continue
            self.show(f"Opening {word} in the menu" + (" (its page)" if how == "page" else ""))
            if how == "page":
                try:
                    self.win.wait_for_load_state("load", timeout=15000)
                except Exception:  # noqa: BLE001
                    pass
            self.win.wait_for_timeout(700)
            if self._has_price_link():
                self.show(f"Price link found under {word}")
                return
        self.show("No price link in the menus either")


PRICE_RE = r"/price[\s_-]*transparen|standard[\s_-]*charge|chargemaster|machine[\s-]*readable|price[\s_-]*estimat|hospital[\s_-]*charges/i"
SECTIONS = ["Contact", "Patients", "Patient Resources", "Patients & Visitors", "Patient Information", "Billing",
            "Billing & Insurance", "Billing Information", "Financial Information", "Patient Info",
            "Financial Services", "About", "About Us", "Resources"]
# Clicks the first visible menu button (☰), if any. Returns whether one was clicked.
OPEN_MENU_JS = r"""() => {
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'; };
  const sel = ['button[aria-label*="menu" i]', 'a[aria-label*="menu" i]', '[class*="hamburger" i]', '[class*="menu-toggle" i]',
               '[class*="nav-toggle" i]', '[class*="navbar-toggler" i]', 'button[aria-controls*="menu" i]', 'button[aria-controls*="nav" i]',
               '[class*="mobile-menu" i] button', 'button[class*="menu" i]'];
  for (const s of sel) for (const e of document.querySelectorAll(s)) if (vis(e)) { e.click(); return true; }
  return false;
}"""
# Opens a menu section by its name: its expand button if it has one, else the link itself.
# Returns "expanded", "page" (followed the link) or "" (no such section).
OPEN_SECTION_JS = r"""word => {
  const vis = e => { const r = e.getBoundingClientRect(); return r.width > 0 && r.height > 0; };
  const norm = t => (t || '').replace(/\s+/g, ' ').trim().toLowerCase();
  const w = word.toLowerCase();
  const items = [...document.querySelectorAll('a, button, [role="button"], li > span, summary')]
    .filter(e => norm(e.textContent) === w && vis(e));
  for (const e of items) {
    const box = e.closest('li') || e.parentElement;
    const toggle = box && [...box.querySelectorAll('button, [aria-expanded], [class*="toggle" i], [class*="arrow" i], [class*="chevron" i]')]
      .find(t => t !== e && vis(t) && !t.closest('ul ul li'));
    if (e.tagName !== 'A' || e.getAttribute('aria-expanded') !== null || !e.getAttribute('href') || e.getAttribute('href') === '#') {
      e.click(); return 'expanded';
    }
    if (toggle) { toggle.click(); return 'expanded'; }
    e.click(); return 'page';
  }
  return '';
}"""


def _challenge(body: bytes) -> bool:
    """A bot-check page ('verify you are human'), which the crawler must not try to pass."""
    b = body[:20000].lower()
    return any(k in b for k in (b"cf-challenge", b"challenge-platform", b"verify you are human",
                                b"are you a robot", b"captcha-delivery", b"px-captcha"))

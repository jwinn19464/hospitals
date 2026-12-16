"""The assisted review window, driven by a script standing in for a person, against a fake
hospital site on this machine. Skipped where Playwright or its browser is not installed."""

import csv
import json
import http.server
import threading

import pytest

pw = pytest.importorskip("playwright.sync_api")

from scripts import assist_review as ar  # noqa: E402

CSV = ("hospital_name,last_updated_on,version,location_name,hospital_address\n"
       "Reagan Hospital District,2026-10-01,2.2.0,Reagan Hospital District,\"1300 N Main, Big Lake, TX 76932\"\n"
       "description,code|1,code|1|type,setting,standard_charge|gross,payer_name,plan_name,standard_charge|negotiated_dollar\n"
       "Office visit,99213,CPT,outpatient,250,Aetna,PPO,200\n")
PAGES = {
    "/": "<html><body><h1>Reagan Hospital District</h1><p>1300 North Main Big Lake, TX 76932</p>"
         "<nav><a href='/price'>Price Transparency</a></nav></body></html>",
    "/tab": "<html><body><a href='/price' target='_blank' id='nt'>Prices (opens a new tab)</a></body></html>",
    "/price": "<html><body><a href='/files/756003050_reagan_standardcharges.csv' id='dl'>Hospital Charges Listing "
              "(machine readable format)</a> <a href='/files/other_standardcharges.csv' id='pick'>Other file</a></body></html>",
}


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def do_HEAD(self):
        self._head_only = True
        self.do_GET()

    def do_GET(self):
        if self.path.startswith("/slow.png"):          # a page part that takes a while (a slow site)
            import time as _t
            _t.sleep(3)
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if self.path.startswith("/files/") or self.path.startswith("/inline/"):
            body = CSV.encode()
            self.send_response(206 if "Range" in self.headers else 200)
            self.send_header("Content-Type", "text/csv")
            if self.path.startswith("/files/"):      # /inline/ is shown in the tab, like a big text file
                self.send_header("Content-Disposition", "attachment; filename=" + self.path.rsplit("/", 1)[-1])
            if "Range" in self.headers:
                self.send_header("Content-Range", f"bytes 0-{len(body) - 1}/{len(body)}")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if not getattr(self, "_head_only", False):
                self.wfile.write(body)
            return
        body = PAGES.get(self.path, "<html>not found</html>").encode()
        self.send_response(200 if self.path in PAGES else 404)
        self.send_header("Content-Type", "text/html")
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture
def site():
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_port}"
    srv.shutdown()


def _root(page):
    return "[...document.querySelectorAll('div')].map(d => d.shadowRoot).find(Boolean)"


def panel_text(page):
    try:
        return page.evaluate(f"() => {{ const r = {_root(page)}; return r ? r.textContent : '' }}")
    except Exception:  # noqa: BLE001  (page navigating)
        return ""


def click_panel(page, label):
    page.evaluate(f"""l => {{ const r = {_root(page)};
        [...r.querySelectorAll('button')].find(b => b.textContent.trim().startsWith(l)).click(); }}""", label)


def test_person_marks_site_and_file_machine_checks_and_saves(site, tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    hs = [dict(ccn="451301", name="Reagan Memorial Hospital", address="1300 N Main Avenue", city="Big Lake",
               state="TX", zip="76932", website_now="gonzaleshealthcare.com", start_url=site + "/"),
          dict(ccn="999998", name="Reagan Memorial Hospital", address="1300 N Main Avenue", city="Big Lake",
               state="TX", zip="76932", website_now="", start_url=site + "/price")]
    out = tmp_path / "assisted.csv"
    a = ar.Assist(hs, "tester", out=out)
    a.lookup_timeout = 2
    # Each step: (what the person waits to see in the panel, what they do). One step per idle moment.
    steps = {
        "451301": [("This site is the hospital", lambda p: click_panel(p, "This site is the hospital's")),
                   ("cms-hpt.txt", lambda p: p.click("text=Price Transparency")),
                   ("This page is the price page", lambda p: click_panel(p, "This page is the price page")),
                   ("/price", lambda p: p.click("#dl")),     # normal click: download captured and stopped
                   ("756003050", lambda p: click_panel(p, "Check")),
                   ("Machine says", lambda p: click_panel(p, "Save & next"))],
        "999998": [("Pick the price-file link", lambda p: click_panel(p, "Pick the price-file link")),
                   ("Now click", lambda p: p.click("#pick")),
                   ("other_standardcharges", lambda p: click_panel(p, "Check")),
                   ("Machine says", lambda p: click_panel(p, "Not sure & next"))],
    }

    def person(page):
        todo = steps[a.h["ccn"]]
        if todo and todo[0][0] in panel_text(page):
            todo.pop(0)[1](page)

    ar.run(a, headless=True, profile=tmp_path / "profile", script=person, give_up_after=60)
    rows = {r["ccn"]: r for r in csv.DictReader(out.open())}
    r = rows["451301"]
    assert r["website"] == "127.0.0.1" and r["website_decision"] == "other"
    assert r["price_page"].endswith("/price")
    assert r["price_file"].endswith("756003050_reagan_standardcharges.csv")
    assert r["machine_said"].startswith("yes: CMS CSV template"), r
    assert r["file_check"] == "readable" and r["reviewer"] == "tester"
    r = rows["999998"]
    assert r["website_decision"] == "unsure" and r["price_file"].endswith("other_standardcharges.csv")


def test_hand_off_checks_downloaded_files_including_zips(tmp_path, monkeypatch):
    import zipfile
    monkeypatch.setattr(ar, "hospitals_to_review", lambda ccns, **k: [dict(
        ccn=ccns[0], name="Reagan Memorial Hospital", address="1300 N Main Avenue", city="Big Lake",
        state="TX", zip="76932", website_now="gonzaleshealthcare.com")])
    monkeypatch.setattr(ar.rh, "load_eins", lambda: {})
    d = tmp_path / "downloads"
    (d / "451301").mkdir(parents=True)
    (d / "451301" / "756003050_reagan-hospital-district_standardcharges.csv.csv").write_text(CSV)
    with zipfile.ZipFile(d / "250042_nwmrmc.zip", "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("646001574_NORTHWEST_standardcharges.csv", CSV.replace("Reagan Hospital District", "Other Hospital")
                   .replace("1300 N Main, Big Lake, TX 76932", "1 Elm St, Nowhere, MS 38000"))
    (d / "notes.txt").write_text("ignored: no CCN in the name")
    pairs = ar.files_to_hand_off(d)
    assert sorted(c for c, _ in pairs) == ["250042", "451301"]
    rows = {r["ccn"]: r for r in ar.hand_off(pairs, "tester", out=tmp_path / "out.csv")}
    assert rows["451301"]["machine_said"].startswith("yes: CMS CSV template")
    assert rows["451301"]["file_check"] == "readable" and rows["451301"]["how_checked"] == "file you provided"
    assert rows["250042"]["machine_said"].startswith("readable, but names another hospital: Other Hospital")
    assert rows["250042"]["file_check"] == "other_hospital"


def test_flags_price_files_the_browser_loads_but_not_site_assets():
    assert ar.looks_like_price_file("https://x.org/f.aspx?id=3", {"content-disposition": "attachment; filename=a_standardcharges.csv"})
    assert ar.looks_like_price_file("https://s3.amazonaws.com/b/123_X_standardcharges.zip", {"content-type": "application/zip"})
    assert ar.looks_like_price_file("https://x.org/123_hosp_standardcharges.json", {"content-type": "application/json"})
    assert not ar.looks_like_price_file("https://x.org/api/menu.json", {"content-type": "application/json"})
    assert not ar.looks_like_price_file("https://x.org/app.js", {"content-type": "application/javascript"})


def test_watch_window_runs_the_crawler_and_treats_bot_checks_as_refusals(site, tmp_path, monkeypatch):
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    from scripts import watch_browser as wb
    PAGES["/challenge"] = "<html><body>Please verify you are human</body></html>"
    with wb.WatchPolite(delay=0, headless=True, pause=0) as pol:
        pol.hospital(dict(name="Reagan Memorial Hospital", ccn="451301", city="Big Lake", state="TX"), 1, 1)
        f = pol.page(site + "/", robots=False)
        assert f.status == 200 and b"Price Transparency" in f.body
        links, _ = ar.rh.parse_page(f.body, f.final_url)
        assert any("Price Transparency" in t for _, t in links)
        assert pol.page(site + "/challenge", robots=False).status == 403
        assert "refused the crawler" in pol.state["step"]
        assert pol.win.evaluate("() => [...document.querySelectorAll('div')].some(d => d.shadowRoot)")


MENU_PAGE = """<html><body><header><button class="hamburger" aria-label="Open menu">☰</button></header>
<nav id="m" hidden><ul><li><a href="/">Home</a></li>
<li class="has-sub"><a href="/contact">Contact</a><button class="chevron" aria-expanded="false"></button><ul id="sub"></ul></li></ul></nav>
<p>1300 North Main Big Lake, TX 76932</p>
<script>
document.querySelector('.hamburger').onclick = () => document.getElementById('m').hidden = false;
document.querySelector('.chevron').onclick = () => document.getElementById('sub').innerHTML =
  '<li><a href="/contact-info">Contact Information</a></li><li><a href="/price">Price Transparency</a></li>';
</script></body></html>"""


def test_watch_window_opens_the_menu_then_contact_to_find_the_price_link(site, tmp_path, monkeypatch):
    # The price link exists only after opening the ☰ menu and then Contact, as on nwmrmc.org.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    from scripts import watch_browser as wb
    monkeypatch.setitem(PAGES, "/menu", MENU_PAGE)
    with wb.WatchPolite(delay=0, headless=True, pause=0) as pol:
        pol.hospital(dict(name="Reagan Memorial Hospital", ccn="451301", city="Big Lake", state="TX"), 1, 1)
        f = pol.page(site + "/menu", robots=False)
        links, _ = ar.rh.parse_page(f.body, f.final_url)
        assert ar.rh.price_links(links, "127.0.0.1") == [site + "/price"]
        log = " | ".join(pol.state["log"])
        assert "opening the ☰ menu" in log and "Opening Contact in the menu" in log and "Price link found under Contact" in log
        assert pol.win.url.endswith("/menu")     # expanded in place, did not leave the page


def test_search_keeps_the_hospitals_own_site_and_skips_directories():
    class R:
        status_code = 200

        def json(self):
            return {"web": {"results": [
                {"url": "https://www.healthgrades.com/hospital/nwmrmc", "title": "Northwest Mississippi Regional Medical Center - Healthgrades"},
                {"url": "https://nwmrmc.org/", "title": "Northwest Mississippi Regional Medical Center: Hospital Near ..."},
                {"url": "https://en.wikipedia.org/wiki/X", "title": "Northwest Mississippi Regional Medical Center - Wikipedia"},
                {"url": "https://www.deltahealthsystem.org/", "title": "Delta Health System | Greenville, MS"},
                {"url": "https://nwmrmc.org/price.html", "title": "Price Transparency | Northwest Mississippi Regional Medical Center"},
            ]}}

    class S:
        def get(self, url, **k):
            assert k["headers"]["X-Subscription-Token"] == "KEY"
            assert "Clarksdale" in k["params"]["q"]
            return R()

    hits = ar.rh.search_hits(dict(name="Northwest Mississippi Regional Medical Center", city="Clarksdale", state="MS"), "KEY", S())
    assert [h["domain"] for h in hits] == ["nwmrmc.org"]
    assert hits[0]["rank"] == 2


def test_assisted_mode_starts_with_a_search_like_a_person():
    a = ar.Assist([dict(ccn="250042", name="Northwest Mississippi Regional Medical Center", city="Clarksdale", state="MS",
                        best_website="nwmrmc.org")], out=None)
    assert a.start_url().startswith("https://www.google.com/search?q=Northwest+Mississippi+Regional+Medical+Center+Clarksdale+MS")
    a.start = "site"
    assert a.start_url() == "https://www.nwmrmc.org/"


def test_take_over_from_here_finds_the_menu_link_and_file_in_the_persons_window(site, tmp_path, monkeypatch):
    # The person searched and clicked through to the hospital's site; the machine does the rest:
    # opens the menu and Contact (as on nwmrmc.org), follows Price Transparency, finds and checks the file.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setitem(PAGES, "/menu", MENU_PAGE)
    hs = [dict(ccn="451301", name="Reagan Memorial Hospital", address="1300 N Main Avenue", city="Big Lake",
               state="TX", zip="76932", website_now="gonzaleshealthcare.com", start_url=site + "/menu")]
    a = ar.Assist(hs, "tester", out=tmp_path / "o.csv")
    steps = [("Take over from here", lambda p: click_panel(p, "Take over from here")),
             ("Machine says", lambda p: click_panel(p, "Save & next"))]

    def person(page):
        if steps and steps[0][0] in panel_text(page):
            steps.pop(0)[1](page)

    ar.run(a, headless=True, profile=tmp_path / "p", script=person, give_up_after=60, step_delay=0)
    r = next(csv.DictReader((tmp_path / "o.csv").open()))
    assert r["price_page"].endswith("/price"), r
    assert r["price_file"].endswith("756003050_reagan_standardcharges.csv")
    assert r["machine_said"].startswith("yes: CMS CSV template")
    assert r["website"] == "127.0.0.1"


def test_stop_hands_control_back(site, tmp_path, monkeypatch):
    # Pressing Stop sets a flag the machine checks before every step; the next step hands back.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setitem(PAGES, "/menu", MENU_PAGE)
    from scripts import watch_browser as wb
    h = dict(ccn="451301", name="Reagan Memorial Hospital", address="1300 N Main Avenue", city="Big Lake",
             state="TX", zip="76932")
    said = []
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        ctx = b.new_context()
        page = ctx.new_page()
        page.goto(site + "/menu")
        pol = wb.WatchPolite.attach(ctx, page, said.append, lambda: len(said) >= 2, delay=0)
        with pytest.raises(wb.WatchPolite.Closed):
            ar.rh.read_site(pol, h, "127.0.0.1", home_url=site + "/menu")
        b.close()
    assert len(said) == 2      # stopped right after the second step


def test_never_opens_the_doubted_website_even_in_site_mode():
    # Live: Northwest Mississippi's window opened deltahealthsystem.org, the very site in doubt.
    h = dict(ccn="250042", name="Northwest Mississippi Regional Medical Center", city="Clarksdale", state="MS",
             website_now="deltahealthsystem.org", best_website="", auto_verdict="blocked: check in a browser")
    a = ar.Assist([h], out=None, start="site")
    assert a.start_url().startswith("https://www.google.com/search?q=Northwest+Mississippi")
    a.hs[0].update(best_website="nwmrmc.org", auto_verdict="needs a person")
    assert "google.com" in a.start_url()      # a guess, not a confirmed site: search instead
    a.hs[0].update(auto_verdict="better website found")
    assert a.start_url() == "https://www.nwmrmc.org/"


SCRIPT_BUTTON_PAGE = """<html><body><h1>Price Transparency</h1>
<a href="#" id="btn">VIEW STANDARD CHARGE FILE</a>
<script>document.getElementById('btn').onclick = e => { e.preventDefault();
  const a = document.createElement('a'); a.href = '/files/731357965_Muscogee-Creek-Nation_standardcharges.csv';
  a.download = ''; document.body.appendChild(a); a.click(); };</script></body></html>"""


def test_a_script_run_download_button_is_saved_with_its_real_name_and_checked(site, tmp_path, monkeypatch):
    # Live: creekhealth.org's "View Standard Charge File" is an href="#" button; its script starts the
    # download. Pick mode must let it run; the download is saved as <CCN>_<file name> and checked.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setitem(PAGES, "/pt", SCRIPT_BUTTON_PAGE)
    monkeypatch.setattr(ar, "DOWNLOADS", tmp_path / "downloads")
    hs = [dict(ccn="370244", name="Reagan Memorial Hospital", address="1300 N Main Avenue", city="Big Lake",
               state="TX", zip="76932", start_url=site + "/pt")]
    a = ar.Assist(hs, "tester", out=tmp_path / "o.csv")
    steps = [("Pick the price-file link", lambda p: click_panel(p, "Pick the price-file link")),
             ("Now click", lambda p: p.click("#btn")),
             ("Saved:", lambda p: click_panel(p, "Check")),
             ("Machine says", lambda p: click_panel(p, "Save & next"))]

    def person(page):
        if steps and steps[0][0] in panel_text(page):
            steps.pop(0)[1](page)

    ar.run(a, headless=True, profile=tmp_path / "p", script=person, give_up_after=60)
    saved = tmp_path / "downloads" / "370244_731357965_Muscogee-Creek-Nation_standardcharges.csv"
    assert saved.exists()
    r = next(csv.DictReader((tmp_path / "o.csv").open()))
    assert r["price_file"].endswith("/files/731357965_Muscogee-Creek-Nation_standardcharges.csv")
    assert r["how_checked"].startswith("read from your download")
    assert r["machine_said"].startswith("yes: CMS CSV template")
    assert "#" not in r["price_file"]


def test_script_buttons_are_not_taken_for_file_links():
    links, _ = ar.rh.parse_page(b"<a href='#'>VIEW STANDARD CHARGE FILE</a><a href='javascript:void(0)'>Download</a>"
                                b"<a href='/f.csv'>Standard charges</a>", "https://www.creekhealth.org/price-transparency/")
    assert [u for u, _ in ar.rh.file_links(links)] == ["https://www.creekhealth.org/f.csv"]


def test_the_path_is_recorded_as_a_straight_line_and_patterns_are_read_from_it(site, tmp_path, monkeypatch):
    # The person opens Patients (a wrong turn), goes back, then Billing (footer) > Price Transparency
    # > downloads the file. The saved path has no detour, and the pattern report reads it.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setattr(ar, "DOWNLOADS", tmp_path / "downloads")
    for k, v in {
        "/h": "<html><body><nav><a id='pat' href='/patients'>Patients</a></nav><p>1300 North Main Big Lake, TX 76932</p>"
              "<footer><a id='bill' href='/billing'>Billing</a></footer></body></html>",
        "/patients": "<html><body><a href='/visit'>Visiting hours</a></body></html>",
        "/billing": "<html><body><a id='pt' href='/price'>Price Transparency</a></body></html>",
    }.items():
        monkeypatch.setitem(PAGES, k, v)
    hs = [dict(ccn="451301", name="Reagan Memorial Hospital", address="1300 N Main Avenue", city="Big Lake",
               state="TX", zip="76932", start_url=site + "/h")]
    a = ar.Assist(hs, "tester", out=tmp_path / "o.csv")
    steps = [("1. ", lambda p: p.click("#pat")),
             ("/patients", lambda p: p.go_back()),
             ("taken back", lambda p: p.click("#bill")),
             ("Billing (footer)", lambda p: p.click("text=Price Transparency")),
             ("Price Transparency (page)", lambda p: p.click("#dl")),
             ("Saved:", lambda p: click_panel(p, "Check")),
             ("Machine says", lambda p: click_panel(p, "Save & next"))]

    def person(page):
        if steps and steps[0][0] in panel_text(page):
            steps.pop(0)[1](page)

    ar.run(a, headless=True, profile=tmp_path / "p", script=person, give_up_after=60)
    rec = json.loads((tmp_path / "paths.jsonl").read_text().splitlines()[-1])
    kinds = [(x["kind"], x["via_text"], x["via_where"]) for x in rec["steps"]]
    assert [k[1] for k in kinds] == ["", "Billing", "Price Transparency", "Hospital Charges Listing (machine readable format)"], kinds
    assert kinds[1][2] == "footer" and kinds[-1][0] == "file"
    assert rec["backtracks"] == 1 and not any("/patients" in x["url"] for x in rec["steps"])
    from scripts import path_patterns as pp
    an = pp.analyse(pp.load(tmp_path / "paths.jsonl"))
    assert an["clicks to file"][3] == 1
    assert an["first link sat in"]["footer"] == 1
    assert an["whole trails"]["billing > price transparency > FILE"] == 1
    assert an["file hosted on"]["the hospital's own site"] == 1


def test_a_link_opening_a_new_tab_is_on_the_path_and_closing_it_goes_back(site, tmp_path, monkeypatch):
    # Live (2026-12-08): cardiovascular.pr.gov's footer 'Price Transparency' opens the vendor's page
    # (hpt.inmediata.com) in a new tab; that step was missing from the path.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    for k, v in {
        "/pr": "<html><body><p>Ave. Americo Miranda</p><footer><a id='pt' target='_blank' href='/vendor'>Price Transparency</a>"
               "<a id='aviso' target='_blank' href='/aviso'>Aviso</a></footer></body></html>",
        "/vendor": "<html><body><h1>Hospital Price Transparency</h1></body></html>",
        "/aviso": "<html><body>Aviso sobre practicas</body></html>",
    }.items():
        monkeypatch.setitem(PAGES, k, v)
    hs = [dict(ccn="400124", name="Centro Cardiovascular De Puerto Rico Y El Caribe", city="San Juan", state="PR",
               zip="00936", start_url=site + "/pr")]
    a = ar.Assist(hs, "tester", out=tmp_path / "o.csv")
    tabs = {}

    def person(page):
        ctx = page.context
        n = len(a.path)
        if n == 1 and "aviso" not in tabs:            # a wrong turn in a new tab, then close it
            with ctx.expect_page() as p:
                page.click("#aviso")
            tabs["aviso"] = p.value
        elif "aviso" in tabs and not tabs["aviso"].is_closed() and n == 2:
            tabs["aviso"].close()
        elif "aviso" in tabs and tabs["aviso"].is_closed() and n == 1 and "vendor" not in tabs:
            with ctx.expect_page() as p:
                page.click("#pt")
            tabs["vendor"] = p.value
        elif "vendor" in tabs and n == 2:
            tabs["done"] = [(x["url"].rsplit("/", 1)[-1], x["via_text"], x["via_where"]) for x in a.path]
            click_panel(page, "Skip")

    ar.run(a, headless=True, profile=tmp_path / "p", script=person, give_up_after=60)
    assert tabs["done"] == [("pr", "", ""), ("vendor", "Price Transparency", "footer")], tabs.get("done")


def test_a_file_confirmed_without_clicking_still_ends_the_path(site, tmp_path, monkeypatch):
    # Live (2026-12-08): the file was already known from cms-hpt.txt; the reviewer checked it by
    # hovering over the link and saved, so the path had no file step.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    hs = [dict(ccn="451301", name="Reagan Memorial Hospital", address="1300 N Main Avenue", city="Big Lake",
               state="TX", zip="76932", start_url=site + "/price")]
    a = ar.Assist(hs, "tester", out=tmp_path / "o.csv")
    steps = [("Pick the price-file link", lambda p: setattr(a, "file", site + "/files/756003050_reagan_standardcharges.csv")
              or click_panel(p, "Check")),
             ("Machine says", lambda p: click_panel(p, "Save & next"))]

    def person(page):
        if steps and steps[0][0] in panel_text(page):
            steps.pop(0)[1](page)

    ar.run(a, headless=True, profile=tmp_path / "p", script=person, give_up_after=60)
    rec = json.loads((tmp_path / "paths.jsonl").read_text().splitlines()[-1])
    last = rec["steps"][-1]
    assert last["kind"] == "file" and last["by"] == "you (confirmed, not clicked)"
    assert last["via_text"] == "Hospital Charges Listing (machine readable format)"


def test_old_paths_without_a_file_step_still_count_their_file(tmp_path):
    from scripts import path_patterns as pp
    rec = {"ccn": "1", "name": "X", "website": "x.org", "file": "https://vendor.example/f.csv", "steps": [
        {"url": "https://x.org/", "host": "x.org", "kind": "page", "via_text": "", "via_where": ""},
        {"url": "https://x.org/pt", "host": "x.org", "kind": "page", "via_text": "Price Transparency", "via_where": "footer"}]}
    (tmp_path / "p.jsonl").write_text(json.dumps(rec) + "\n")
    an = pp.analyse(pp.load(tmp_path / "p.jsonl"))
    assert an["outcome"]["file reached"] == 1 and an["clicks to file"][2] == 1
    assert an["file hosted on"]["vendor.example"] == 1
    assert an["whole trails"]["price transparency > FILE"] == 1



def test_report_says_whether_the_machine_reached_the_file_after_take_over(tmp_path):
    from scripts import path_patterns as pp
    base = [{"url": "https://x.org/", "host": "x.org", "kind": "page", "via_text": "", "via_where": "", "by": "you"},
            {"url": "https://x.org/pt", "host": "x.org", "kind": "page", "via_text": "Price Transparency", "via_where": "footer", "by": "machine"}]
    recs = [{"ccn": "1", "file": "f", "steps": base + [{"url": "https://x.org/f.csv", "host": "x.org", "kind": "file",
                                                        "via_text": "found by the machine", "via_where": "", "by": "machine"}]},
            {"ccn": "2", "file": "f", "steps": base + [{"url": "https://x.org/f.csv", "host": "x.org", "kind": "file",
                                                        "via_text": "Download", "via_where": "page", "by": "you"}]}]
    (tmp_path / "p.jsonl").write_text("\n".join(json.dumps(r) for r in recs) + "\n")
    an = pp.analyse(pp.load(tmp_path / "p.jsonl"))
    assert an["after Take over"] == {"machine reached the file itself": 1, "you finished it": 1}


HPT = ("location-name: IU Health Arnett Hospital\nsource-page-url: https://iuhealth.org/x\n"
       "mrf-url: https://cdn.iuhealth.org/resources/263162145_arnett_standardcharges.zip\ncontact-name: T\ncontact-email: t@iuhealth.org\n\n"
       "location-name: IU Health White Memorial Hospital\nsource-page-url: https://iuhealth.org/x\n"
       "mrf-url: https://cdn.iuhealth.org/resources/351234567_white-memorial_standardcharges.zip\ncontact-name: T\ncontact-email: t@iuhealth.org\n")


def test_take_over_reads_cms_hpt_txt_from_the_window(site, tmp_path, monkeypatch):
    # Live (2026-12-08): iuhealth.org/cms-hpt.txt showed in the window (via cdn.iuhealth.org), but the
    # machine's own background fetch of it hung for minutes.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setitem(PAGES, "/cms-hpt.txt", HPT)
    from scripts import watch_browser as wb
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_context().new_page()
        page.goto(site + "/h" if "/h" in PAGES else site + "/")
        pol = wb.WatchPolite.attach(page.context, page, lambda m: None, lambda: False, delay=0)
        monkeypatch.setattr(pol, "_hpt_urls", lambda d: [("127.0.0.1", site + "/cms-hpt.txt")])
        monkeypatch.setattr(ar.rh.discover, "fetch_domain", lambda *a: (_ for _ in ()).throw(AssertionError("fetched twice")))
        got = pol.fetch_hpt("iuhealth.org")
        b.close()
    names = [e["location_name"] for e in got["entries"]]
    assert names == ["IU Health Arnett Hospital", "IU Health White Memorial Hospital"]
    best = max(got["entries"], key=lambda e: ar.rh.entry_score(
        dict(name="Indiana University Health White Memorial Hospital", city="Monticello"), e["location_name"]))
    assert "white-memorial" in best["mrf_url"]


def test_stop_interrupts_a_request_that_never_answers(site, tmp_path):
    import time
    from scripts import watch_browser as wb
    stop_at = time.monotonic() + 0.6
    with pw.sync_playwright() as p:
        b = p.chromium.launch()
        page = b.new_context().new_page()
        pol = wb.WatchPolite.attach(page.context, page, lambda m: None, lambda: time.monotonic() > stop_at, delay=0)
        t0 = time.monotonic()
        with pytest.raises(wb.WatchPolite.Closed):
            pol._bg(time.sleep, 20)
        b.close()
    assert time.monotonic() - t0 < 3


def test_website_button_reads_cms_hpt_txt_through_the_browser_and_take_over_still_works(site, tmp_path, monkeypatch):
    # Live (2026-12-08): pressing 'Shared system site' on iuhealth.org froze the panel ('Reading
    # cms-hpt.txt...') and Take over stopped answering: the script's fetch of cms-hpt.txt never returned.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setitem(PAGES, "/cms-hpt.txt", HPT)
    import watch_browser as wb      # the module as the scripts load it
    real = wb.read_hpt_in
    monkeypatch.setattr(wb, "read_hpt_in", lambda page, d, urls=None, **k: real(page, d, [("127.0.0.1", site + "/cms-hpt.txt")], **k))
    monkeypatch.setattr(ar.rh.discover, "fetch_domain", lambda *a, **k: (_ for _ in ()).throw(AssertionError("script fetch")))
    hs = [dict(ccn="151312", name="Indiana University Health White Memorial Hospital", address="720 South Sixth St",
               city="Monticello", state="IN", zip="47960", start_url=site + "/price")]
    a = ar.Assist(hs, "tester", out=tmp_path / "o.csv")
    seen = {}
    steps = [("This site is the hospital", lambda p: click_panel(p, "Shared system site")),
             ("cms-hpt.txt: lists", lambda p: seen.update(panel=panel_text(p)) or click_panel(p, "Take over from here")),
             ("What the machine did", lambda p: seen.update(path=[x["url"] for x in a.path]) or click_panel(p, "Skip"))]

    def person(page):
        if steps and steps[0][0] in panel_text(page):
            steps.pop(0)[1](page)

    ar.run(a, headless=True, profile=tmp_path / "p", script=person, give_up_after=60, step_delay=0)
    assert "lists IU Health White Memorial Hospital" in seen["panel"]
    assert "(shared health-system site)" in seen["panel"]
    assert not any("cms-hpt.txt" in u for u in seen["path"][:1])     # the helper tab is not a step


def test_a_path_typed_for_a_site_that_blocks_the_review_window(tmp_path, monkeypatch):
    # Live (2026-12-08): adventhealth.com answers 'Access Denied' to the review window but opens in the
    # reviewer's own Chrome. The reviewer hands over the file and types the path; it joins the patterns.
    monkeypatch.setattr(ar, "hospitals_to_review", lambda ccns, **k: [dict(
        ccn=ccns[0], name="Adventhealthmanchester", address="210 Marie Langdon Drive", city="Manchester",
        state="KY", zip="40962", website_now="adventhealth.com")])
    monkeypatch.setattr(ar.rh, "load_eins", lambda: {})
    f = tmp_path / "610461741_adventhealth-manchester_standardcharges.csv"
    f.write_text(CSV.replace("Reagan Hospital District", "AdventHealth Manchester")
                 .replace("1300 N Main, Big Lake, TX 76932", "210 Marie Langdon Drive, Manchester, KY 40962"))
    rows = ar.hand_off([("180043", f)], "tester", website="adventhealth.com",
                       url="https://www.adventhealth.com/files/610461741_adventhealth-manchester_standardcharges.csv",
                       out=tmp_path / "o.csv", path_text="Billing (menu) > Price Transparency (page) > Standard Charges File",
                       note="review window blocked (Akamai Access Denied); done in my own Chrome")
    assert rows[0]["website_decision"] == "current" and rows[0]["file_check"] == "readable"
    assert rows[0]["notes"].startswith("review window blocked")
    from scripts import path_patterns as pp
    an = pp.analyse(pp.load(tmp_path / "paths.jsonl"))
    assert an["first link sat in"]["menu"] == 1
    assert an["whole trails"]["billing > price transparency > FILE"] == 1
    assert an["clicks to file"][3] == 1 and an["file hosted on"]["the hospital's own site"] == 1


def test_manual_sheet_round_trip(tmp_path, monkeypatch):
    # The fully manual stage: one sheet to fill in as you go, read back in one command,
    # instead of one --file command per hospital.
    monkeypatch.setattr(ar, "hospitals_to_review", lambda ccns, **k: [dict(
        ccn=ccns[0], name="Reagan Memorial Hospital", address="1300 N Main Avenue", city="Big Lake",
        state="TX", zip="76932", website_now="reaganhospital.org")])
    monkeypatch.setattr(ar.rh, "load_eins", lambda: {})
    manual = tmp_path / "next-manual.csv"
    manual.write_text("ccn,name,state,audit,why,hub_website,see_on_site\n"
                      "451301,Reagan Memorial Hospital,TX,couldn't check,blocked,reaganhospital.org,x\n"
                      "033049,Banner Rehab,AZ,couldn't check,blocked,,x\n"
                      "010001,Third,AL,no file,,,x\n", encoding="utf-8-sig")
    sheet = tmp_path / "manual-sheet.csv"
    assert ar.write_sheet(manual, sheet) == (3, 3)
    rows = ar.read_sheet_rows(sheet)
    assert [r["ccn"] for r in rows] == ["451301", "033049", "010001"]
    # Filled in and saved by Excel: Windows encoding, leading zero lost
    text = sheet.read_text(encoding="utf-8-sig").splitlines()
    text[1] = ("451301,Reagan Memorial Hospital,TX,reaganhospital.org,blocked,x,reaganhospital.org,"
               "https://reaganhospital.org/files/756003050_reagan_standardcharges.csv,,"
               "Patients (menu) > Price Transparency (page) > Standard Charges,name_changed,Reagan Memorial,"
               "https://example.org/news,café menu")
    text[2] = "33049,Banner Rehab,AZ,,blocked,x,banner-rehabhospitals.com,,,,No price,,,no file on the site"
    sheet.write_bytes(("\r\n".join(text) + "\r\n").encode("cp1252"))
    dl = tmp_path / "Downloads"
    dl.mkdir()
    (dl / "756003050_reagan_standardcharges (1).csv").write_text(CSV)
    out = tmp_path / "decisions.csv"
    got = ar.from_sheet(sheet, dl, "tester", out=out)
    by = {r["ccn"]: r for r in got["saved"]}
    assert set(by) == {"451301", "033049"} and got["empty"] == 1 and not got["missing"]
    assert by["451301"]["file_check"] == "readable" and by["451301"]["website_decision"] == "current"
    assert "café menu" in by["451301"]["notes"] and ar.SHEET_TAG in by["451301"]["notes"]
    assert by["451301"]["findings"] == "Hospital's name changed" and by["451301"]["new_name"] == "Reagan Memorial"
    assert by["451301"]["source"] == "https://example.org/news" and by["451301"]["method"] == ar.HAND
    assert by["033049"]["findings"] == "No price page or file on the website"
    assert by["033049"]["file_check"] == "none" and by["033049"]["website"] == "banner-rehabhospitals.com"
    # Running it again skips what is saved; topping up the sheet keeps what was filled in
    assert ar.from_sheet(sheet, dl, "tester", out=out)["already"] == ["451301", "033049"]
    assert ar.write_sheet(manual, sheet) == (3, 0)
    assert ar.read_sheet_rows(sheet)[1]["note"] == "no file on the site"


def test_manual_sheet_reports_a_file_it_cannot_find(tmp_path, monkeypatch):
    monkeypatch.setattr(ar, "hospitals_to_review", lambda ccns, **k: [dict(ccn=ccns[0], name="X", state="TX")])
    sheet = tmp_path / "s.csv"
    sheet.write_text("ccn,name,state,hub_website,why,see_on_site,website,file_url,downloaded_file,links_clicked,note\n"
                     "451301,X,TX,,,,x.org,https://x.org/a%20b_standardcharges.json,,,\n")
    got = ar.from_sheet(sheet, tmp_path, "t", out=tmp_path / "o.csv")
    assert got["missing"] == [("451301", "a b_standardcharges.json")] and not got["saved"]


def test_a_vendor_the_crawler_cant_read_goes_on_the_sheet_with_its_links(tmp_path, monkeypatch):
    # Live (2026-12-11): apps.para-hcfs.com's certificate stops the crawler, but the reviewer's
    # browser downloads each file from its link. The sheet arrives with the links filled in; the
    # files save under names the link doesn't give, so they are matched by the name inside them.
    monkeypatch.setattr(ar, "hospitals_to_review", lambda ccns, **k: [dict(
        ccn=ccns[0], name={"020024": "Central Peninsula General Hospital"}.get(ccns[0], "Reagan Memorial Hospital"),
        address="1300 N Main Avenue", city="Big Lake", state="TX", zip="76932", website_now="cpgh.org")])
    monkeypatch.setattr(ar.rh, "load_eins", lambda: {})
    link = "https://apps.para-hcfs.com/PTT/FinalLinks/Reports.aspx?dbName=dbCPGHSOLDOTNAAK&type=CDMWithoutLabel"
    audit = tmp_path / "audit.csv"
    audit.write_text("ccn,name,state,audit,detail,hub_website,file_checked,website_found\n"
                     f"020024,Central Peninsula General Hospital,AK,couldn't check,TLS,cpgh.org,{link},\n"
                     f"020025,Other,AK,couldn't check,TLS,o.org,{link.replace('CPGH', 'X')},\n"
                     "010001,Fine,AL,confirmed,,f.org,https://apps.para-hcfs.com/x,\n"
                     "010002,Elsewhere,AL,couldn't check,,e.org,https://e.org/f.csv,\n")
    extra = ar.rows_on_host(audit, "apps.para-hcfs.com")
    assert [r["ccn"] for r in extra] == ["020024", "020025"] and extra[0]["file_url"] == link
    sheet = tmp_path / "manual-sheet.csv"
    assert ar.write_sheet(None, sheet, extra) == (2, 2)
    dl = tmp_path / "Downloads"
    dl.mkdir()
    (dl / "920077523_Central Peninsula General Hospital,Inc_standardcharges.csv").write_text(
        CSV.replace("Reagan Hospital District", "Central Peninsula General Hospital"))
    (dl / "unrelated.csv").write_text("a,b\n1,2\n")
    got = ar.from_sheet(sheet, dl, "tester", out=tmp_path / "d.csv")
    assert [r["ccn"] for r in got["saved"]] == ["020024"]
    assert got["saved"][0]["price_file"] == link and got["saved"][0]["website_decision"] == "current"
    assert got["waiting"] == 1 and not got["missing"]          # 020025 not downloaded yet: no fuss


def test_each_decision_says_how_it_was_made(tmp_path):
    # Semi-automatic (the review window), by hand (the manual sheet, a handed-over file), or both.
    out = tmp_path / "assisted-decisions.csv"
    h = [dict(ccn="020008", name="Bartlett Regional Hospital", state="AK", website_now="bartletthospital.org")]
    win = ar.Assist(h, "r", out=out)
    win.website = "bartletthospital.org"
    win.save(win.decision("readable"))
    rows = list(csv.DictReader(out.open(encoding="utf-8")))
    assert rows[0]["method"] == ar.SEMI
    semi = tmp_path / "semi-auto" / "results.csv"
    assert [r["ccn"] for r in csv.DictReader(semi.open(encoding="utf-8-sig"))] == ["020008"]
    hand = ar.Assist(h, "r", out=out, method=ar.HAND)
    hand.website = "bartletthospital.org"
    hand.save(hand.decision("readable"))
    assert list(csv.DictReader(out.open(encoding="utf-8")))[0]["method"] == ar.BOTH
    assert ar.method_of({"notes": "x; from the manual sheet"}) == ar.HAND
    assert ar.method_of({"how_checked": "read from your download (a.csv)", "path": "[]"}) == ar.SEMI


def test_priority_queue_puts_unsettled_hospitals_first_then_a_sample_of_the_rest():
    rows = [dict(ccn=f"{i:06d}", name=f"H{i}", state="AK" if i % 2 else "AL",
                 audit=["couldn't check", "confirmed", "no file found", "out of date"][i % 4]) for i in range(40)]
    q = ar.priority_queue(rows, 3)
    unsettled = [r for r in rows if r["audit"] in ar.UNSETTLED]
    assert [r["ccn"] for r in q[:len(unsettled)]] == [r["ccn"] for r in sorted(unsettled, key=lambda r: (r["state"], r["name"]))]
    rest = q[len(unsettled):]
    assert len(rest) == 6 and {r["audit"] for r in rest} == {"confirmed", "out of date"}
    assert ar.priority_queue(rows, 3) == q                      # the same sample every time


def test_batches_are_numbered_once_and_kept(tmp_path):
    rows = [dict(ccn=f"{i:06d}", name=f"H{i}", state="AK" if i % 2 else "AL",
                 audit=["couldn't check", "confirmed"][i % 2]) for i in range(30)]
    q = ar.priority_queue(rows, 4)
    b = ar.load_batches(tmp_path, q, 5, "r", 4)
    assert b["batch_count"] == 4 and b["batches"]["1"] == [r["ccn"] for r in q[:5]]
    assert b["hospitals"][q[0]["ccn"]] == {"batch": 1, "name": q[0]["name"], "state": q[0]["state"],
                                           "audit": "couldn't check", "part": "couldn't be settled automatically"}
    assert b["hospitals"][q[-1]["ccn"]]["part"] == "sample of settled results"
    again = ar.load_batches(tmp_path, list(reversed(q)), 5, "r", 4)      # kept: numbers don't move
    assert again["batches"] == b["batches"]
    prog = ar.batch_progress(b, set(b["batches"]["2"][:3]))
    assert prog[1][:3] == (2, 3, 5)


def test_back_brings_a_saved_hospital_back_filled_in(tmp_path):
    out = tmp_path / "d.csv"
    hs = [dict(ccn="010164", name="Coosa Valley Medical Center", state="AL", website_now="cvhealth.net"),
          dict(ccn="010001", name="Other", state="AL")]
    a = ar.Assist(hs, "r", out=out)
    a.website, a.price_page, a.file = "cvhealth.net", "https://cvhealth.net/prices", "https://cvhealth.net/f.json"
    a.mark({"findings": ["name_changed"], "new_name": "CV Health", "source": "https://x", "by_hand": False})
    a.save(a.decision("readable", "quoted from the site"), explicit=True)
    a.next()
    assert a.state()["can_back"] and not a.saved
    a.back()
    st = a.state()
    assert st["ccn"] == "010164" and st["saved_fc"] == "readable" and a.file.endswith("f.json")
    assert st["prefill"] == {"f": ["name_changed"], "name": "CV Health", "src": "https://x",
                             "note": "quoted from the site", "hand": False}
    assert a.start_url() == "https://cvhealth.net/prices"
    a.mark(dict(st["prefill"], findings=st["prefill"]["f"], by_hand=True))     # forgot: checked by hand too
    a.save(a.decision("readable", st["prefill"]["note"]), explicit=True)
    row = list(csv.DictReader(out.open(encoding="utf-8")))[0]
    assert row["method"] == ar.BOTH and row["findings"] == "Hospital's name changed" and row["notes"] == "quoted from the site"
    a.mark({"by_hand": False})                                                    # and unticking takes it back
    a.save(a.decision("readable"), explicit=True)
    assert list(csv.DictReader(out.open(encoding="utf-8")))[0]["method"] == ar.SEMI


def test_the_next_hospital_starts_clean(site, tmp_path, monkeypatch):
    # Live (2026-12-15): after moving on, Take over sometimes showed the hospital before. Its tabs were
    # left open (Take over reads the newest tab) and its late events (a price-file response) filled in.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    hs = [dict(ccn="451301", name="Reagan Memorial Hospital", state="TX", start_url=site + "/tab"),
          dict(ccn="999998", name="Another Hospital", state="TX", start_url=site + "/")]
    a = ar.Assist(hs, "tester", out=tmp_path / "d.csv")
    seen_at_start = {}

    def opened(p):
        p.click("#nt")
        p.wait_for_timeout(500)
        tab = p.context.pages[-1]
        tab.wait_for_load_state()
        tab.click("#dl")                      # the old hospital's file, loading in its own tab
    steps = {
        "451301": [("Take over", opened), ("Take over", lambda p: click_panel(p, "Skip"))],
        "999998": [("Another Hospital", lambda p: seen_at_start.update(
                        tabs=len(p.context.pages), file=a.file, seen=list(a.seen), path=list(a.path))),
                   ("Another Hospital", lambda p: click_panel(p, "Skip"))],
    }

    def person(page):
        todo = steps[a.h["ccn"]]
        if todo and todo[0][0] in panel_text(page):
            todo.pop(0)[1](page)

    ar.run(a, headless=True, profile=tmp_path / "p", script=person, give_up_after=60)
    assert seen_at_start["tabs"] == 1, seen_at_start
    assert seen_at_start["file"] == "" and seen_at_start["seen"] == [], seen_at_start
    assert all("/price" not in s.get("url", "") for s in seen_at_start["path"]), seen_at_start


def test_a_skipped_hospital_keeps_its_notes_and_brings_them_back(tmp_path):
    out = tmp_path / "d.csv"
    hs = [dict(ccn="010164", name="Coosa Valley Medical Center", state="AL")]
    a = ar.Assist(hs, "r", out=out)
    a.website = "cvhealth.net"
    a.mark({"note": "price page says updated 2026-04", "findings": ["newer_file"], "by_hand": True})
    a.skipped()
    b = ar.Assist(hs, "r", out=out)                 # reopened later with --ccn 010164 --redo
    st = b.state()
    assert st["prefill"]["note"] == "price page says updated 2026-04" and st["prefill"]["f"] == ["newer_file"]
    assert st["saved"].endswith("skipped") and b.website == "cvhealth.net"


def test_each_visit_is_timed_breaks_left_out_and_revisits_add_up(tmp_path, monkeypatch):
    clock = [1000.0]
    monkeypatch.setattr(ar.time, "monotonic", lambda: clock[0])
    out = tmp_path / "d.csv"
    hs = [dict(ccn="010164", name="Coosa Valley Medical Center", state="AL"), dict(ccn="010001", name="X", state="AL")]
    a = ar.Assist(hs, "r", out=out)
    clock[0] += 60                             # a minute browsing
    a.take_break()                             # break on while Take over / Check runs
    clock[0] += 30
    a.file = "https://cvhealth.net/f.json"
    a.tick()                                   # the file is found while on the break
    clock[0] += 1200                           # 20 minutes away
    a.resume()                                 # starts typing a note
    clock[0] += 90                             # a minute and a half entering
    a.save(a.decision("readable"), explicit=True)
    row = list(csv.DictReader(out.open(encoding="utf-8")))[0]
    assert row["minutes"] == "23.0" and row["minutes_active"] == "2.5" and row["visits"] == "1"
    assert row["minutes_finding"] == "1.0" and row["minutes_entering"] == "1.5"
    a.next()
    a.back()                                   # back to fix it: one more minute
    clock[0] += 60
    a.save(a.decision("readable"), explicit=True)
    row = list(csv.DictReader(out.open(encoding="utf-8")))[0]
    assert row["visits"] == "2" and row["minutes"] == "24.0" and row["minutes_active"] == "3.5"
    log = list(csv.DictReader((tmp_path / "semi-auto" / "timings.csv").open(encoding="utf-8")))
    assert [r["visit"] for r in log] == ["1", "2"] and log[1]["minutes"] == "1.0"


def test_fields_edited_by_hand_are_kept_and_marked(tmp_path):
    a = ar.Assist([dict(ccn="010164", name="Coosa Valley Medical Center", state="AL")], "r", out=tmp_path / "d.csv")
    a.website, a.file, a.result = "wrong.org", "https://wrong.org/f.csv", {"verdict": "yes"}
    a.edit({"website": "https://www.cvhealth.net/about", "price_page": "https://cvhealth.net/prices",
            "file": "https://cvhealth.net/f.json"})
    assert a.website == "cvhealth.net" and a.file.endswith("f.json") and a.result == {}
    assert a.state()["edited"] == ["website", "price_page", "file"]
    a.save(a.decision("readable"), explicit=True)
    row = list(csv.DictReader((tmp_path / "d.csv").open(encoding="utf-8")))[0]
    assert row["edited_by_hand"] == "website; price_page; file" and row["website"] == "cvhealth.net"


def test_a_price_file_shown_as_text_is_not_drawn_in_the_tab(site, tmp_path, monkeypatch):
    # Live (2026-12-15): a CSV link the browser drew as text (hundreds of MB) froze the tab and the panel.
    # Now the tab shows a short note instead, the link becomes the price file, and Check reads its start.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setitem(PAGES, "/p2", "<html><body><a id='big' href='/inline/756003050_reagan_standardcharges.csv'>"
                                      "Standard charges</a></body></html>")
    hs = [dict(ccn="451301", name="Reagan Memorial Hospital", address="1300 N Main Avenue", city="Big Lake",
               state="TX", zip="76932", start_url=site + "/p2")]
    a = ar.Assist(hs, "tester", out=tmp_path / "o.csv")
    shown = {}
    steps = [("Take over", lambda p: p.click("#big")),
             ("inline/756003050", lambda p: shown.update(page=p.content())),
             ("inline/756003050", lambda p: click_panel(p, "Check")),
             ("Machine says", lambda p: click_panel(p, "Save & next"))]

    def person(page):
        if steps and steps[0][0] in panel_text(page):
            steps.pop(0)[1](page)

    ar.run(a, headless=True, profile=tmp_path / "p", script=person, give_up_after=60)
    assert "Price file found" in shown["page"] and "hospital_name" not in shown["page"]
    row = list(csv.DictReader((tmp_path / "o.csv").open(encoding="utf-8")))[0]
    assert row["price_file"].endswith("/inline/756003050_reagan_standardcharges.csv")
    assert row["machine_said"].startswith("yes")


def test_the_panel_waits_for_a_slow_page_to_finish_loading(site, monkeypatch):
    # Live (2026-12-15): ochonline.net took ~35 s to load, and the panel shown meanwhile didn't answer.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setitem(PAGES, "/slowpage", "<html><body><p>hospital</p><img src='/slow.png'></body></html>")
    from playwright.sync_api import sync_playwright
    a = ar.Assist([dict(ccn="041331", name="Ozarks Community Hospital", state="AR")], "t", out=None)
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page()
        pg.expose_binding("hptAct", lambda src, action, arg: a.state())
        pg.add_init_script(ar.PANEL_JS)
        pg.goto(site + "/slowpage", wait_until="domcontentloaded")
        pg.wait_for_timeout(1000)
        before = pg.evaluate("() => [...document.querySelectorAll('*')].some(e => e.shadowRoot)")
        pg.wait_for_load_state("load")
        pg.wait_for_timeout(500)
        after = pg.evaluate("() => [...document.querySelectorAll('*')].some(e => e.shadowRoot && e.shadowRoot.textContent.includes('Ozarks'))")
        b.close()
    assert not before and after


def test_the_panel_works_on_a_site_that_stops_clicks_and_typing(site, monkeypatch):
    # Live (2026-12-15): on ochonline.net the panel showed, but its buttons did nothing. A site script
    # that stops every click (and key, and input) at the window must not reach the panel's own events.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    monkeypatch.setitem(PAGES, "/hostile", "<html><body><p>hospital</p><script>"
                        "['click','input','change','keydown','mousedown','pointerdown'].forEach(t =>"
                        " window.addEventListener(t, e => { e.stopImmediatePropagation(); e.preventDefault(); }, true));"
                        "</script></body></html>")
    from playwright.sync_api import sync_playwright
    a = ar.Assist([dict(ccn="041331", name="Ozarks Community Hospital", state="AR")], "t", out=None)
    got = []

    def hpt(src, action, arg):
        got.append(action)
        if action == "break":
            a.take_break()
        return a.state()
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1000, "height": 1400})
        pg.expose_binding("hptAct", hpt)
        pg.add_init_script(ar.PANEL_JS)
        pg.goto(site + "/hostile")
        pg.wait_for_timeout(500)
        pg.locator("button[data-a=break]").click()          # a real mouse click, through the shadow root
        pg.wait_for_timeout(300)
        pg.locator("summary").click()
        pg.locator("#note").type("seen on the site")
        pg.locator("input[data-f=name_changed]").check()
        pg.wait_for_timeout(300)
        typed = pg.evaluate("() => [...document.querySelectorAll('*')].find(e => e.shadowRoot)"
                            ".shadowRoot.getElementById('note').value")
        b.close()
    assert "break" in got and "resume" in got and typed == "seen on the site"


def test_notes_typed_so_far_survive_moving_to_another_page(site, monkeypatch):
    # Asked 2026-12-15: comments typed while investigating were erased on moving to the next page.
    monkeypatch.setenv("NO_PROXY", "127.0.0.1,localhost")
    monkeypatch.setenv("no_proxy", "127.0.0.1,localhost")
    from playwright.sync_api import sync_playwright
    a = ar.Assist([dict(ccn="041331", name="Ozarks Community Hospital", state="AR")], "t", out=None)

    def hpt(src, action, arg):
        if action == "draft":
            a.set_draft(json.loads(arg))
        return a.state()
    with sync_playwright() as p:
        b = p.chromium.launch()
        pg = b.new_page(viewport={"width": 1000, "height": 1400})
        pg.expose_binding("hptAct", hpt)
        pg.add_init_script(ar.PANEL_JS)
        pg.goto(site + "/")
        pg.wait_for_timeout(400)
        pg.locator("summary").click()
        pg.locator("#note").type("press release says renamed in 2026")
        pg.locator("input[data-f=name_changed]").check()
        pg.locator("#nn").type("OCH Gravette")
        pg.goto(site + "/price")                         # straight away: the last keys still on their way
        pg.wait_for_timeout(500)
        note = pg.locator("#note").input_value()
        name = pg.locator("#nn").input_value()
        ticked = pg.locator("input[data-f=name_changed]").is_checked()
        b.close()
    assert note == "press release says renamed in 2026" and name == "OCH Gravette" and ticked


def test_starting_points_when_google_limits_searches():
    h = dict(ccn="041331", name="Ozarks Community Hospital Of Gravette", city="Gravette", state="AR",
             website_now="ochonline.com")
    a = ar.Assist([h], "t", out=None, start="hub")
    assert a.hub_url() == "https://www.ochonline.com/" and a.start_url() == "https://www.ochonline.com/"
    assert ar.Assist([dict(h, website_now="")], "t", out=None, start="hub").start_url().startswith("https://www.bing.com/search?q=Ozarks")
    assert ar.Assist([h], "t", out=None, start="bing").start_url().startswith("https://www.bing.com/")
    assert ar.Assist([h], "t", out=None).start_url().startswith("https://www.google.com/")
    assert a.state()["now"] == "ochonline.com"

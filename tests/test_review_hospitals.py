"""The review crawler against fake websites modeled on real cases found by hand (2026-12-06):

- Northwest Mississippi Regional Medical Center was matched to Delta Health System's cms-hpt.txt.
  Its own site, nwmrmc.org, links "Price Transparency" under Contact, and that page offers
  "Hospital Charges Listing (machine readable format)", a ZIP holding a CMS CSV.
- Reagan Memorial Hospital was matched to Gonzales Healthcare Systems. Its own site,
  reaganhealth.com, has a "Price Transparency" menu whose first item downloads
  756003050_reagan-hospital-district_standardcharges.csv.csv, and its cms-hpt.txt misspells
  "Distirct".
"""

import csv
import io
import re
import zipfile

import pytest

from scripts import apply_review
from scripts import review_hospitals as rh

CMS_CSV = (
    "hospital_name,last_updated_on,version,location_name,hospital_address,license_number|MS\n"
    "{name},{date},2.2.0,{name},\"{addr}\",123\n"
    "description,code|1,code|1|type,setting,standard_charge|gross,standard_charge|discounted_cash,"
    "payer_name,plan_name,standard_charge|negotiated_dollar\n"
    "Office visit,99213,CPT,outpatient,250,180,Aetna,PPO,200\n"
)


def zipped(name: str, text: str) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr(name, text * 50)
    return b.getvalue()


NWMRMC_ZIP = "https://s3.amazonaws.com/bucket/646001574_NORTHWEST-MISS-REGIONAL-MEDICAL-CENTER_standardcharges.zip"
REAGAN_CSV = "https://www.reaganhealth.com/docs/756003050_reagan-hospital-district_standardcharges.csv.csv"

SITES = {
    "https://www.deltahealthsystem.org/cms-hpt.txt": (200, "text/plain",
        "location-name: Delta Health System\nsource-page-url: https://www.deltahealthsystem.org/price\n"
        "mrf-url: https://www.deltahealthsystem.org/documents/640586958_Delta-Regional-Medical-Center_standardcharges.csv\n"
        "contact-name: A\ncontact-email: a@deltahealthsystem.org\n"),
    "https://www.deltahealthsystem.org/": (200, "text/html",
        "<html><body><h1>Delta Health System</h1><p>1400 E Union St, Greenville, MS 38703</p></body></html>"),
    "https://www.nwmrmc.org/cms-hpt.txt": (200, "text/plain",
        f"location-name: Northwest Mississippi Regional Medical Center\nsource-page-url: https://nwmrmc.org/price.html\n"
        f"mrf-url: {NWMRMC_ZIP}\ncontact-name: E\ncontact-email: e@nwmrmc.org\n"),
    "https://www.nwmrmc.org/": (200, "text/html",
        "<html><body><nav><a href='/'>Home</a><a href='/about'>About</a><a href='/jobs'>Job Listings</a>"
        "<div>Contact<a href='/contact'>Contact Information</a><a href='/records'>Medical Records Request</a>"
        "<a href='/billpay'>Bill Pay</a><a href='/price.html'>Price Transparency</a></div></nav>"
        "<p>Northwest Mississippi Regional Medical Center, 1970 Hospital Drive, Clarksdale, MS 38614</p></body></html>"),
    "https://www.nwmrmc.org/price.html": (200, "text/html",
        "<html><body><h2>Understanding Your Healthcare Costs</h2>"
        "<a href='https://estimator.example.com/nwmrmc'><h3>Pricing Estimator</h3>Estimate your out-of-pocket costs</a>"
        f"<a href='{NWMRMC_ZIP}'><h3>Hospital Charges Listing</h3>(machine readable format)</a></body></html>"),
    NWMRMC_ZIP: (200, "application/zip", zipped("646001574_NORTHWEST-MISS-REGIONAL-MEDICAL-CENTER_standardcharges.csv",
        CMS_CSV.format(name="Northwest Mississippi Regional Medical Center", date="2026-08-21",
                       addr="1970 Hospital Drive, Clarksdale, MS 38614")) ),
    "https://www.gonzaleshealthcare.com/cms-hpt.txt": (200, "text/plain",
        "location-name: Gonzales Healthcare Systems\nsource-page-url: https://www.gonzaleshealthcare.com/p\n"
        "mrf-url: https://hospitalpricetransparencyfiles.com/g/741625013_Gonzales-Healthcare-Systems_standardcharges.csv\n"
        "contact-name: G\ncontact-email: g@gonzaleshealthcare.com\n"),
    "https://www.gonzaleshealthcare.com/": (200, "text/html", "<html><body>Gonzales Healthcare Systems, Gonzales, TX 78629</body></html>"),
    "https://www.reaganhealth.com/cms-hpt.txt": (200, "text/plain",
        "location-name: Reagan Hospital Distirct\n"
        "source-page-url: https://www.reaganhealth.com/getpage.php?name=Price_Transparency\n"
        f"mrf-url: {REAGAN_CSV}\ncontact-name: R\ncontact-email: r@reaganhealth.com\n"),
    "https://www.reaganhealth.com/": (200, "text/html",
        "<html><body><div>1300 North Main Big Lake, TX 76932 | 325-884-2561</div><ul>"
        "<li><a href='getpage.php?name=About'>About Us</a></li><li><a href='getpage.php?name=Tax'>Tax Rate Information</a></li>"
        "<li><a href='getpage.php?name=Price_Transparency'>Price Transparency</a><ul>"
        f"<li><a href='{REAGAN_CSV}'>Reagan Hospital District Standard Charges</a></li>"
        "<li><a href='getpage.php?name=Estimator'>Patient Liability Estimator</a></li>"
        "<li><a href='getpage.php?name=Billable'>List of Billable Services</a></li></ul></li></ul></body></html>"),
    REAGAN_CSV: (200, "text/csv", CMS_CSV.format(name="Reagan Hospital District", date="1/7/2026",
                                                 addr="1300 N Main, Big Lake, TX 76932")),
    "https://www.blocked-example.org/cms-hpt.txt": (403, "text/html", "<html>Access denied</html>"),
    "https://www.blocked-example.org/": (403, "text/html", "<html>Access denied</html>"),
}


class Resp:
    def __init__(self, url, status, ctype, body, headers=None):
        self.url, self.status_code, self.body = url, status, body
        self.headers = {"Content-Type": ctype, **(headers or {})}

    def iter_content(self, chunk_size=1):
        for i in range(0, len(self.body), chunk_size):
            yield self.body[i:i + chunk_size]

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeWeb:
    def __init__(self):
        self.headers, self.seen = {}, []

    def get(self, url, headers=None, **k):
        self.seen.append(url)
        url = re.sub(r"^https://(?!www\.)(nwmrmc|reaganhealth|deltahealthsystem|gonzaleshealthcare|blocked-example|freemanhealthnw|freemanhealth|anyorder)",
                     r"https://www.\1", url)
        if url not in SITES:
            return Resp(url, 404, "text/html", b"<html>not found</html>")
        st, ct, body = SITES[url]
        body = body if isinstance(body, bytes) else body.encode()
        rng = (headers or {}).get("Range", "")
        m = re.match(r"bytes=(\d*)-(\d*)", rng)
        if st == 200 and m:
            n = len(body)
            a, b = m.groups()
            start, end = (n - int(b), n - 1) if not a else (int(a), min(int(b) if b else n - 1, n - 1))
            start = max(start, 0)
            return Resp(url, 206, ct, body[start:end + 1], {"Content-Range": f"bytes {start}-{end}/{n}"})
        return Resp(url, st, ct, body, {"Content-Length": str(len(body))})

    head = get


H_NWMRMC = dict(ccn="250042", name="Northwest Missississippi Regional Medical Center", pos_name="",
                address="1970 Hospital Drive", city="Clarksdale", state="MS", zip="38614",
                hpt_txt_domain="deltahealthsystem.org", txt_check="unknown",
                txt_check_reason="uncertain match; needs review")
H_REAGAN = dict(ccn="451301", name="Reagan Memorial Hospital", pos_name="", address="1300 N Main Avenue",
                city="Big Lake", state="TX", zip="76932", hpt_txt_domain="gonzaleshealthcare.com",
                txt_check="unknown", txt_check_reason="uncertain match; needs review")


@pytest.fixture
def pol(tmp_path, monkeypatch):
    monkeypatch.setattr(rh, "SAMPLES", tmp_path / "samples")
    monkeypatch.setattr(rh, "ROOT", tmp_path)
    return rh.Polite(FakeWeb(), pause=0)


def test_finds_nwmrmc_own_website_price_page_and_reads_inside_its_zip(pol):
    r = rh.review(pol, H_NWMRMC, ["nwmrmc.org", "deltahealthsystem.org"], set())
    assert r["auto_verdict"] == "better website found"
    assert r["best_website"] == "nwmrmc.org"
    assert r["website_now_lists"].startswith("Delta Health System")
    assert r["price_page"].endswith("/price.html")
    assert r["price_page_claims_machine_readable"] == "yes"
    assert r["estimator"] == "https://estimator.example.com/nwmrmc"
    assert r["file_format"] == "csv" and r["file_template"].startswith("CMS CSV template")
    assert r["machine_readable"].startswith("yes")
    assert r["file_names_hospital"] == "yes"
    assert "zip holds 646001574_" in r["file_notes"]
    assert r["suggested_domains_row"].startswith("250042,nwmrmc.org,manual,")


def test_finds_reagan_file_from_the_menu_and_flags_the_double_extension(pol):
    r = rh.review(pol, H_REAGAN, ["reaganhealth.com"], set())
    assert r["best_website"] == "reaganhealth.com"
    assert r["auto_verdict"] == "better website found"
    assert "1300 N Main Avenue" in r["home_page_shows"] or "76932" in r["home_page_shows"]
    assert r["price_file"] == REAGAN_CSV
    assert r["machine_readable"].startswith("yes")
    assert "double extension" in r["file_notes"]
    assert r["file_ein"].replace("-", "") == "756003050"
    assert "Patient Liability Estimator" not in r["estimator"] and r["estimator"].endswith("name=Estimator")


def test_a_website_that_refuses_us_goes_to_a_person_and_is_not_retried_around(pol):
    h = dict(H_REAGAN, ccn="999999", hpt_txt_domain="blocked-example.org")
    r = rh.review(pol, h, [], set())
    assert r["auto_verdict"] == "blocked: check in a browser"
    assert "refused automated access" in r["blocked"]
    assert pol.sess.seen.count("https://www.blocked-example.org/") <= 1


def test_file_checks_name_pdfs_web_pages_and_excel():
    assert rh.kind_of(b"%PDF-1.7") == "pdf"
    assert rh.kind_of(b"<!DOCTYPE html><html>") == "html"
    assert rh.template("json", b'{"hospital_name":"X","last_updated_on":"2026-01-01","version":"2.0.0"}')[
        "template"] == "CMS JSON template"
    assert rh.template("csv", b"code,description,price\n1,a,2\n")["template"] == "CSV with charges, not the CMS template"


def test_menu_and_footer_links_are_found_by_their_words():
    links, _ = rh.parse_page(b"<footer><a href='/hipaa'>HIPAA</a><a href='/pt'>Price Transparency</a>"
                             b"<a href='/mychart'>MyChart</a></footer>", "https://www.creekhealth.org/")
    assert rh.price_links(links, "creekhealth.org") == ["https://www.creekhealth.org/pt"]


def test_robots_txt_is_respected_for_pages(monkeypatch):
    monkeypatch.setitem(SITES, "https://www.reaganhealth.com/robots.txt",
                        (200, "text/plain", "User-agent: *\nDisallow: /\n"))
    pol = rh.Polite(FakeWeb(), pause=0)
    assert pol.page("https://www.reaganhealth.com/") is None


def test_apply_review_sets_the_website_and_keeps_line_endings(tmp_path):
    dom = tmp_path / "domains.csv"
    dom.write_bytes(b"ccn,domains,source,note\r\n451301,gonzaleshealthcare.com,llm,old\r\n")
    checks = tmp_path / "manual_checks.csv"
    decisions = [
        {"ccn": "451301", "name": "Reagan", "website_decision": "suggested", "website": "reaganhealth.com",
         "file_check": "readable", "notes": "menu > Price Transparency", "reviewer": "jn", "reviewed_on": "2026-12-06"},
        {"ccn": "250042", "name": "NWMRMC", "website_decision": "other", "website": "https://www.nwmrmc.org/",
         "file_check": "readable", "notes": "", "reviewer": "jn", "reviewed_on": "2026-12-06"},
        {"ccn": "370244", "name": "Council Oak", "website_decision": "unsure", "website": "",
         "file_check": "blocked", "notes": "", "reviewer": "jn", "reviewed_on": "2026-12-06"},
    ]
    decisions[1]["website"] = "nwmrmc.org"
    changes, problems = apply_review.apply(decisions, dom, checks)
    text = dom.read_bytes()
    assert text.count(b"\r\n") == 3 and b"\n" not in text.replace(b"\r\n", b"")
    assert b"451301,reaganhealth.com,manual," in text and b"gonzales" not in text
    assert b"250042,nwmrmc.org,manual," in text
    assert len(changes) == 2 and not problems
    rows = list(csv.DictReader(checks.open()))
    assert {r["ccn"] for r in rows} == {"451301", "250042", "370244"}


def test_apply_review_rejects_things_that_are_not_websites(tmp_path):
    dom = tmp_path / "domains.csv"
    dom.write_text("ccn,domains,source,note\n")
    _, problems = apply_review.apply([{"ccn": "451301", "website_decision": "other", "website": "not a site"}],
                                     dom, tmp_path / "c.csv")
    assert problems and dom.read_text() == "ccn,domains,source,note\n"


# ---- cases from the first live run (2026-12-08) ----

def test_a_refused_site_is_never_picked_as_best_for_lack_of_a_rival(pol, monkeypatch):
    # Live: nwmrmc.org answered 403, and the crawler then named deltahealthsystem.org "best".
    for u in ("https://www.nwmrmc.org/cms-hpt.txt", "https://www.nwmrmc.org/"):
        monkeypatch.setitem(SITES, u, (403, "text/html", "<html>Access denied</html>"))
    r = rh.review(pol, H_NWMRMC, ["nwmrmc.org", "deltahealthsystem.org"], set())
    assert r["auto_verdict"] == "blocked: check in a browser"
    assert r["best_website"] == ""
    assert "nwmrmc.org" in r["blocked"]
    assert r["suggested_domains_row"] == ""


def test_a_readable_file_naming_another_hospital_is_said_plainly(pol, monkeypatch):
    # Live: EAMC-Lanier's site lists East Alabama Medical Center's file only.
    url = "https://www.eastalabamahealth.org/636000526_EastAlabama_standardcharges.zip"
    monkeypatch.setitem(SITES, "https://www.eastalabamahealth.org/cms-hpt.txt", (200, "text/plain",
        f"location-name: East Alabama Medical Center\nsource-page-url: https://www.eastalabamahealth.org/p\n"
        f"mrf-url: {url}\ncontact-name: x\ncontact-email: x@eastalabamahealth.org\n"))
    monkeypatch.setitem(SITES, url, (200, "application/zip", zipped("636000526_EastAlabama_standardcharges.csv",
        CMS_CSV.format(name="East Alabama Medical Center", date="2026-10-01", addr="2000 Pepperell Pkwy, Opelika, AL 36801"))))
    h = dict(H_REAGAN, ccn="010780", name="Eamc - Lanier", address="4800 48th Street", city="Valley", state="AL",
             zip="36854", hpt_txt_domain="eastalabamahealth.org")
    r = rh.review(pol, h, [], set())
    assert r["auto_verdict"] == "needs a person"
    assert r["machine_readable"].startswith("readable, but names another hospital: East Alabama Medical Center")
    assert "Open the file" in r["to_check"]


def zip64(name: str, text: str, monkeypatch) -> bytes:
    import zipfile as zf
    monkeypatch.setattr(zf, "ZIP64_LIMIT", 16)   # small limit: Python writes ZIP64 records, as big files have
    b = io.BytesIO()
    with zf.ZipFile(b, "w", zf.ZIP_DEFLATED) as z:
        z.writestr("readme.txt", "hello")
        z.writestr(name, text * 20)
    monkeypatch.undo()
    return b.getvalue()


def test_reads_inside_zip64_files(pol, monkeypatch):
    body = zip64("x_standardcharges.csv", CMS_CSV.format(name="Reagan Hospital District", date="2026-10-01",
                                                          addr="1300 N Main, Big Lake, TX 76932"), monkeypatch)
    assert b"PK\x06\x06" in body
    url = "https://www.reaganhealth.com/z64_standardcharges.zip"
    monkeypatch.setitem(SITES, url, (200, "application/zip", body))
    f = rh.check_file(pol, url, H_REAGAN, set())
    assert f["kind"] == "csv" and f["template"].startswith("CMS CSV template"), f["notes"]
    assert "zip holds x_standardcharges.csv (+1 more files)" in f["notes"]


def test_a_zip_that_cannot_be_opened_is_couldnt_check_not_no(pol, monkeypatch):
    url = "https://www.reaganhealth.com/broken_standardcharges.zip"
    monkeypatch.setitem(SITES, url, (200, "application/zip", b"PK\x03\x04" + b"\0" * 5000))
    monkeypatch.setitem(SITES, "https://www.reaganhealth.com/cms-hpt.txt", (200, "text/plain",
        f"location-name: Reagan Memorial Hospital\nsource-page-url: https://www.reaganhealth.com/p\n"
        f"mrf-url: {url}\ncontact-name: x\ncontact-email: x@reaganhealth.com\n"))
    monkeypatch.setitem(SITES, "https://www.reaganhealth.com/", (200, "text/html", "<html>1300 North Main Big Lake, TX 76932</html>"))
    r = rh.review(pol, H_REAGAN, ["reaganhealth.com"], set())
    assert r["machine_readable"].startswith("couldn't check: zip")
    assert "did not agree" not in r["to_check"]


def test_name_alone_on_a_system_site_does_not_confirm(pol, monkeypatch):
    # Live: creekhealth.org lists all Creek Nation hospitals in its menu; the name alone confirmed it.
    monkeypatch.setitem(SITES, "https://www.creekhealth.org/cms-hpt.txt", (200, "text/plain",
        "location-name: Muscogee Creek Nation Hospital & Clinics\nsource-page-url: https://www.creekhealth.org/pt\n"
        "mrf-url: https://www.creekhealth.org/files/730967185_mcn_standardcharges.zip\ncontact-name: x\ncontact-email: x@creekhealth.org\n"))
    monkeypatch.setitem(SITES, "https://www.creekhealth.org/", (200, "text/html",
        "<html><body><nav>Hospitals<a href='/coch'>Council Oak Comprehensive Healthcare</a>"
        "<a href='/cnch'>Creek Nation Community Hospital</a></nav><footer><a href='/pt'>Price Transparency</a></footer></body></html>"))
    h = dict(H_REAGAN, ccn="370244", name="Council Oak Comprehensive Healthcare", address="9100 E 91st St",
             city="Tulsa", state="OK", zip="74133", hpt_txt_domain="creekhealth.org")
    r = rh.review(pol, h, [], set())
    assert r["best_website"] == "creekhealth.org"
    assert r["auto_verdict"] == "needs a person"


def test_shared_system_site_hospital_page_site_search_and_multi_location_file(pol, monkeypatch):
    # Live (2026-12-08): creekhealth.org serves several Creek Nation hospitals; Council Oak is in its
    # Hospitals menu; the price page turns up through the site's search box (?s=price).
    csv_url = "https://www.creekhealth.org/wp-content/uploads/730967185_mcn_standardcharges.csv"
    multi = CMS_CSV.format(name="Muscogee Creek Nation Hospital & Clinics", date="2026-05-05",
                           addr="10109 E 79th St, Tulsa, OK 74133 | 309 N 14th St, Okemah, OK 74859")
    multi = multi.replace("Muscogee Creek Nation Hospital & Clinics,\"",
                          "Council Oak Comprehensive Healthcare|Creek Nation Community Hospital,\"", 1)
    home = ("<html><head><link rel='stylesheet' href='/wp-content/themes/x.css'></head><body>"
            "<form action='/' method='get'><input type='search' name='s' placeholder=\"I'm looking for...\"></form>"
            "<nav>Hospitals<a href='/council-oak/'>Council Oak Comprehensive Healthcare</a>"
            "<a href='/cnch/'>Creek Nation Community Hospital</a><a href='/contact/'>Contact</a></nav></body></html>")
    for u, v in {
        "https://www.creekhealth.org/cms-hpt.txt": (200, "text/plain",
            f"location-name: Muscogee Creek Nation Hospital & Clinics\nsource-page-url: https://www.creekhealth.org/pt\n"
            f"mrf-url: {csv_url}\ncontact-name: x\ncontact-email: x@creekhealth.org\n"),
        "https://www.creekhealth.org/": (200, "text/html", home),
        "https://www.creekhealth.org/council-oak/": (200, "text/html",
            "<html><body><h1>Council Oak Comprehensive Healthcare</h1><p>10109 E 79th St, Tulsa, OK 74133</p></body></html>"),
        "https://www.creekhealth.org/?s=price+transparency": (200, "text/html",
            "<html><body><h1>1 search results for price transparency</h1><a href='/price-transparency/'>Price Transparency</a></body></html>"),
        "https://www.creekhealth.org/price-transparency/": (200, "text/html",
            f"<html><body><a href='{csv_url}'>Standard charges (machine readable file)</a></body></html>"),
        csv_url: (200, "text/csv", multi),
    }.items():
        monkeypatch.setitem(SITES, u, v)
    h = dict(H_REAGAN, ccn="370244", name="Council Oak Comprehensive Healthcare", address="10109 E 79th St",
             city="Tulsa", state="OK", zip="74133", hpt_txt_domain="creekhealth.org")
    r = rh.review(pol, h, [], set())
    assert r["shared_site"].endswith("/council-oak/")
    assert r["price_link_found_by"] == "site search"
    assert r["price_page"].endswith("/price-transparency/")
    assert r["machine_readable"].startswith("yes")
    assert "file lists 2 locations including this hospital" in r["file_notes"]
    assert "Shared health-system site" in r["to_check"]
    assert r["best_evidence"].startswith("hospital's page shows") and "74133" in r["best_evidence"]


def test_file_link_words_seen_on_real_price_pages():
    # creekhealth.org: "View Standard Charge File" (singular), to a link with no file extension.
    links = [("https://www.creekhealth.org/cdm.aspx?id=7", "View Standard Charge File"),
             ("https://www.creekhealth.org/estimator", "Patient Price Estimator"),
             ("https://www.nwmrmc.org/x", "Hospital Charges Listing (machine readable format)"),
             ("https://www.creekhealth.org/careers", "Careers")]
    assert [u for u, _ in rh.file_links(links)] == ["https://www.creekhealth.org/cdm.aspx?id=7", "https://www.nwmrmc.org/x"]


def test_names_forgive_small_misspellings_but_not_other_hospitals():
    # CMS spells it 'Missississippi'; the hospital's own cms-hpt.txt spells it right.
    assert rh.name_score("Northwest Missississippi Regional Medical Center", "Clarksdale",
                         "Northwest Mississippi Regional Medical Center") >= 0.9
    assert rh.name_score("Council Oak Comprehensive Healthcare", "Tulsa", "Creek Nation Community Hospital") < 0.5
    assert rh.name_score("Northwest Mississippi Regional Medical Center", "Clarksdale", "Delta Health System") < 0.5
    assert rh.name_score("Northwest Medical Center", "Tucson", "Northeast Medical Center") < 0.9


def test_plain_verdicts_for_excel_pdf_and_web_pages():
    # Live: Council Oak's file is an .xlsx; the verdict led with zip internals.
    assert rh.file_verdict({"status": 200, "kind": "xlsx", "notes": ["zip holds no CSV or JSON: [Content_Types].xml"]}) \
        == "no: Excel workbook (.xlsx); CMS requires its CSV or JSON template"
    assert rh.file_verdict({"status": 200, "kind": "pdf", "notes": []}).startswith("no: PDF")


def test_on_a_system_site_the_hospitals_own_file_is_found_not_a_sisters(pol, monkeypatch):
    # Live (2026-12-08): freemanhealthnw.com for Siloam Springs Regional Hospital; the crawler
    # checked Freeman Neosho Hospital's file and stopped.
    base = "https://www.freemanhealthnw.com/files/"
    neosho, siloam = base + "1_Freeman-Neosho_standardcharges.csv", base + "2_Siloam-Springs_standardcharges.csv"
    for u, v in {
        "https://www.freemanhealthnw.com/cms-hpt.txt": (200, "text/plain",
            f"location-name: Freeman Neosho Hospital\nsource-page-url: https://www.freemanhealthnw.com/pt\nmrf-url: {neosho}\n"
            "contact-name: x\ncontact-email: x@freemanhealthnw.com\n\n"
            f"location-name: Siloam Springs Regional Hosp\nsource-page-url: https://www.freemanhealthnw.com/pt\nmrf-url: {siloam}\n"
            "contact-name: x\ncontact-email: x@freemanhealthnw.com\n"),
        "https://www.freemanhealthnw.com/": (200, "text/html",
            f"<html><body>Siloam Springs Regional Hospital, 603 N Progress Ave, Siloam Springs, AR 72761"
            f"<footer><a href='{neosho}'>Standard Charges (machine readable)</a></footer></body></html>"),
        neosho: (200, "text/csv", CMS_CSV.format(name="Freeman Neosho Hospital", date="2026-10-01", addr="113 W Hickory St, Neosho, MO 64850")),
        siloam: (200, "text/csv", CMS_CSV.format(name="Siloam Springs Regional Hospital", date="2026-10-01",
                                                 addr="603 N Progress Ave, Siloam Springs, AR 72761")),
    }.items():
        monkeypatch.setitem(SITES, u, v)
    h = dict(H_REAGAN, ccn="040001", name="Siloam Springs Regional Hospital", address="603 N Progress Ave",
             city="Siloam Springs", state="AR", zip="72761", hpt_txt_domain="freemanhealthnw.com")
    r = rh.review(pol, h, [], set())
    assert r["price_file"] == siloam, r["price_file"]
    assert r["machine_readable"].startswith("yes")
    assert r["file_names_hospital"] == "yes"


def test_freeman_trail_billing_section_offsite_price_page_and_the_right_download_row(pol, monkeypatch):
    # Live (2026-12-08), as the reviewer found it: freemanhealthnw.com > Patients & Visitors >
    # Financial Information > "Price Information" -> freemanhealth.com/price-transparency/, a list of
    # 8 files each behind a bare "Download"; Siloam Springs' is 7th, as "Siloam Springs Medical Center".
    rows = ["Freeman Joplin - West", "Freeman Joplin - East", "Freeman Fort Scott Hospital, Inc.", "Freeman Neosho",
            "Freeman Health System - Bentonville Medical Center", "Freeman Health System - Springdale Medical Center",
            "Freeman Health System - Siloam Springs Medical Center", "Freeman Health System - Willow Creek Medical Center"]
    base = "https://www.freemanhealth.com/files/"
    lst = "".join(f"<div class='row'><span>CSV</span><span>{r} Standard Charges and Machine-Readable File</span>"
                  f"<a href='{base}{i}.csv'>Download</a></div>" for i, r in enumerate(rows))
    siloam = base + "6.csv"
    pages = {
        "https://www.freemanhealthnw.com/cms-hpt.txt": (404, "text/html", "not found"),
        "https://www.freemanhealthnw.com/": (200, "text/html",
            "<html><body><h1>Freeman Health System - Siloam Springs</h1><p>603 N Progress Ave, Siloam Springs, AR 72761</p>"
            "<nav><a href='/patients-visitors'>Patients &amp; Visitors</a><a href='/careers'>Careers</a></nav></body></html>"),
        "https://www.freemanhealthnw.com/patients-visitors": (200, "text/html",
            "<html><body><a href='/financial-information'>Financial Information</a><a href='/events'>Events</a></body></html>"),
        "https://www.freemanhealthnw.com/financial-information": (200, "text/html",
            "<html><body><a href='/billing-insurance'>Billing &amp; Insurance</a>"
            "<a href='https://www.freemanhealth.com/price-transparency/'>Price Information</a></body></html>"),
        "https://www.freemanhealth.com/price-transparency/": (200, "text/html",
            f"<html><body><h2>Freeman Health System machine-readable files</h2>{lst}</body></html>"),
    }
    for i, r in enumerate(rows):
        pages[f"{base}{i}.csv"] = (200, "text/csv", CMS_CSV.format(name=r, date="2026-10-01", addr="1 Main St, Joplin, MO 64804"))
    pages[siloam] = (200, "text/csv", CMS_CSV.format(name="Freeman Health System - Siloam Springs Medical Center",
                                                     date="2026-10-01", addr="603 N Progress Ave, Siloam Springs, AR 72761"))
    for u, v in pages.items():
        monkeypatch.setitem(SITES, u, v)
    h = dict(H_REAGAN, ccn="040001", name="Siloam Springs Regional Hospital", address="603 North Progress Avenue",
             city="Siloam Springs", state="AR", zip="72761", hpt_txt_domain="freemanhealthnw.com")
    r = rh.review(pol, h, [], set())
    assert r["price_page"] == "https://www.freemanhealth.com/price-transparency/"
    assert r["price_link_found_by"] == "followed Patients & Visitors > Financial Information"
    assert r["price_file"] == siloam, r["price_file"]
    assert r["file_names_hospital"] == "yes" and r["machine_readable"].startswith("yes")
    assert pol.sess.seen.count(base + "0.csv") == 0     # went straight to the Siloam Springs row


def test_swapped_neighbouring_letters_are_a_typo_too():
    # Live: tucson-rehabhospital.com's cms-hpt.txt lists 'Tuscon Rehabilitation Hospital'.
    assert rh.name_score("Tucson Rehabilitation Hospital", "South Tucson", "Tuscon Rehabilitation Hospital") >= 0.9
    assert not rh._typo_of("northwest", "northeast")       # a letter changed: a different word
    assert not rh._typo_of("form", "from")                  # too short to tell
    assert not rh._typo_of("tucson", "tusocn")              # letters moved further apart



def _site(monkeypatch, host, pages):
    for path, html in pages.items():
        monkeypatch.setitem(SITES, f"https://www.{host}{path}", (200, "text/html", html))
    monkeypatch.setitem(SITES, f"https://www.{host}/cms-hpt.txt", (404, "text/html", "not found"))


@pytest.mark.parametrize("pages, trail", [
    # Patient Services > Pricing > Price Transparency
    ({"/": "<a href='/careers'>Careers</a><a href='/news'>News</a><a href='/patient-services'>Patient Services</a>",
      "/patient-services": "<a href='/pricing'>Pricing</a><a href='/events'>Events</a>",
      "/pricing": "<a href='/pt'>Price Transparency</a>"},
     "followed Patient Services"),   # 'Pricing' there is a price link; read_site goes on to Price Transparency
    # Billing > Patient Information > Standard Charges
    ({"/": "<a href='/about'>About</a><a href='/billing'>Billing</a>",
      "/billing": "<a href='/patient-info'>Patient Information</a>",
      "/patient-info": "<a href='/sc'>Standard Charges</a>"},
     "followed Billing > Patient Information"),
    # The more price-like link wins, wherever it is: Pricing is opened before Patients & Visitors
    ({"/": "<a href='/patients'>Patients &amp; Visitors</a><a href='/costs'>Pricing &amp; Estimates</a>",
      "/patients": "<a href='/x'>Nothing here</a>",
      "/costs": "<a href='/pt'>Price Transparency</a>"},
     "followed Pricing & Estimates"),
])
def test_finds_price_links_whatever_order_the_site_uses(pol, monkeypatch, pages, trail):
    _site(monkeypatch, "anyorder.org", {k: f"<html><body>{v}</body></html>" for k, v in pages.items()})
    links, _ = rh.parse_page(SITES["https://www.anyorder.org/"][2].encode(), "https://www.anyorder.org/")
    found, path = rh.hunt_price_pages(pol, links, "anyorder.org", start="https://www.anyorder.org/")
    assert found and found[0].endswith(("/pt", "/sc", "/pricing"))
    assert "followed " + " > ".join(path) == trail
    assert not any(u.endswith(("/careers", "/news", "/events", "/about")) for u in pol.sess.seen)


def test_hunting_stops_after_a_few_pages(pol, monkeypatch):
    pages = {"/": "".join(f"<a href='/p{i}'>Patient page {i}</a>" for i in range(30))}
    pages.update({f"/p{i}": f"<a href='/q{i}'>Patient info {i}</a>" for i in range(30)})
    _site(monkeypatch, "anyorder.org", {k: f"<html><body>{v}</body></html>" for k, v in pages.items()})
    links, _ = rh.parse_page(SITES["https://www.anyorder.org/"][2].encode(), "https://www.anyorder.org/")
    found, _ = rh.hunt_price_pages(pol, links, "anyorder.org")
    assert found == [] and len([u for u in pol.sess.seen if "anyorder" in u]) <= rh.HUNT_PAGES + 2



def test_a_pricing_page_without_the_file_leads_on_to_price_transparency(pol, monkeypatch):
    csv_url = "https://www.anyorder.org/files/123456789_Any-Order-Hospital_standardcharges.csv"
    _site(monkeypatch, "anyorder.org", {
        "/": "<html><body><p>1300 N Main Avenue, Big Lake, TX 76932</p><a href='/patient-services'>Patient Services</a></body></html>",
        "/patient-services": "<html><body><a href='/pricing'>Pricing</a></body></html>",
        "/pricing": "<html><body><a href='/pt'>Price Transparency</a><a href='/estimate'>Get an estimate</a></body></html>",
        "/pt": f"<html><body><a href='{csv_url}'>Standard charges (machine readable)</a></body></html>"})
    monkeypatch.setitem(SITES, csv_url, (200, "text/csv", CMS_CSV.format(
        name="Reagan Memorial Hospital", date="2026-10-01", addr="1300 N Main, Big Lake, TX 76932")))
    site = rh.read_site(pol, H_REAGAN, "anyorder.org")
    assert site["files"] == [csv_url]
    assert site["found_by"] == "followed Patient Services"


def test_the_standard_charges_page_comes_before_the_shoppable_services_page():
    # Live (2026-12-08): Banner Lassen Medical Center's page links both.
    links = [("https://www.bannerhealth.com/pt-shoppable", "View our shoppable services price transparency for Banner Lassen Medical Center."),
             ("https://www.bannerhealth.com/pt", "View our hospital price transparency for Banner Lassen Medical Center.")]
    assert rh.price_links(links, "bannerhealth.com") == ["https://www.bannerhealth.com/pt", "https://www.bannerhealth.com/pt-shoppable"]


def test_stopping_saves_the_hospitals_already_checked(tmp_path, monkeypatch):
    # Ctrl+C often never reaches Python from Git Bash; 'q' + Enter (or Ctrl+C) sets STOP instead.
    import signal
    monkeypatch.setattr(rh, "OUT", tmp_path / "q.csv")
    monkeypatch.setattr(rh, "PAGE", tmp_path / "p.html")
    monkeypatch.setattr(rh, "SAMPLES", tmp_path / "s")
    monkeypatch.setattr(rh, "ROOT", tmp_path)
    monkeypatch.setattr(rh, "unsure_hospitals", lambda ccns=None, reason="": [H_NWMRMC, H_REAGAN])
    monkeypatch.setattr(rh, "load_leads", lambda: {"250042": ["nwmrmc.org"], "451301": ["reaganhealth.com"]})
    monkeypatch.setattr(rh, "load_eins", lambda: {})
    real_review = rh.review

    def review_then_stop(pol, h, *a, **k):
        r = real_review(pol, h, *a, **k)
        rh.STOP.set()            # as if the person typed q after the first hospital
        return r
    monkeypatch.setattr(rh, "review", review_then_stop)
    orig_init = rh.Polite.__init__
    monkeypatch.setattr(rh.Polite, "__init__", lambda self, sess=None, pause=0: orig_init(self, FakeWeb(), pause=0))
    old = signal.getsignal(signal.SIGINT)
    try:
        rh.main(["--ccn", "250042", "451301", "--workers", "1"])
    finally:
        signal.signal(signal.SIGINT, old)
        rh.STOP.clear()
    rows = list(csv.DictReader((tmp_path / "q.csv").open()))
    assert [r["ccn"] for r in rows] == ["250042"]


def test_a_stopped_request_raises_before_it_is_sent():
    pol = rh.Polite(FakeWeb(), pause=0)
    rh.STOP.set()
    try:
        with pytest.raises(rh.Stopped):
            pol._wait("example.org")
    finally:
        rh.STOP.clear()


# ---- cases from batch 2 (2026-12-08)

def test_a_counseling_centre_in_the_same_town_is_not_the_hospital():
    links = [rh.Link(("https://lecomhealth.com/location/corry-counseling-of-lecom-health/", "Corry Counseling of LECOM Health")),
             rh.Link(("https://lecomhealth.com/location/corry-memorial-hospital/", "Corry Memorial Hospital"))]
    h = dict(name="Lecom Health Corry Memorial Hospital", city="Corry")
    assert rh.hospital_page(links, h, "lecomhealth.com").endswith("/corry-memorial-hospital/")
    assert rh.hospital_page(links[:1], h, "lecomhealth.com") == ""
    # a word that is in the hospital's own name is fine
    rehab = [rh.Link(("https://ssm-rehab.com/richmond-heights", "SSM Health Rehabilitation Hospital - Richmond Heights"))]
    assert rh.hospital_page(rehab, dict(name="Ssm Health Rehabilitation Hospital", city="Richmond Heights"), "ssm-rehab.com")


def test_articles_and_pdfs_are_not_price_pages():
    links = [("https://www.centaurihs.com/cms-provides-new-price-transparency-guidance/", "CMS provides new price transparency guidance"),
             ("https://www.example.org/news/2026/01/price-transparency-update", "Price transparency update"),
             ("https://www.example.org/files/report.pdf", "View PDF: price transparency report"),
             ("https://www.example.org/patients/price-transparency", "Price Transparency")]
    assert rh.price_links(links, "example.org") == ["https://www.example.org/patients/price-transparency"]


def test_a_site_with_no_sign_of_the_hospital_is_not_hunted(pol, monkeypatch):
    # centaurihs.com (a vendor's site) was listed for two hospitals and hunted through blog pages.
    pages = {"/": "<a href='/resources/'>Resources</a><a href='/contact/'>Talk to an expert</a><a href='/about'>About us</a>"}
    _site(monkeypatch, "anyorder.org", {k: f"<html><body>{v}</body></html>" for k, v in pages.items()})
    site = rh.read_site(pol, H_REAGAN, "anyorder.org")
    assert site["files"] == [] and site["found_by"] == ""
    assert not any(u.endswith(("/resources/", "/contact/", "/about")) for u in pol.sess.seen)


def test_a_price_page_listing_this_hospitals_file_is_evidence(pol, monkeypatch):
    # northernlighthealth.org: no address on the home page, no cms-hpt.txt, but its price page lists
    # a file for Northern Light Acadia Hospital; it was ignored.
    f = "https://www.anyorder.org/files/010211501_Northern-Light-Acadia-Hospital_standardcharges.csv"
    _site(monkeypatch, "anyorder.org", {
        "/": "<html><body><h1>Northern Light Health</h1><a href='/resources/price-transparency'>Price Transparency</a></body></html>",
        "/resources/price-transparency": "<html><body>"
            "<p>Northern Light Eastern Maine Medical Center</p><a href='/files/1_EMMC_standardcharges.csv'>Download</a>"
            f"<p>Northern Light Acadia Hospital</p><a href='{f}'>Download</a></body></html>"})
    monkeypatch.setitem(SITES, f, (200, "text/csv", CMS_CSV.format(name="Northern Light Acadia Hospital", date="2026-10-01",
                                                                     addr="268 Stillwater Ave, Bangor, ME 04401")))
    h = dict(H_REAGAN, ccn="204006", name="Northern Light Acadia Hospital", address="268 Stillwater Avenue",
             city="Bangor", state="ME", zip="04401", hpt_txt_domain="portalapprev.com")
    r = rh.review(pol, h, ["anyorder.org"], set())
    assert r["best_website"] == "anyorder.org"
    assert r["price_file"] == f and r["machine_readable"].startswith("yes") and r["file_names_hospital"] == "yes"


def test_cms_hpt_txt_gets_one_try_per_address():
    calls = []

    class Slow:
        headers = {}

        def get(self, url, **k):
            calls.append((url, k.get("timeout")))
            raise rh.http.requests.exceptions.ReadTimeout("read timed out")
    pol = rh.Polite(Slow(), pause=0)
    got = pol.fetch_hpt("iuhealth.org")
    assert got["entries"] == [] and "timed out" in got["domain"]["access_issue"]
    assert [u for u, _ in calls] == ["https://www.iuhealth.org/cms-hpt.txt", "https://iuhealth.org/cms-hpt.txt"]
    assert all(t <= 20 for _, t in calls)


def test_an_old_file_in_cms_hpt_does_not_hide_the_new_one_on_the_price_page(pol, monkeypatch):
    # Spot check (2026-12-09): Troy Regional's cms-hpt.txt still named the 2024 file; the price page had
    # one updated 12/31/2025. The crawler stopped at the old file and called the hospital out of date.
    base = "https://www.troymedicalcenter.com/docs/"
    old, new = base + "636001_troy-regional_standardcharges_2024.csv", base + "636001_troy-regional_standardcharges_2025.csv"
    addr = "1330 Highway 231 South, Troy, AL 36081"
    for u, v in {
        "https://www.troymedicalcenter.com/cms-hpt.txt": (200, "text/plain",
            f"location-name: Troy Regional Medical Center\nsource-page-url: https://www.troymedicalcenter.com/charges\n"
            f"mrf-url: {old}\ncontact-name: x\ncontact-email: x@troymedicalcenter.com\n"),
        "https://www.troymedicalcenter.com/": (200, "text/html",
            f"<html><body>Troy Regional Medical Center, {addr}<footer>"
            f"<a href='https://www.troymedicalcenter.com/charges'>Price Transparency</a></footer></body></html>"),
        "https://www.troymedicalcenter.com/charges": (200, "text/html",
            f"<html><body><a href='{old}'>Standard charges 2024 (CSV)</a> <a href='{new}'>Standard charges 2025 (CSV)</a>"
            "</body></html>"),
        old: (200, "text/csv", CMS_CSV.format(name="Troy Regional Medical Center", date="2024-12-31", addr=addr)),
        new: (200, "text/csv", CMS_CSV.format(name="Troy Regional Medical Center", date="2026-01-01", addr=addr)),
    }.items():
        monkeypatch.setitem(SITES, u, v)
    monkeypatch.setitem(SITES, "https://www.troymedicalcenter.com/robots.txt", (404, "text/plain", ""))
    h = dict(H_REAGAN, ccn="010126", name="Troy Regional Medical Center", address="1330 Highway 231 South",
             city="Troy", state="AL", zip="36081", hpt_txt_domain="troymedicalcenter.com")
    r = rh.review(pol, h, [], set())
    assert r["price_file"] == new, r["price_file"]

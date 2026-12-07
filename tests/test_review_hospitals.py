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
        url = re.sub(r"^https://(?!www\.)(nwmrmc|reaganhealth|deltahealthsystem|gonzaleshealthcare|blocked-example)",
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

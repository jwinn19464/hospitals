"""The Hub audit on made-up file checks and reviews (no websites)."""

import csv

from scripts import audit_hub as ah
rh = ah.rh

HOSP = {"ccn": "391308", "name": "Lecom Health Corry Memorial Hospital", "city": "Corry", "state": "PA",
        "zip": "16407", "facility_type": "Acute Care Hospitals", "txt_check": "unknown", "txt_check_reason": "",
        "hpt_txt_domain": "lecomhealth.com", "hpt_exempt": "False", "exempt_note": "", "mrf_last_updated_on": "",
        "mrf_url": "https://millcreek.example/251002937_millcreek-community-hospital_standardcharges.csv"}

GOOD = {"url": "u", "status": 200, "kind": "csv", "ok": True, "template": "CMS CSV template (tall)",
        "names_hospital": "yes", "hospital_name": "Corry Memorial Hospital", "age": 30, "notes": []}
OTHER = dict(GOOD, names_hospital="no", hospital_name="Millcreek Medical Center")


def _fake(monkeypatch, check, review=None):
    calls = []
    monkeypatch.setattr(rh, "check_file", lambda pol, url, h, eins: check)

    def fake_review(pol, h, leads, eins, key=""):
        calls.append(h["ccn"])
        return review or {}
    monkeypatch.setattr(rh, "review", fake_review)
    return calls


def test_a_good_hub_file_is_confirmed_without_crawling(monkeypatch):
    calls = _fake(monkeypatch, GOOD)
    row = ah.audit_one(None, dict(HOSP, txt_check="pass"), [], set())
    assert row["audit"] == ah.CONFIRMED and row["agrees"] == "yes" and calls == []


def test_another_hospitals_file_sends_it_to_the_website_review(monkeypatch):
    # Corry: the Hub lists Millcreek's file; the review finds only an old chargemaster.
    calls = _fake(monkeypatch, OTHER, {"price_file": "https://lecomhealth.com/CHARGEMASTER2022_0209.csv",
                                       "machine_readable": "no: not a CMS template", "file_names_hospital": "",
                                       "auto_verdict": "current website confirmed", "blocked": ""})
    row = ah.audit_one(None, dict(HOSP, txt_check="pass"), [], set())
    assert calls == ["391308"]
    assert row["audit"] == ah.PROBLEM and row["agrees"] == "no"
    assert "Millcreek" in row["detail"] and "CHARGEMASTER2022" in row["detail"]


def test_a_good_file_found_by_the_review_disagrees_with_a_failing_hub(monkeypatch):
    _fake(monkeypatch, OTHER, {"price_file": "https://x/own.csv", "machine_readable": "yes: CMS CSV template (tall)",
                               "file_names_hospital": "yes", "auto_verdict": "better website found", "blocked": ""})
    row = ah.audit_one(None, dict(HOSP, txt_check="fail"), [], set())
    assert row["audit"] == ah.FOUND_OTHER and row["agrees"] == "no" and row["file_checked"] == "https://x/own.csv"


def test_stale_unclear_and_refused_files_are_problems_or_unknown(monkeypatch):
    assert "days ago" in ah.file_problem(dict(GOOD, age=900, last_updated_on="2024-01-01"))
    assert "does not clearly name" in ah.file_problem(dict(GOOD, names_hospital=""))
    refused = {"url": "u", "status": 403, "kind": "", "ok": False, "blocked": True, "notes": ["refused (HTTP 403)"]}
    calls = _fake(monkeypatch, refused)
    row = ah.audit_one(None, dict(HOSP, txt_check="pass"), [], set())
    assert row["audit"] == ah.BLOCKED and row["agrees"] == "" and calls == []


def test_no_hub_file_and_nothing_found(monkeypatch):
    _fake(monkeypatch, GOOD, {"price_file": "", "machine_readable": "not checked", "auto_verdict": "needs a person",
                              "blocked": ""})
    row = ah.audit_one(None, dict(HOSP, mrf_url="", txt_check="unknown"), [], set())
    assert row["audit"] == ah.NO_FILE and row["agrees"] == "yes"


def test_exempt_hospitals_are_not_crawled(monkeypatch):
    calls = _fake(monkeypatch, GOOD)
    row = ah.audit_one(None, dict(HOSP, hpt_exempt="True", exempt_note="exempt: federal (VA)"), [], set())
    assert row["audit"] == ah.EXEMPT and calls == []


def test_a_stopped_run_keeps_what_finished_and_resumes(monkeypatch, tmp_path):
    cat = tmp_path / "catalog.csv"
    cols = list(HOSP) + ["address", "pos_name"]
    with cat.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for c in ("000001", "000002", "000003"):
            w.writerow(dict(HOSP, ccn=c, txt_check="pass"))
    monkeypatch.setattr(rh, "CATALOG", cat)
    monkeypatch.setattr(rh, "REVIEW_DIR", tmp_path)
    monkeypatch.setattr(rh, "load_leads", lambda: {})
    monkeypatch.setattr(rh, "load_eins", lambda: {})
    monkeypatch.setattr(rh, "listen_for_stop", lambda *a, **k: None)
    _fake(monkeypatch, GOOD)
    ah.main(["--limit", "2", "--workers", "1"])
    assert ah.done_ccns(tmp_path / "audit.csv") == {"000001", "000002"}
    ah.main(["--workers", "1"])
    assert ah.done_ccns(tmp_path / "audit.csv") == {"000001", "000002", "000003"}
    text = (tmp_path / "audit-summary.md").read_text()
    assert "3 hospitals checked" in text and "Agrees with the Hub: 3" in text


def test_an_unreachable_hub_file_is_couldnt_check_not_a_problem(monkeypatch):
    # Alaska: apps.para-hcfs.com fails TLS verification from Python; that says nothing about the file.
    err = {"url": "u", "status": "", "kind": "", "ok": False, "notes": [
        "SSLError: HTTPSConnectionPool(host='apps.para-hcfs.com', port=443): Max retries exceeded with url: /PTT"]}
    calls = _fake(monkeypatch, err)
    row = ah.audit_one(None, dict(HOSP, txt_check="pass"), [], set())
    assert row["audit"] == ah.BLOCKED and row["agrees"] == "" and calls == []
    assert row["detail"] == "couldn't check: TLS certificate error (apps.para-hcfs.com)"


def test_redo_with_a_limit_keeps_the_other_results(monkeypatch, tmp_path):
    cat = tmp_path / "catalog.csv"
    with cat.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(HOSP) + ["address"], extrasaction="ignore")
        w.writeheader()
        for c in ("000001", "000002", "000003"):
            w.writerow(dict(HOSP, ccn=c, txt_check="pass"))
    for k, v in (("CATALOG", cat), ("REVIEW_DIR", tmp_path), ("load_leads", lambda: {}), ("load_eins", lambda: {}),
                 ("listen_for_stop", lambda *a, **k: None)):
        monkeypatch.setattr(rh, k, v)
    _fake(monkeypatch, GOOD)
    ah.main(["--workers", "1"])
    ah.main(["--redo", "--limit", "1", "--workers", "1"])
    assert ah.done_ccns(tmp_path / "audit.csv") == {"000001", "000002", "000003"}


def test_an_old_file_is_out_of_date_and_the_same_old_file_is_not_a_different_one(monkeypatch):
    # Atmore: the Hub's file is from 2025-04-01 and the website links that same file.
    old = dict(GOOD, age=616, last_updated_on="2025-04-01")
    _fake(monkeypatch, old, {"price_file": HOSP["mrf_url"].replace("https://", "http://www."),
                             "machine_readable": "yes: CMS CSV template (tall)", "file_names_hospital": "yes",
                             "file_age_days": "616", "auto_verdict": "current website confirmed", "blocked": ""})
    row = ah.audit_one(None, dict(HOSP, txt_check="pass"), [], set())
    assert row["audit"] == ah.OUT_OF_DATE and row["agrees"] == "yes" and "no newer file" in row["detail"]


def test_a_newer_file_on_the_website_is_found(monkeypatch):
    old = dict(GOOD, age=744, last_updated_on="11/24/2024")
    _fake(monkeypatch, old, {"price_file": "https://x/2026.csv", "machine_readable": "yes: CMS CSV template (tall)",
                             "file_names_hospital": "yes", "file_age_days": "40", "blocked": ""})
    assert ah.audit_one(None, dict(HOSP, txt_check="pass"), [], set())["audit"] == ah.FOUND_OTHER


def test_kinds_group_alike_problems():
    assert ah.kind("readable, but names another hospital: BAPTIST; the website review found x") == \
        "readable, but names another hospital"
    assert ah.kind("readable, but last updated 616 days ago (2025-04-01)") == "readable, but last updated over a year ago"
    assert ah.kind("couldn't check: TLS certificate error (apps.para-hcfs.com)") == "couldn't check: TLS certificate error"
    assert ah.kind("the Hub lists no price file; website refused the crawler: x.org 403") == \
        "no file on the Hub, website refused the crawler"
    assert ah.kind("no: CSV, too short to read; name does not follow") == "no: CSV, too short to read"


class _Pol:
    """Serves one file by byte ranges, like a server that honours Range."""

    def __init__(self, data: bytes):
        self.data, self.asked = data, []

    def show(self, *a, **k):
        pass

    def first_bytes(self, url, n=rh.SAMPLE_BYTES):
        return self.range(url, f"bytes=0-{n - 1}", n)

    def range(self, url, rng, cap):
        self.asked.append(rng)
        a, b = rng.split("=")[1].split("-")
        part = self.data[-int(b):] if a == "" else self.data[int(a):int(b) + 1]
        return 206, {"Content-Type": "text/plain", "Content-Range": f"bytes 0-0/{len(self.data)}"}, part[:cap]


H = dict(HOSP, name="Princeton Baptist Medical Center", city="Birmingham", zip="35211")


def test_a_wide_csv_whose_first_line_is_over_64_kb_is_read_further():
    head = "hospital_name,last_updated_on,version,location_name,hospital_address," + \
        ",".join(f"payer_{i}" for i in range(12000)) + "\n"
    vals = "Princeton Baptist Medical Center,2026-06-01,3.0.0,Princeton Baptist Medical Center,701 Princeton Ave SW Birmingham AL 35211\n"
    data = (head + vals + "description,code|1,code|1|type,setting,standard_charge|gross\nx,1,CPT,both,10\n").encode()
    assert len(head) > rh.SAMPLE_BYTES
    pol = _Pol(data)
    f = rh.check_file(pol, "https://x/f.csv", H, set())
    assert len(pol.asked) == 2 and f["names_hospital"] == "yes" and "too short" not in f["template"]


def test_a_csv_with_a_line_over_1_mb_is_couldnt_check_not_no():
    pol = _Pol(("a," * 700_000 + "\n").encode())
    f = rh.check_file(pol, "https://x/f.csv", H, set())
    assert rh.file_verdict(f).startswith("couldn't check: the first lines are longer than 1 MB")


def test_json_with_the_hospital_details_at_the_end():
    charges = '{"standard_charge_information": [' + ",".join('{"description": "x"}' for _ in range(8000)) + "],"
    tail = ('"hospital_name": "Princeton Baptist Medical Center", "last_updated_on": "2026-06-01", '
            '"version": "3.0.0", "hospital_address": ["701 Princeton Ave SW Birmingham AL 35211"]}')
    pol = _Pol((charges + tail).encode())
    f = rh.check_file(pol, "https://x/f.json", H, set())
    assert f["template"] == "CMS JSON template" and f["names_hospital"] == "yes"
    assert "the hospital's details are at the end of the JSON file" in f["notes"]


def test_json_with_a_byte_order_mark_is_json():
    # Baptist Health Brookwood: the file starts with a UTF-8 BOM, then {"hospital_name": ...} on one 35 MB line.
    data = ('﻿{"hospital_name":"Princeton Baptist Medical Center","last_updated_on":"2026-04-01",'
            '"version":"3.0.0","hospital_address":["701 Princeton Ave SW, Birmingham, AL 35211"],'
            '"standard_charge_information":[' + ",".join('{"description":"x"}' for _ in range(9000)) + "]}").encode()
    f = rh.check_file(_Pol(data), "https://x/f.json", H, set())
    assert f["kind"] == "json" and rh.file_verdict(f).startswith("yes") and f["names_hospital"] == "yes"


def test_the_end_of_a_json_file_is_asked_for_by_its_size():
    charges = '{"standard_charge_information": [' + ",".join('{"description": "x"}' for _ in range(8000)) + "],"
    pol = _Pol((charges + '"hospital_name": "Princeton Baptist Medical Center", "last_updated_on": "2026-06-01", '
                '"version": "3.0.0"}').encode())
    rh.check_file(pol, "https://x/f.json", H, set())
    assert pol.asked[-1] != f"bytes=-{rh.SAMPLE_BYTES}" and pol.asked[-1].endswith(f"-{len(pol.data) - 1}")


def test_json_on_a_server_that_ignores_ranges_is_couldnt_check():
    class NoRanges(_Pol):
        def range(self, url, rng, cap):
            self.asked.append(rng)
            return 200, {"Content-Type": "application/json"}, self.data[:cap]
    charges = '{"standard_charge_information": [' + ",".join('{"description": "x"}' for _ in range(8000)) + "],"
    f = rh.check_file(NoRanges((charges + '"hospital_name": "X"}').encode()), "https://x/f.json", H, set())
    assert rh.file_verdict(f).startswith("couldn't check: the end of the JSON file")


def test_spot_check_samples_each_finding_once_and_scores_answers(tmp_path):
    sc = ah.spot_check
    rows = []
    for i in range(30):
        rows.append(dict(HOSP, ccn=f"1{i:05}", hub_status="fail", audit="found a different file", agrees="no",
                         detail="the Hub lists no price file; the website review found x", file_checked="https://x/f.csv",
                         price_page="", website_found="", hub_website="h.org"))
    for i in range(5):
        rows.append(dict(rows[0], ccn=f"2{i:05}", hub_status="pass", audit="confirmed", agrees="yes", detail="ok"))
    items = sc.sample(rows, per=10, seed=3)
    assert [it["bucket"] for it in items].count("not-pass-but-found") == 10
    assert [it["bucket"] for it in items].count("confirmed") == 5
    assert len({it["ccn"] for it in items}) == len(items)          # one finding per hospital
    audit = tmp_path / "audit.csv"
    with audit.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    page, lst, items = sc.run(audit, 10, 3)
    text = page.read_text(encoding="utf-8")
    assert "Audit spot check" in text and items[0]["ccn"] in text and "</script>" in text
    ans = tmp_path / "answers.csv"
    ans.write_text("bucket,ccn,name,state,audit,answer,note\n"
                   "not-pass-but-found,100001,A,AL,found a different file,right,\n"
                   "not-pass-but-found,100002,B,AL,found a different file,wrong,another hospital's file\n"
                   "confirmed,200001,C,AL,confirmed,right,\n")
    out = sc.score(ans)
    assert "| Hub doesn't pass, audit found a readable file | 1 of 2 | 1 | 0 | 0 |" in out
    assert "another hospital's file" in out


def test_redo_only_one_outcome(monkeypatch, tmp_path):
    cat = tmp_path / "catalog.csv"
    with cat.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(HOSP) + ["address"], extrasaction="ignore")
        w.writeheader()
        for c in ("000001", "000002"):
            w.writerow(dict(HOSP, ccn=c, txt_check="pass"))
    for k, v in (("CATALOG", cat), ("REVIEW_DIR", tmp_path), ("load_leads", lambda: {}), ("load_eins", lambda: {}),
                 ("listen_for_stop", lambda *a, **k: None)):
        monkeypatch.setattr(rh, k, v)
    _fake(monkeypatch, dict(GOOD, age=500, last_updated_on="2025-08-01"),
          {"price_file": "", "machine_readable": "not checked", "auto_verdict": "", "blocked": ""})
    ah.main(["--workers", "1", "--ccn", "000001"])
    _fake(monkeypatch, GOOD)
    ah.main(["--workers", "1", "--ccn", "000002"])
    calls = _fake(monkeypatch, GOOD)
    monkeypatch.setattr(rh, "check_file", lambda pol, url, h, eins: (calls.append(h["ccn"]), GOOD)[1])
    ah.main(["--workers", "1", "--outcome", "out of date"])
    assert calls == ["000001"]
    rows = {r["ccn"]: r["audit"] for r in csv.DictReader((tmp_path / "audit.csv").open())}
    assert rows == {"000001": ah.CONFIRMED, "000002": ah.CONFIRMED}


def test_still_current_sorts_findings_by_what_the_hub_says_now():
    base = dict(name="H", state="AL", hub_website="h.org", detail="", file_checked="https://h.org/new.csv")
    rows = [
        dict(base, ccn="010001", hub_status="fail", hub_file="", audit="found a different file", agrees="no"),
        dict(base, ccn="010002", hub_status="fail", hub_file="", audit="found a different file", agrees="no"),
        dict(base, ccn="010003", hub_status="unknown", hub_file="https://h.org/x.csv", audit="confirmed", agrees="no"),
        dict(base, ccn="010004", hub_status="pass", hub_file="https://h.org/p.csv", audit="file has a problem", agrees="no"),
        dict(base, ccn="010005", hub_status="pass", hub_file="https://h.org/c.csv", audit="confirmed", agrees="yes"),
    ]
    now = {
        "010001": dict(txt_check="fail", mrf_url="", hpt_txt_domain="h.org"),                       # unchanged
        "010002": dict(txt_check="pass", mrf_url="https://www.h.org/new.csv", hpt_txt_domain="h.org"),
        "010003": dict(txt_check="pass", mrf_url="https://h.org/x.csv", hpt_txt_domain="h.org"),
        "010004": dict(txt_check="pass", mrf_url="https://h.org/p2.csv", hpt_txt_domain="h.org"),
    }
    res = {r["ccn"]: r["result"] for r in ah.still_current(rows, now, {"010001": ["a1b2c3d fix: 010001 website"]})}
    assert res == {"010001": "touched upstream, same result: check",
                   "010002": "fixed upstream: the Hub now lists the file the audit found",
                   "010003": "fixed upstream: the Hub's status now matches the audit",
                   "010004": "changed upstream: audit again"}


def test_website_check_lists_only_changes_and_feeds_apply_review(tmp_path):
    from scripts import apply_review as ar
    wc = ah.website_check
    rows = [dict(ccn="250042", name="Northwest Mississippi Regional Medical Center", city="Clarksdale", state="MS",
                 hub_status="unknown", hub_website="deltahealthsystem.org", website_found="https://www.nwmrmc.org/",
                 audit="found a different file", website_verdict="better website found", detail="d", price_page="",
                 file_checked="https://www.nwmrmc.org/f/640_nwmrmc_standardcharges.csv",
                 file_hospital_name="Northwest Mississippi Regional Medical Center", file_address="1970 Hospital Drive"),
            dict(ccn="010001", name="Same", city="X", state="AL", hub_status="pass", hub_website="same.org",
                 website_found="https://www.same.org", audit="found a different file", website_verdict="", detail="",
                 price_page="", file_checked="", file_hospital_name="", file_address="")]
    items = wc.candidates(rows)
    assert [i["ccn"] for i in items] == ["250042"] and items[0]["new_website"] == "nwmrmc.org"
    assert "names Northwest Mississippi Regional Medical Center at 1970 Hospital Drive" in items[0]["hint"]
    dom = tmp_path / "domains.csv"
    dom.write_bytes(b"ccn,domains,source,note\r\n250042,deltahealthsystem.org,rule,x\r\n")
    changes, problems = ar.apply([dict(ccn="250042", website_decision="suggested", website="nwmrmc.org",
                                       notes="its cms-hpt.txt lists the hospital", reviewed_on="2026-12-09")],
                                 domains_path=dom, checks_path=tmp_path / "checks.csv")
    assert changes == ["250042: deltahealthsystem.org -> nwmrmc.org"] and not problems
    assert dom.read_bytes().endswith(
        b'250042,nwmrmc.org,manual,its cms-hpt.txt lists the hospital (checked 2026-12-09)\r\n')


def test_website_check_can_keep_only_hospitals_checked_in_the_spot_check(tmp_path):
    wc = ah.website_check
    base = dict(city="X", state="MS", hub_status="unknown", hub_website="other.org", audit="found a different file",
                website_verdict="better website found", detail="", price_page="", file_checked="",
                file_hospital_name="", file_address="")
    audit = tmp_path / "audit.csv"
    rows = [dict(base, ccn="250042", name="A", website_found="a.org"), dict(base, ccn="250043", name="B", website_found="b.org")]
    with audit.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    ans = tmp_path / "answers.csv"
    ans.write_text("bucket,ccn,name,state,audit,answer,note\nlink-should-change,250042,A,MS,x,right,its cms-hpt.txt lists A\n"
                   "link-should-change,250043,B,MS,x,wrong,\n")
    page, items = wc.run(audit, ans)
    assert [i["ccn"] for i in items] == ["250042"] and items[0]["hint"] == "its cms-hpt.txt lists A"


def test_live_compare_lists_where_the_site_and_the_audit_differ():
    base = dict(state="AK", detail="d", checked_at="2026-12-08T00:00:00+00:00", file_checked="", hub_file="f",
                file_hospital_name="", file_last_updated_on="")
    rows = [dict(base, ccn="020017", name="Alaska Regional Hospital", audit="confirmed"),
            dict(base, ccn="021314", name="Searhc", audit="confirmed"),
            dict(base, ccn="020001", name="Providence", audit="confirmed"),
            dict(base, ccn="030037", name="Tempe", state="AZ", audit="file has a problem"),
            dict(base, ccn="020026", name="ANMC", audit="couldn't check")]
    live = {"020017": dict(txt_check="blocked", txt_check_reason="blocks automated requests (HTTP 429)"),
            "021314": dict(txt_check="unknown"), "020001": dict(txt_check="pass"),
            "030037": dict(txt_check="pass"), "020026": dict(txt_check="pass")}
    found = ah.live_compare(rows, live)
    assert [(x["ccn"], x["finding"]) for x in found] == [
        ("020017", "site says Not machine readable; a readable file names the hospital"),
        ("021314", "site says Not machine readable; a readable file names the hospital"),
        ("030037", "site says Compliant; no good file found")]
    assert found[0]["see_on_site"] == "https://moqri-lab.org/hospitals/?q=020017"
    text = ah.live_report(found, "upstream/prod")
    assert "| AK | 2 | 0 | 2 |" in text and "[Alaska Regional Hospital](https://moqri-lab.org/hospitals/?q=020017)" in text


def test_hand_checks_collects_the_three_stages_with_their_notes():
    from scripts import hand_checks as hc
    audit = {"250042": dict(name="Northwest Mississippi", state="MS", audit="found a different file", detail="d")}
    assisted = [dict(ccn="250042", name="Northwest Mississippi", website_decision="suggested", website="nwmrmc.org",
                     file_check="yes", notes="footer link", reviewer="j", reviewed_on="2026-12-05",
                     path='[{"kind": "footer", "text": "Price Transparency"}]')]
    checks = [dict(ccn="250042", name="x", website_decision="suggested", website="nwmrmc.org", notes="", reviewer="j",
                   reviewed_on="2026-12-05"),
              dict(ccn="451301", name="Reagan", website_decision="other", website="r.com", notes="menu", reviewer="j",
                   reviewed_on="2026-12-05")]
    spot = [dict(bucket="out-of-date", ccn="10126", name="Troy", answer="wrong", note="newer file on price page")]
    sites = [dict(ccn="033049", name="Banner", website_decision="suggested", website="banner-rehabhospitals.com",
                  notes="its cms-hpt.txt lists it", reviewer="j", reviewed_on="2026-12-09")]
    rows = hc.collect(assisted, checks, spot, sites, audit, spot_date="2026-12-09")
    got = [(r["stage"], r["ccn"], r["result"]) for r in rows]
    assert ("1 review window", "250042", "website: confirmed the proposed website; file: yes") in got
    assert ("1 review window", "451301", "website: confirmed another website; file: -") in got
    assert ("2 spot check", "010126", "audit wrong") in got and ("3 website check", "033049", "confirmed the proposed website") in got
    assert len(rows) == 4
    first = next(r for r in rows if r["ccn"] == "250042")
    assert first["path"] == "Price Transparency" and first["audit_result"] == "found a different file"
    assert next(r for r in rows if r["ccn"] == "010126")["note"] == "newer file on price page"


def test_hand_check_notes_keep_only_the_reviewers_words():
    from scripts import hand_checks as hc
    assert hc.split_note("shared health-system website") == ("", "yes", "")
    assert hc.split_note("shared health-system website; Price Transparency in footer") == ("Price Transparency in footer", "yes", "")
    assert hc.split_note("Machine says couldn't check: refused (HTTP 403) Â· open it in a browser") == \
        ("", "", "couldn't check: refused (HTTP 403) · open it in a browser")


def test_each_hospital_is_timed_with_its_requests_per_site(monkeypatch):
    pol = rh.Polite(pause=0)

    def fake_check(p, url, h, eins):
        for host in ("a.org", "a.org", "b.org"):
            p._wait(host)
        return GOOD
    monkeypatch.setattr(rh, "check_file", fake_check)
    row = ah.audit_one(pol, dict(HOSP, txt_check="pass"), [], set())
    assert row["audit"] == ah.CONFIRMED
    assert row["requests"] == 3 and row["sites_contacted"] == 2 and row["most_requests_one_site"] == 2
    assert float(row["seconds"]) >= 0 and row["file_seconds"] != ""
    text = ah.timing([dict(row), dict(row, seconds="12.0")], 1.0)
    assert "spaced at least 1 s apart" in text and "longest 12.0 s" in text
    assert "No timing yet" in ah.timing([{"seconds": ""}], 1.0)


def test_apply_review_keeps_mixed_line_endings_and_adds_no_blank_line(tmp_path):
    # The upstream registry is mostly CRLF, with newer rows (e.g. #71's) in LF at the end.
    from scripts import apply_review as ar
    dom = tmp_path / "domains.csv"
    dom.write_bytes(b"ccn,domains,source,note\r\n033049,bannerhealth.com banner-rehabhospitals.com,llm,x\r\n"
                    b"010001,a.org,llm,y\r\n161364,jchc.org,manual,\"z\"\n251326,myforrest.org,manual,\"w\"\n")
    ar.apply([dict(ccn="033049", website_decision="suggested", website="banner-rehabhospitals.com", notes="n",
                   reviewed_on="2026-12-09"),
              dict(ccn="450389", website_decision="suggested", website="uthealtheasttexas.com", notes="m",
                   reviewed_on="2026-12-09")], domains_path=dom, checks_path=tmp_path / "c.csv")
    assert dom.read_bytes() == (b"ccn,domains,source,note\r\n033049,banner-rehabhospitals.com,manual,n (checked 2026-12-09)\r\n"
                                b"010001,a.org,llm,y\r\n161364,jchc.org,manual,\"z\"\n251326,myforrest.org,manual,\"w\"\n"
                                b"450389,uthealtheasttexas.com,manual,m (checked 2026-12-09)\r\n")


def test_possibly_exempt_hospitals_are_left_out_like_on_the_site():
    assert ah.is_exempt({"hpt_exempt": "False", "exempt_note": "possibly exempt: state psychiatric hospital"})
    assert ah.is_exempt({"hpt_exempt": "True", "exempt_note": "exempt: federal (VA)"})
    assert not ah.is_exempt({"hpt_exempt": "False", "exempt_note": ""})


def test_audit_stats_groups_times_by_kind_and_finds_outliers():
    from scripts import audit_stats as ast
    rows = [dict(seconds=str(s), hub_status="pass", hub_reason="", audit="confirmed", agrees="yes",
                 detail="the Hub's file is readable and names this hospital", file_verdict="yes: CMS CSV template (tall)",
                 website_verdict="", requests=str(r), sites_contacted="1", most_requests_one_site="2")
            for s, r in ((3, 2), (4, 2), (5, 3), (6, 3), (5, 2), (400, 60))]
    rows[5].update(hub_reason="alaskaregional.com blocks automated requests (HTTP 429)", audit="couldn't check")
    t = ast.timed(rows + [dict(seconds="")])
    assert len(t) == 6
    cats = ast.by_category(t)
    c = {(x["column"], x["category"]): x for x in cats}
    assert c[("audit", "confirmed")]["hospitals"] == 5 and c[("audit", "confirmed")]["mean_seconds"] == 4.6
    conf = c[("audit", "confirmed")]
    assert (conf["min_seconds"], conf["q1_seconds"], conf["median_seconds"], conf["q3_seconds"], conf["max_seconds"]) == \
        (3.0, 4.0, 5.0, 5.0, 6.0)
    assert ast.five([7.0]) == (7.0, 7.0, 7.0, 7.0, 7.0)
    assert ("hub_reason", "<site> blocks automated requests (HTTP 429)") in c
    assert ("requests", "51+") in c and ("requests", "2") in c
    cut, slow = ast.outliers(t)
    assert [r["_s"] for r in slow] == [400.0]


def test_audit_stats_keeps_the_file_format_in_its_category():
    from scripts import audit_stats as ast
    assert ast.kind_of_text("file_verdict", "yes: CMS CSV template (tall)") == "yes: CMS CSV template (tall)"
    assert ast.kind_of_text("file_verdict", "readable, but names another hospital: Freeman West") == \
        "readable, but names another hospital"


def test_outlier_rerun_goes_to_its_own_file_and_is_compared(monkeypatch, tmp_path):
    from scripts import audit_stats as ast
    m = ast.ah        # the audit module audit_stats itself uses
    real = tmp_path / "audit.csv"
    real.write_text("ccn,name\n000001,Kept\n")
    monkeypatch.setattr(m, "audit_path", lambda: real)

    def fake_main(argv):
        p = m.audit_path()
        assert p == tmp_path / "runs" / "after-cap" / "audit.csv" and argv == ["--ccn", "000001"]
        p.write_text("ccn,name,seconds,requests,audit\n000001,A,12.0,4,confirmed\n")
    monkeypatch.setattr(m, "main", fake_main)
    slow = [dict(ccn="000001", name="A", state="AL", seconds="300.0", requests="40", audit="couldn't check")]
    monkeypatch.setattr(m.rh, "REVIEW_DIR", tmp_path)
    new_path = ast.rerun(slow, "after-cap")
    assert m.audit_path() == real and real.read_text() == "ccn,name\n000001,Kept\n"
    out = tmp_path / "cmp.csv"
    assert ast.compare(slow, new_path, out) == 1
    row = next(csv.DictReader(out.open(encoding="utf-8-sig")))
    assert (row["old_seconds"], row["new_seconds"], row["seconds_change"], row["result_changed"]) == ("300.0", "12.0", "-288.0", "yes")


def test_price_files_give_their_type_2_npis():
    csv_body = ("hospital_name,last_updated_on,version,hospital_address,license_number|TX,type_2_npi,attestation\n"
                "Driscoll Children's Hospital,2026-03-31,3.0.0,3533 S Alameda St,000488,1548286172|1234567893,TRUE\n"
                "description,code|1,standard_charge|gross\nx,1,10\n").encode()
    assert rh.template("csv", csv_body)["npis"] == "1548286172 1234567893"
    js = b'{"hospital_name":"Medical City Frisco","last_updated_on":"2026-09-01","version":"3.0.0","type_2_npi":["1013974331"]}'
    assert rh.template("json", js)["npis"] == "1013974331"


def test_npi_check_judges_registry_records():
    from scripts import npi_check as nc
    h = dict(ccn="250042", name="Northwest Mississippi Regional Medical Center", city="Clarksdale", state="MS", zip="38614")
    rec = {"enumeration_type": "NPI-2", "basic": {"organization_name": "NORTHWEST MISSISSIPPI REGIONAL MEDICAL CENTER",
                                                  "status": "A"},
           "addresses": [{"address_purpose": "LOCATION", "address_1": "1970 HOSPITAL DR", "city": "CLARKSDALE",
                          "state": "MS", "postal_code": "386147202"}],
           "taxonomies": [{"desc": "General Acute Care Hospital", "primary": True}]}
    assert nc.judge(h, "1234567893", rec)["verdict"] == "matches"
    other = dict(rec, addresses=[dict(rec["addresses"][0], state="AR", postal_code="72601")])
    assert nc.judge(h, "1", other)["verdict"] == "registered in another state"
    assert nc.judge(h, "1", dict(rec, enumeration_type="NPI-1"))["verdict"].startswith("an individual's")
    assert nc.judge(h, "1", {})["verdict"] == "not in the registry"
    assert nc.judge(h, "1", None)["verdict"].startswith("couldn't check")
    cache, calls = {}, []
    fetch = lambda url: (calls.append(url), '{"result_count":1,"results":[{"number":1}]}')[1]  # noqa: E731
    assert nc.lookup("1234567893", cache, fetch)["enumeration_type"] == ""          # slimmed on the way in
    nc.lookup("1234567893", cache, fetch)
    assert len(calls) == 1 and calls[0].endswith("number=1234567893")
    assert nc.npis_of({"npi": "111 222", "file_npis": "222 333"}) == [
        ("111", "Hub"), ("222", "Hub and price file"), ("333", "price file")]


def test_a_slow_hospital_is_left_as_a_deferred_placeholder(monkeypatch):
    pol = rh.Polite(pause=0)

    def slow_check(p, url, h, eins):
        import time as t
        p._wait("a.org")
        t.sleep(0.3)
        p._wait("a.org")        # over the budget by now
        return GOOD
    monkeypatch.setattr(rh, "check_file", slow_check)
    row = ah.audit_one(pol, dict(HOSP, txt_check="pass"), [], set(), time_limit=0.1)
    assert row["audit"] == ah.DEFERRED and row["agrees"] == "" and "--deferred" in row["detail"]
    assert row["requests"] == 1 and float(row["seconds"]) >= 0.3
    assert rh._current.deadline is None
    row = ah.audit_one(pol, dict(HOSP, txt_check="pass"), [], set(), time_limit=0)
    assert row["audit"] == ah.CONFIRMED


def test_waiting_for_a_busy_site_does_not_count_against_the_budget(monkeypatch):
    pol = rh.Polite(pause=0.3)

    def check(p, url, h, eins):
        for _ in range(3):
            p._wait("busy.org")     # 0.6 s of polite waiting in all
        return GOOD
    monkeypatch.setattr(rh, "check_file", check)
    row = ah.audit_one(pol, dict(HOSP, txt_check="pass"), [], set(), time_limit=0.2)
    assert row["audit"] == ah.CONFIRMED


def test_npi_merge_summarises_npis_and_flags_differing_names():
    from scripts import npi_merge as nm
    npi_rows = [
        dict(ccn="020017", npi="1952348047", in_registry="yes", verdict="matches", name_score="0.95", legal_name_score="0.3"),
        dict(ccn="250042", npi="1", in_registry="yes", verdict="partly matches: same ZIP, different name",
             name_score="0.5", legal_name_score="0.5"),
        dict(ccn="250042", npi="2", in_registry="no", verdict="not in the registry"),
    ]
    s = nm.summarise(npi_rows)
    assert s["020017"]["npi_other_name_only"] == "yes" and s["020017"]["npi_verdict"] == "matches"
    assert s["250042"]["npi_verdict"].startswith("partly") and s["250042"]["npi_count"] == 2
    audit = [dict(ccn="020017", name="Alaska Regional Hospital", city="Anchorage", audit="confirmed", seconds="3.0",
                  file_hospital_name="Alaska Regional Hospital"),
             dict(ccn="250042", name="Northwest Mississippi Regional Medical Center", city="Clarksdale",
                  audit="found a different file", seconds="40.0", file_hospital_name="Delta Health System")]
    rows = nm.merge(audit, s)
    assert [r["name_differs"] for r in rows] == ["no", "yes"]          # from the NPI Registry
    assert [r["file_name_differs"] for r in rows] == ["no", "yes"]     # from the price file, kept apart
    text = nm.report(rows * 3)
    assert "Audit result by NPI verdict" in text and "names differ" in text


def test_npi_merge_adds_the_other_reasons():
    from scripts import npi_merge as nm
    assert nm.site("https://resources.selectmedical.com/f.csv") == "selectmedical.com"
    audit = [dict(ccn=c, name="H", city="X", audit="confirmed", seconds="3", website_found="", hub_website=w,
                  file_checked=f, hub_file="", file_hospital_name=n)
             for c, w, f, n in (("1", "encompasshealth.com", "https://encompasshealth.com/a.csv", "A"),
                                ("2", "encompasshealth.com", "https://pt.panaceainc.com/b", "B | C | D"),
                                ("3", "own.org", "https://own.org/c.csv", "H"))]
    rows = nm.merge(audit, {}, {"1": {"system": "Encompass"}, "2": {"system": "Encompass"}, "3": {"system": ""}})
    got = [(r["shared_website"], r["hospitals_on_website"], r["file_on_other_site"], r["file_lists_several"]) for r in rows]
    assert got == [("yes", 2, "no", "no"), ("yes", 2, "yes", "yes"), ("no", 1, "no", "no")]
    assert rows[0]["system"] == "Encompass"


def test_a_named_run_keeps_its_own_files_and_runs_compare(monkeypatch, tmp_path):
    cat = tmp_path / "catalog.csv"
    with cat.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(HOSP) + ["address"], extrasaction="ignore")
        w.writeheader()
        for c in ("000001", "000002"):
            w.writerow(dict(HOSP, ccn=c, txt_check="pass"))
    for k, v in (("CATALOG", cat), ("REVIEW_DIR", tmp_path), ("load_leads", lambda: {}), ("load_eins", lambda: {}),
                 ("listen_for_stop", lambda *a, **k: None)):
        monkeypatch.setattr(rh, k, v)
    _fake(monkeypatch, GOOD)
    ah.main(["--workers", "1"])
    ah.main(["--workers", "1", "--run", "w16"])
    log = list(csv.DictReader((tmp_path / "run-log.csv").open(encoding="utf-8")))
    assert [(r["tool"], r["run"], r["hospitals"], r["finished_ok"]) for r in log] == [
        ("audit", "main", "2", "yes"), ("audit", "w16", "2", "yes")]
    assert log[0]["wall_time"].count(":") == 2 and log[0]["workers"] == "1"
    assert (tmp_path / "audit.csv").exists() and (tmp_path / "runs" / "w16" / "audit.csv").exists()
    assert (tmp_path / "runs" / "w16" / "audit-summary.md").exists()
    assert ah.audit_path() == tmp_path / "runs" / "w16" / "audit.csv"
    ah.main(["--summary"])                       # without --run, back to the main file
    assert ah.audit_path() == tmp_path / "audit.csv"
    from scripts import compare_runs as cr
    monkeypatch.setattr(cr.ah, "RUN_DIR", None)
    monkeypatch.setattr(cr.ah.rh, "REVIEW_DIR", tmp_path)
    rows = cr.compare(cr.read(tmp_path / "audit.csv"), cr.read(tmp_path / "runs" / "w16" / "audit.csv"), "main", "w16")
    assert [r["result_changed"] for r in rows] == ["no", "no"] and "seconds_w16" in rows[0]


class _DripSession:
    """A server that keeps sending a few bytes forever (each chunk in time, so no read timeout fires)."""

    def __init__(self, fail=False):
        self.fail, self.calls = fail, 0

    def get(self, url, **kw):
        self.calls += 1
        if self.fail:
            import requests
            raise requests.ConnectTimeout("timed out")
        sess = self

        class R:
            status_code, url, headers = 200, "u", {}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def iter_content(self, chunk_size):
                import time as t
                while True:
                    t.sleep(0.05)
                    yield b"x"
        return R()


def test_a_server_that_drips_forever_is_cut_off_and_a_dead_site_is_skipped(monkeypatch):
    monkeypatch.setattr(rh, "MAX_REQUEST_SECONDS", 0.3)
    pol = rh.Polite(sess=_DripSession(), pause=0)
    st, hdr, body = pol.range("https://slow.org/f.csv", "bytes=0-99", 100)
    assert st is None and "too slow" in hdr["error"]
    f = pol.page("https://slow.org/", robots=False)
    assert f.status is None and "too slow" in f.error
    assert "skipped" in pol.range("https://slow.org/f.csv", "bytes=0-99", 100)[1]["error"]   # dead after 2
    dead = rh.Polite(sess=_DripSession(fail=True), pause=0)
    for _ in range(4):
        dead.page("https://gone.org/", robots=False)
    assert dead.sess.calls == 2


def test_each_slow_hospital_says_where_its_time_went(monkeypatch):
    monkeypatch.setattr(rh, "MAX_REQUEST_SECONDS", 0.3)
    pol = rh.Polite(sess=_DripSession(), pause=0)
    monkeypatch.setattr(ah, "time_note", ah.time_note)

    def check(p, url, h, eins):
        p.range("https://lomalinda.example/f.csv", "bytes=0-99", 100)
        return GOOD
    monkeypatch.setattr(rh, "check_file", check)
    row = ah.audit_one(pol, dict(HOSP, txt_check="pass"), [], set())
    assert row["cut_off"] == 1 and row["slowest_request_site"] == "lomalinda.example"
    assert float(row["slowest_request_seconds"]) >= 0.3
    stats = {"requests": 10, "by_host": {"a": 10}, "waited": 1.0, "cut_off": 1, "slowest": 45, "slowest_site": "x.org"}
    assert "kept sending very slowly" in ah.time_note(stats, 60)
    assert "didn't answer" in ah.time_note({**stats, "cut_off": 0, "timeout": 3}, 60)
    assert "busy site" in ah.time_note({"requests": 5, "by_host": {"a": 5}, "waited": 40.0, "slowest": 2}, 60)
    assert ah.time_note(stats, 5) == ""


def test_unsettled_hospitals_are_flagged_for_the_window_then_for_a_person(monkeypatch, tmp_path):
    import json
    monkeypatch.setattr(rh, "REVIEW_DIR", tmp_path)
    base = dict(name="H", state="AL", detail="d", hub_website="h.org", time_note="")
    rows = [dict(base, ccn="000001", audit="confirmed"), dict(base, ccn="000002", audit="couldn't check"),
            dict(base, ccn="000003", audit="no file found"), dict(base, ccn="000004", audit="file has a problem"),
            dict(base, ccn="000005", audit="deferred"), dict(base, ccn="000006", audit="couldn't check"),
            dict(base, ccn="000007", audit="couldn't check")]
    assert [ah.next_stage(r) for r in rows] == ["", ah.SEMI, ah.SEMI, ah.SEMI, ah.AGAIN, ah.SEMI, ah.SEMI]
    (tmp_path / "skips.jsonl").write_text(json.dumps({"ccn": "000006", "last_page": "https://x"}) + "\n")
    (tmp_path / "assisted-decisions.csv").write_text("ccn,website_decision,file_check\n000007,unsure,\n000003,suggested,yes\n")
    s, m = ah.stage_lists(rows, tmp_path)
    semi = [r["ccn"] for r in csv.DictReader(s.open(encoding="utf-8-sig"))]
    manual = {r["ccn"]: r["window"] for r in csv.DictReader(m.open(encoding="utf-8-sig"))}
    assert semi == ["000002", "000004", "000005"]          # 000003 already done in the window
    assert manual == {"000006": "skipped in the review window", "000007": "saved as unsure in the review window"}


def test_a_server_that_trickles_bytes_is_cut_off_at_the_cap(monkeypatch):
    # Live (2026-12-11): Loma Linda and Summerlin ran ~50 min under --deferred. A server sending a few
    # bytes at a time kept one 64 KB read waiting, and each trickle reset the 30 s read timeout, so
    # the 45 s cap (checked only between chunks) never fired. Now a timer shuts the socket.
    import socket, threading, time
    monkeypatch.setattr(rh, "MAX_REQUEST_SECONDS", 1)

    def serve(s):
        c, _ = s.accept()
        c.recv(4096)
        c.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: text/html\r\nContent-Length: 100000\r\n\r\n")
        try:
            for _ in range(40):
                c.sendall(b"x")
                time.sleep(0.25)
        except OSError:
            pass

    for how in ("page", "range"):
        s = socket.socket()
        s.bind(("127.0.0.1", 0))
        s.listen(1)
        threading.Thread(target=serve, args=(s,), daemon=True).start()
        p = rh.Polite(None, pause=0)
        p.allowed = lambda u: True
        url = f"http://127.0.0.1:{s.getsockname()[1]}/"
        t = time.monotonic()
        err = p.page(url).error if how == "page" else p.range(url, "bytes=0-65535", 65536)[1]["error"]
        assert time.monotonic() - t < 3, how
        assert "too slow" in err, (how, err)


def test_stopping_a_redo_keeps_the_rows_it_had_not_finished(tmp_path):
    # Live (2026-12-11): Ctrl+C during --deferred lost the three deferred rows, because the old rows
    # were dropped when the run started. Now an old row stays until its new one is saved.
    import csv as _csv
    path = tmp_path / "audit.csv"
    s = ah.Saver(path)
    for c, out in (("050327", ah.DEFERRED), ("050778", ah.DEFERRED), ("010001", ah.CONFIRMED)):
        s.add({"ccn": c, "audit": out})
    s = ah.Saver(path, {"050327", "050778"})          # a --deferred run starts ...
    s.add({"ccn": "050327", "audit": ah.BLOCKED})     # ... finishes one, then is stopped
    with path.open(newline="", encoding="utf-8") as f:
        got = {r["ccn"]: r["audit"] for r in _csv.DictReader(f)}
    assert got == {"050327": ah.BLOCKED, "050778": ah.DEFERRED, "010001": ah.CONFIRMED}


def test_whole_run_time_counts_parallel_hospitals_once():
    from scripts import compare_runs as cr
    rows = [{"checked_at": "2026-12-11T10:00:10+00:00", "seconds": "10"},   # 10:00:00-10:00:10
            {"checked_at": "2026-12-11T10:00:08+00:00", "seconds": "6"},    # inside it, in parallel
            {"checked_at": "2026-12-11T12:00:05+00:00", "seconds": "5"},    # after a 2 h break
            {"checked_at": "", "seconds": "3"}]
    assert cr.busy_seconds(rows) == 15


def test_certificate_errors_keep_their_reason_and_a_dead_site_is_tried_again_later(monkeypatch):
    # Live (2026-12-11): apps.para-hcfs.com has a bad certificate. Counting that as 'did not answer'
    # skipped 322 hospitals under the wrong reason; and Elevate, once skipped, stayed skipped all run.
    pol = rh.Polite(sess=None, pause=0)
    for _ in range(3):
        pol._failed("apps.para-hcfs.com", "SSLError: HTTPSConnectionPool(...): Max retries exceeded "
                                          "(Caused by SSLError(SSLCertVerificationError(...)))")
    assert pol._gone("apps.para-hcfs.com") == ""
    pol._failed("rca.elevatepfs.com", "ConnectTimeout: Max retries exceeded")
    pol._failed("rca.elevatepfs.com", "ReadTimeout: timed out")
    msg = pol._gone("rca.elevatepfs.com")
    assert "did not answer 2 times" in msg and "timed out" in msg
    pol._dead["rca.elevatepfs.com"][1] -= rh.DEAD_FOR + 1           # five minutes later
    assert pol._gone("rca.elevatepfs.com") == ""


def test_npi_cache_keeps_no_contact_details(tmp_path, monkeypatch):
    # Live (2026-12-15): the registry's records carry each hospital's authorized official (name, title,
    # phone) and contact e-mails; the cache kept them whole and went into the repo.
    import json
    from scripts import npi_check as nc
    monkeypatch.setattr(nc.rh, "REVIEW_DIR", tmp_path)
    org = {"enumeration_type": "NPI-2", "basic": {"organization_name": "BARTLETT REGIONAL HOSPITAL", "status": "A",
           "authorized_official_first_name": "PAT", "authorized_official_telephone_number": "9075551234"},
           "endpoints": [{"endpoint": "x@example.org"}], "addresses": [{"address_purpose": "LOCATION", "city": "JUNEAU",
           "state": "AK", "postal_code": "998011234", "telephone_number": "9075550000"}],
           "taxonomies": [{"desc": "General Acute Care Hospital", "primary": True, "license": "1"}]}
    person = {"enumeration_type": "NPI-1", "basic": {"first_name": "ANA", "last_name": "DOE", "status": "A"},
              "addresses": [{"address_1": "1 HOME ST"}]}
    (tmp_path / "npi-cache.json").write_text(json.dumps({"1": org, "2": person}))
    c = nc.load_cache()
    nc.save_cache(c)
    text = (tmp_path / "npi-cache.json").read_text()
    for bad in ("PAT", "9075551234", "x@example.org", "9075550000", "ANA", "DOE", "HOME ST"):
        assert bad not in text
    h = dict(ccn="020008", name="Bartlett Regional Hospital", city="Juneau", state="AK", zip="99801")
    assert nc.judge(h, "1", c["1"])["verdict"] == "matches"
    row = nc.judge(h, "2", c["2"])
    assert row["verdict"] == "an individual's NPI, not the hospital's" and row["registry_name"] == ""


def test_window_results_verify_the_audit_and_show_which_stage_settles_each_kind():
    from scripts import verify_stages as vs
    hub = "https://hospitalpricedisclosure.com/download.aspx?pi=MSUeBlEDa5IuGv7pgRxC7A*-*"
    audit = [dict(ccn="330103", name="Olean", state="NY", audit="confirmed", hub_file=hub, detail="ok", requests="1"),
             dict(ccn="310060", name="Warren", state="NJ", audit="found a different file", requests="3",
                  hub_file="https://www.slhn.org/pdf/22-1494454_x_standardcharges.ashx",
                  detail="no: 404; the website review found https://www.slhn.org/files/22-1494454_x_standardcharges.ashx"),
             dict(ccn="020008", name="Bartlett", state="AK", audit="couldn't check", requests="1",
                  detail="couldn't check: TLS certificate error (apps.para-hcfs.com)"),
             dict(ccn="370244", name="Council Oak", state="OK", audit="couldn't check", requests="1",
                  detail="website refused the crawler"),
             dict(ccn="024002", name="API", state="AK", audit="no file found", requests="0", detail="needs a person")]
    dec = {"330103": dict(website_decision="current", file_check="readable", method="semi-automatic",
                          price_file=hub.replace("download.aspx?pi=", "Download.aspx?pxi=")),
           "310060": dict(website_decision="current", file_check="readable", method="semi-automatic",
                          price_file="https://www.slhn.org/files/22-1494454_x_standardcharges.ashx"),
           "020008": dict(website_decision="current", file_check="readable", method="semi-automatic", price_file="x")}
    rows = {r["ccn"]: r for r in vs.build(audit, dec, skips={"370244"}, hand={"024002": "spot check: audit right"})}
    assert rows["330103"]["verification"] == "verified"             # ?pi= and ?pxi= for one file
    assert rows["310060"]["verification"] == "verified"             # the window used the file the audit found
    assert rows["020008"]["why_not_automatic"] == "security certificate"
    assert rows["020008"]["settled_by"] == "semi-automatic"
    assert rows["370244"]["settled_by"] == "manual only (waiting)" and rows["370244"]["window"] == "skipped"
    assert rows["024002"]["why_not_automatic"] == "no website known" and rows["024002"]["checked_by"] == "by hand"
    assert rows["330103"]["settled_by"] == "automatic"


def test_the_file_preview_reads_locations_addresses_updated_and_version():
    js = (b'{"hospital_name":"ST BERNARDS FIVE RIVERS MEDICAL CENTER","last_updated_on":"2025-12-22","version":"3.0.0",'
          b'"location_name":["Five Rivers Medical Center","Five Rivers Clinic"],'
          b'"hospital_address":["2801 Medical Center Dr, Pocahontas, AR 72455","100 Main St, Pocahontas, AR 72455"],'
          b'"type_2_npi":["1234567893"],"standard_charge_information":[')
    t = rh.template("json", js)
    assert t["version"] == "3.0.0" and t["last_updated_on"] == "2025-12-22"
    assert t["location_name"] == "Five Rivers Medical Center | Five Rivers Clinic"
    assert t["address"].split(" | ")[1] == "100 Main St, Pocahontas, AR 72455"
    csv_ = (b"hospital_name,last_updated_on,version,location_name,hospital_address\n"
            b"Mercy Hospital Rogers,6/8/2026,3.0.0,Mercy Hospital Rogers|Mercy Hospital Rogers|,1 Mercy Way|1101 S Horsebarn|\n"
            b"description,code|1,code|1|type,standard_charge|gross\n")
    c = rh.template("csv", csv_)
    assert c["version"] == "3.0.0"
    from scripts import assist_review as ar
    assert ar.split_list(c["location_name"]) == ["Mercy Hospital Rogers"]
    assert ar.split_list(c["address"]) == ["1 Mercy Way", "1101 S Horsebarn"]
    assert ar.tidy_names("A / B|B|B|") == "A / B"

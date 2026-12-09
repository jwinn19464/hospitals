"""The three-tier pipeline on made-up results (no websites)."""

import csv
import json

from scripts import review_pipeline as rp


def _queue_row(ccn, mr="", names="", verdict="needs a person", file="", blocked=""):
    return {"ccn": ccn, "machine_readable": mr, "file_names_hospital": names, "auto_verdict": verdict,
            "price_file": file, "blocked": blocked}


def test_tier1_passes_only_a_readable_file_naming_the_hospital():
    assert rp.tier1_result(_queue_row("1", "yes: CMS CSV template (tall)", "yes"))[0] == "found"
    assert rp.tier1_result(_queue_row("1", "yes: CMS CSV template (tall)", ""))[0] == "missed"
    assert rp.tier1_result(_queue_row("1", "readable, but names another hospital: X", "no"))[0] == "missed"
    assert "blocked" in rp.tier1_result(_queue_row("1", verdict="blocked: check in a browser", blocked="x.org: 403"))[1]


def _path(ccn, file_by=None, took=False, via=""):
    steps = [{"url": "https://x.org/", "kind": "page", "by": "you"}]
    if took:
        steps.append({"url": "https://x.org/pt", "kind": "page", "by": "machine", "via_text": "Price Transparency"})
    if file_by:
        steps.append({"url": "https://x.org/f.csv", "kind": "file", "by": file_by, "via_text": via})
    return {"ccn": ccn, "steps": steps}


def test_tier2_says_who_found_the_file():
    paths = {"a": _path("a", "machine", True, "found by the machine"),
             "b": _path("b", "you", True, "Download"),
             "c": _path("c", "you (typed)"),
             "d": _path("d", "you (confirmed, not clicked)", False, "found through cms-hpt.txt")}
    skips = {"e": {"ccn": "e", "took_over": True, "machine_log": ["x.org refused the crawler (HTTP 403)"]}}
    r = {c: rp.tier2_result(c, paths, {}, skips)[0] for c in "abcdef"}
    assert r == {"a": "machine found it", "b": "you found it", "c": "manual (own browser)", "d": "machine found it",
                 "e": "needs manual", "f": "not reviewed yet"}
    assert "refused" in rp.tier2_result("e", paths, {}, skips)[1]


def test_a_batch_from_tier_1_to_status(tmp_path, monkeypatch):
    rh = rp.rh
    monkeypatch.setattr(rh, "REVIEW_DIR", tmp_path)
    monkeypatch.setattr(rh, "OUT", tmp_path / "queue.csv")
    monkeypatch.setattr(rp, "PIPE", tmp_path / "pipeline.csv")
    hs = [dict(ccn=c, name=f"Hospital {c}", state=s, txt_check_reason=r, facility_type="Acute Care Hospitals")
          for c, s, r in [("100001", "AL", "uncertain match; needs review"), ("100002", "AK", "x.org blocks automated requests (HTTP 403)"),
                          ("100003", "AZ", "hospital website not known yet"), ("100004", "AR", "could not check: TLS certificate error")]]
    monkeypatch.setattr(rh, "unsure_hospitals", lambda ccns=None, reason="": [h for h in hs if not ccns or h["ccn"] in ccns])

    def fake_crawl(argv):   # the crawler found 100001's file alone; missed the rest
        rows = [_queue_row("100001", "yes: CMS JSON template", "yes", "current website confirmed", "https://a.org/f.json")] + \
               [_queue_row(c, "not checked: no price file found") for c in ("100002", "100003", "100004")]
        with (tmp_path / "queue.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    monkeypatch.setattr(rh, "main", fake_crawl)
    rp.main(["auto", "--batch", "t", "--ccn", "100001", "100002", "100003", "100004"])
    pipe = {r["ccn"]: r["tier1"] for r in csv.DictReader((tmp_path / "pipeline.csv").open())}
    assert pipe == {"100001": "found", "100002": "missed", "100003": "missed", "100004": "missed"}
    # tier 2: the machine found 100003's after the person picked the site; 100002 skipped (site refused the window)
    (tmp_path / "paths.jsonl").write_text(json.dumps(_path("100003", "machine", True, "found by the machine")) + "\n")
    (tmp_path / "skips.jsonl").write_text(json.dumps({"ccn": "100002", "took_over": False, "machine_log": []}) + "\n")
    rp.main(["status", "--batch", "t"])
    md = (tmp_path / "pipeline-t.md").read_text()
    assert "| 1. Automatic | crawler found the file alone | 1 of 4 |" in md
    assert "| 2. Semi-automatic | machine found it after you picked the site | 1 of 3 |" in md
    assert "| 3. Manual | needed you, or still needs you | 2 |" in md
    todo = md.split("## Still needs a fully manual look")[1].split("##")[0]
    assert "100002" in todo and "skipped" in todo and "100004" in todo and "not reviewed yet" in todo
    assert "100003" not in todo


def test_sample_is_varied():
    hs = [dict(ccn=f"{i:06d}", name=f"H{i}", state=st, txt_check_reason=r, facility_type=t)
          for i, (st, r, t) in enumerate((s, r, t) for s in ("AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "FL", "GA", "HI", "ID")
                                         for r in ("uncertain match", "x blocks automated requests (HTTP 403)", "hospital website not known yet")
                                         for t in ("Acute Care Hospitals", "Psychiatric"))]
    rp.rh_unsure = rp.rh.unsure_hospitals
    try:
        rp.rh.unsure_hospitals = lambda *a, **k: hs
        pick = rp.sample(9, 1, set())
    finally:
        rp.rh.unsure_hospitals = rp.rh_unsure
    assert len(pick) == 9
    assert len({h["state"] for h in pick}) == 9
    assert {rp.problem(h) for h in pick} == {"uncertain match", "blocks crawlers", "no website known"}

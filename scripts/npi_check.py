"""Check hospitals' NPIs against the CMS NPI Registry (npiregistry.cms.hhs.gov).

The CCN is the hospital's Medicare certification number; the NPI is the identifier any provider
that bills insurance uses, and the CMS template asks each price file for the hospital's type 2
(organization) NPIs. For every hospital in audit.csv, this looks up each NPI the Hub has for it
(`npi`) and each NPI its price file lists (`file_npis`), and checks that the NPI:

  - exists and is active,
  - is an organization NPI (type 2), not an individual's,
  - is registered at the hospital's address: same state, and the same ZIP code,
  - has a name like the hospital's (or one of its other names in the registry),
  - is registered as a hospital (its taxonomy).

    python scripts/npi_check.py                 # every hospital in audit.csv (about 6,000 lookups; resumable)
    python scripts/npi_check.py --state GA      # one state
    python scripts/npi_check.py --ccn 250042 391308

Uses the registry's public API (version 2.1), one request a second, and keeps every answer in
data/review/npi-cache.json, so a stopped run goes on where it stopped and nothing is asked twice.
Writes data/review/npi-check.csv (one row per hospital and NPI) and prints a summary.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import review_hospitals as rh  # noqa: E402

API = "https://npiregistry.cms.hhs.gov/api/?version=2.1&number={}"
COLS = ["ccn", "name", "city", "state", "zip", "npi", "where_listed", "verdict", "in_registry", "registry_name",
        "registry_other_names", "npi_type", "status", "registry_address", "registry_city", "registry_state",
        "registry_zip", "taxonomy", "name_score", "legal_name_score", "state_match", "zip_match", "is_hospital", "see_in_registry"]


def cache_path() -> Path:
    return rh.REVIEW_DIR / "npi-cache.json"


def slim(rec: dict) -> dict:
    """Only what the check uses. The registry also returns each organization's authorized official (name,
    title, phone) and contact e-mail endpoints, and for an individual's NPI the person's name and address:
    none of that is kept, so no staff contact details end up in the cache or the repo (#30, #70)."""
    if not rec:
        return {}
    basic = rec.get("basic", {})
    out = {"enumeration_type": rec.get("enumeration_type", ""), "basic": {"status": basic.get("status", "")}}
    if rec.get("enumeration_type") == "NPI-1":
        return out
    out["basic"]["organization_name"] = basic.get("organization_name", "")
    out["other_names"] = [{"organization_name": o.get("organization_name", "")} for o in rec.get("other_names", [])
                          if o.get("organization_name")]
    out["addresses"] = [{k: a.get(k, "") for k in ("address_purpose", "address_1", "city", "state", "postal_code")}
                        for a in rec.get("addresses", [])]
    out["taxonomies"] = [{"desc": t.get("desc", ""), "primary": t.get("primary", False)} for t in rec.get("taxonomies", [])]
    return out


def load_cache() -> dict:
    """The cache, slimmed (an older cache kept whole registry records, contacts included)."""
    try:
        c = json.loads(cache_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: slim(v) for k, v in c.items()}


def save_cache(c: dict) -> None:
    cache_path().write_text(json.dumps(c), encoding="utf-8")


def lookup(npi: str, cache: dict, fetch) -> dict | None:
    """The registry's record for an NPI ({} when it doesn't exist), or None when the registry couldn't be asked."""
    if npi in cache:
        return cache[npi]
    raw = fetch(API.format(npi))
    if raw is None:
        return None
    try:
        res = json.loads(raw).get("results") or []
    except ValueError:
        return None
    cache[npi] = slim(res[0]) if res else {}
    return cache[npi]


def judge(h: dict, npi: str, rec: dict | None) -> dict:
    zip5 = str(h.get("zip", "")).split("-")[0].zfill(5)[:5]
    row = {"ccn": h["ccn"], "name": h["name"], "city": h.get("city", ""), "state": h.get("state", ""), "zip": zip5,
           "npi": npi, "see_in_registry": f"https://npiregistry.cms.hhs.gov/provider-view/{npi}"}
    if rec is None:
        return dict(row, verdict="couldn't check: the registry did not answer")
    if not rec:
        return dict(row, in_registry="no", verdict="not in the registry")
    basic = rec.get("basic", {})
    name = basic.get("organization_name", "")          # an individual's own name is never shown
    others = [o.get("organization_name", "") for o in rec.get("other_names", []) if o.get("organization_name")]
    addrs = rec.get("addresses", [])
    loc = next((a for a in addrs if a.get("address_purpose") == "LOCATION"), addrs[0] if addrs else {})
    tax = next((t for t in rec.get("taxonomies", []) if t.get("primary")), (rec.get("taxonomies") or [{}])[0])
    if rec.get("enumeration_type") == "NPI-1":
        addrs, loc, tax = [], {}, {}
    legal = rh.name_score(h["name"], h.get("city", ""), name) if name else 0      # the registry's own name only
    score = max([legal, *[rh.name_score(h["name"], h.get("city", ""), n) for n in others]])
    zips = {str(a.get("postal_code", ""))[:5] for a in addrs}
    states = {a.get("state", "") for a in addrs}
    row.update(in_registry="yes", registry_name=name, registry_other_names="; ".join(others)[:200],
               npi_type={"NPI-2": "organization (type 2)", "NPI-1": "individual (type 1)"}.get(
                   rec.get("enumeration_type", ""), rec.get("enumeration_type", "")),
               status={"A": "active", "D": "deactivated"}.get(basic.get("status", ""), basic.get("status", "")),
               registry_address=loc.get("address_1", ""), registry_city=loc.get("city", ""),
               registry_state=loc.get("state", ""), registry_zip=str(loc.get("postal_code", ""))[:5],
               taxonomy=tax.get("desc", ""), name_score=round(score, 2), legal_name_score=round(legal, 2),
               state_match="yes" if h.get("state") in states else "no",
               zip_match="yes" if zip5 in zips else "no",
               is_hospital="yes" if "hospital" in (tax.get("desc", "") + " ".join(t.get("desc", "") for t in rec.get("taxonomies", []))).lower() else "no")
    if rec.get("enumeration_type") == "NPI-1":
        verdict = "an individual's NPI, not the hospital's"
    elif row["status"] == "deactivated":
        verdict = "deactivated"
    elif row["state_match"] == "no":
        verdict = "registered in another state"
    elif score >= 0.8 and row["zip_match"] == "yes":
        verdict = "matches"
    elif score >= 0.8 or row["zip_match"] == "yes":
        verdict = "partly matches: " + ("same name, different ZIP" if score >= 0.8 else "same ZIP, different name")
    else:
        verdict = "different name and ZIP"
    return dict(row, verdict=verdict)


def npis_of(r: dict) -> list[tuple[str, str]]:
    hub, file = set(r.get("npi", "").split()), set(r.get("file_npis", "").split())
    out = []
    for n in sorted(hub | file):
        out.append((n, "Hub and price file" if n in hub and n in file else ("Hub" if n in hub else "price file")))
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--ccn", nargs="*")
    ap.add_argument("--state", default="")
    a = ap.parse_args(argv)
    audit = rh.REVIEW_DIR / "audit.csv"
    with audit.open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    cat = {}
    with rh.CATALOG.open(newline="", encoding="utf-8") as f:
        for c in csv.DictReader(f):
            cat.setdefault(c["ccn"], c)
    if a.ccn:
        rows = [r for r in rows if r["ccn"] in set(a.ccn)]
    if a.state:
        rows = [r for r in rows if r["state"] == a.state.upper()]
    for r in rows:      # the Hub's NPIs from the catalog, for audits run before the npi column existed
        if not r.get("npi"):
            r["npi"] = cat.get(r["ccn"], {}).get("npis", "")
        r["zip"] = cat.get(r["ccn"], {}).get("zip", "")
    cache = load_cache()
    pol = rh.Polite()
    todo = {n for r in rows for n, _ in npis_of(r) if n not in cache}
    print(f"{len(rows)} hospitals, {sum(len(npis_of(r)) for r in rows)} NPIs; {len(todo)} to look up "
          f"(about {len(todo) // 60 + 1} min at one a second). Ctrl+C stops; run again to go on.", flush=True)

    def fetch(url):
        pol._wait("npiregistry.cms.hhs.gov")
        f = rh.http.fetch_text(pol.sess, url, max_bytes=500_000, timeout=30)
        return rh.http.decode_text(f.body) if f.status == 200 and f.body else None

    import datetime as dt
    started = dt.datetime.now(dt.timezone.utc)
    stopped = False
    out_rows, done = [], 0
    try:
        for r in rows:
            for n, where in npis_of(r):
                fresh = n not in cache
                rec = lookup(n, cache, fetch)
                out_rows.append(dict(judge(r, n, rec), where_listed=where))
                if fresh:
                    done += 1
                    if done % 50 == 0:
                        save_cache(cache)
                        print(f"  {done}/{len(todo)} looked up", flush=True)
            if not npis_of(r):
                out_rows.append({"ccn": r["ccn"], "name": r["name"], "city": r.get("city", ""), "state": r["state"],
                                 "verdict": "no NPI on the Hub or in the price file"})
    except KeyboardInterrupt:
        stopped = True
        print("Stopped; what was looked up is kept. Run again to go on.")
    finally:
        save_cache(cache)
    out = rh.REVIEW_DIR / "npi-check.csv"
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=COLS, extrasaction="ignore")
        w.writeheader()
        w.writerows(out_rows)
    print(f"\n{len(out_rows)} rows -> {out}")
    rh.log_run("npi check", "", started, len(rows), not stopped, results=f"{done} looked up, {len(todo) - done} left")
    for k, v in Counter(x["verdict"].split(":")[0] if x["verdict"].startswith("couldn't") else x["verdict"]
                        for x in out_rows).most_common():
        print(f"  {v:6}  {k}")
    both = [r for r in rows if r.get("npi") and r.get("file_npis")]
    if both:
        same = sum(1 for r in both if set(r["npi"].split()) & set(r["file_npis"].split()))
        print(f"\nOf {len(both)} hospitals with NPIs both on the Hub and in the price file, {same} share at least one.")


if __name__ == "__main__":
    main()

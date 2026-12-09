# Hospital Price Transparency Hub

**Website: [moqri-lab.org/hospitals](https://moqri-lab.org/hospitals/)**

An open, research-oriented catalog of where every US hospital publishes its
price transparency files.

For each CMS-certified hospital, the catalog lists:

- **Hospital info** from CMS: CCN, name, address, type, ownership, bed count
- **Every field of its `cms-hpt.txt`**: location name, source page URL,
  price-file (MRF) URL, contact name and contact email
- **Price-file metadata**: format, size, last-modified date and HTTP status,
  taken from an HTTP `HEAD` request, and the date the hospital writes in the
  file itself (`last_updated_on`), read from its first 16 KB

**A complete, curated list of every CMS hospital**, its website and its
`cms-hpt.txt`, with a direct link to each price file and its format, size and
date. It is all in one place, so researchers can bulk-download exactly the
files they need.

| Output | What it is |
|---|---|
| [`CATALOG.md`](CATALOG.md) | Crawled hospitals as a readable table |
| [`data/catalog.csv`](data/catalog.csv) | Full catalog, one row per hospital × price file |
| [`data/ccn_ein.csv`](data/ccn_ein.csv) | CCN to EIN crosswalk, read from price-file names (`<EIN>_<name>_standardcharges`) |
| [moqri-lab.org/hospitals](https://moqri-lab.org/hospitals/) | Map and searchable table ([`index.html`](index.html)); methods on the [About tab](https://moqri-lab.org/hospitals/about.html) |
| [`data/registry/hospitals.csv`](data/registry/hospitals.csv) | All 6,166 active Medicare-certified hospitals (5,845 covered by the price transparency rule; 321 exempt: federal, and some state psychiatric), by state and then name |
| [`data/discovery/`](data/discovery) | Raw crawl results: domains checked, every `cms-hpt.txt` entry |

## Sources

| What | Source | Link |
|---|---|---|
| Hospital list (6,166 hospitals with an active Medicare certification, 5,845 of them covered by the rule: acute, critical access, psychiatric, rehab, long-term acute care, children's, rural emergency, plus federal VA/military), with bed count (`BED_CNT`) | CMS Provider of Services, hospital extract, Q3 2026 (2026-07-01 to 2026-09-30), `PGM_TRMNTN_CD` = 00 | [search](https://data.cms.gov/search?keywords=Provider%20of%20Services%20File) · [CSV](https://data.cms.gov/sites/default/files/2026-10/e5a8afbb-a1f4-4d3b-bdb9-3968e194da0e/Hospital_and_other.DATA.Q3_2026.csv) |
| Names, addresses, type and ownership (where listed) | CMS Hospital General Information, data.cms.gov dataset `xubh-q36u`, July 2026 release. It leaves out rehab, long-term acute care and the 11 cancer hospitals, so it is used only to clean up names. | [dataset](https://data.cms.gov/provider-data/dataset/xubh-q36u) · [dictionary](https://data.cms.gov/provider-data/sites/default/files/data_dictionaries/hospital/HOSPITAL_Data_Dictionary.pdf) |
| Price-file links, locations, contacts | Each hospital's own `cms-hpt.txt` (required by CMS since 2025) | [45 CFR 180](https://www.ecfr.gov/current/title-45/subtitle-A/subchapter-E/part-180) · [CMS HPT](https://www.cms.gov/priorities/key-initiatives/hospital-price-transparency) · [CMS spec](https://github.com/CMSgov/hospital-price-transparency) |
| cms-hpt.txt when the live site refuses automated access | Latest public archive copy: [Internet Archive](https://web.archive.org) or [Common Crawl](https://commoncrawl.org), dated and linked in the catalog (`hpt_txt_source`, `hpt_txt_url`); bot protection is never bypassed. The refusal itself is recorded in `hpt_txt_access_issue` (CMS requires the file for automated discovery, 45 CFR 180.50). | — |
| Price-file format, size, date | HTTP `HEAD` of each price-file URL (no download); `last_updated_on` from the file's first 16 KB | — |
| Website leads (candidates only, verified live) | Health-system name rules; official websites (P856) from Wikidata (CC0); hospital `website` tags from OpenStreetMap (© OpenStreetMap contributors, ODbL); hostnames from DoltHub/TPAFS transparency-data (CC BY-SA 4.0) and nathansutton/hospital-price-transparency (Apache-2.0) | [rules](data/registry/system_domains.csv) · [Wikidata](https://www.wikidata.org) · [matches](data/registry/wikidata_hospitals.csv) · [OpenStreetMap](https://www.openstreetmap.org/copyright) · [OSM matches](data/registry/osm_hospitals.csv) · [inferred](data/registry/inferred_websites.csv) · [TPAFS](https://github.com/TPAFS/transparency-data) · [nathansutton](https://github.com/nathansutton/hospital-price-transparency) |

**Beds are per CCN.** CMS reports beds for each certification number, and one
CCN can cover several campuses (AdventHealth Orlando's 3,289 beds span
multiple campuses). The catalog's `n_campuses` column counts the distinct
`cms-hpt.txt` location names attached to each CCN. Crawls go through hospitals alphabetically by name.

VA and DoD hospitals are marked `hpt_exempt`, because federal hospitals are
deemed compliant (45 CFR 180.30(b)). They are skipped by default when
crawling.

No official source lists hospital websites. The domain for each hospital
comes from [`data/registry/system_domains.csv`](data/registry/system_domains.csv)
(health-system rules) or [`data/registry/domains.csv`](data/registry/domains.csv)
(per-CCN overrides). A domain counts only when its `cms-hpt.txt` loads and one
of its `location-name` entries matches the CMS hospital name (`match_status`:
`matched`, `low-confidence`, `no-hpt-txt`, `no-domain`).

### Leads from existing databases

Existing open datasets are used only as **leads** for website domains
([`data/registry/domain_leads.csv`](data/registry/domain_leads.csv), built by
`scripts/import_domain_leads.py`). A lead never goes into the catalog by
itself: it is kept only if the hospital's own live `cms-hpt.txt` confirms it.
Current lead sources: the "official website" (P856) of US hospital items in
[Wikidata](https://www.wikidata.org), the open knowledge base behind Wikipedia
(CC0), fetched from the [Wikidata Query Service](https://query.wikidata.org) and
matched to a CMS hospital by name plus city or ZIP (each match, with its
Wikidata link, is in
[`data/registry/wikidata_hospitals.csv`](data/registry/wikidata_hospitals.csv));
hostnames from the DoltHub/TPAFS
[transparency-data](https://github.com/TPAFS/transparency-data) hospital links
(CC-BY-SA-4.0) and from
[nathansutton/hospital-price-transparency](https://github.com/nathansutton/hospital-price-transparency)
(Apache-2.0).

**OpenStreetMap.** Hospitals (`amenity=hospital` or `healthcare=hospital`) in the
US and Puerto Rico that carry a `website` tag in
[OpenStreetMap](https://www.openstreetmap.org), © OpenStreetMap contributors,
available under the [Open Database License (ODbL)](https://www.openstreetmap.org/copyright).
They are fetched from the [Overpass API](https://overpass-api.de) and matched to a
CMS hospital by name within 25 km of the hospital's ZIP code (ZIP locations from
the [Census ZCTA gazetteer](https://www.census.gov/geographies/reference-files/time-series/geo/gazetteer-files.html))
or by the OSM address ZIP; ambiguous matches are dropped. Each match, with its
OSM object link, is in [`data/registry/osm_hospitals.csv`](data/registry/osm_hospitals.csv)
(`python scripts/import_domain_leads.py osm`).

**Inferred websites.** For hospitals no source covers, `scripts/find_websites.py`
proposes websites from another site's cms-hpt.txt that lists the hospital, or
from domains built from its name, and keeps one only if its home page shows the
hospital's street address (or ZIP and city), or it lists the hospital's exact
name and already serves hospitals in the same state. Evidence for each is in
[`data/registry/inferred_websites.csv`](data/registry/inferred_websites.csv).

### Confidence

`confidence` (0-100) in `data/catalog.csv` says how sure the catalog is that a
price file belongs to the CMS hospital. Base, by match method: name match =
name similarity x 100; reviewed by Claude (`matched-manual`) = 85; only entry
naming the hospital's city (`matched-city`) = 70; only hospital on that website
(`matched-sole`) = 65; `low-confidence` = similarity x 60. Plus 5 for each extra
independent source giving the same website (up to +15); minus 10 if the
cms-hpt.txt came from a public archive, minus 5 if from a saved copy.
`confidence_level`: high >= 80, medium 60-79, low < 60. See `hpthub/site.py`.

## Run it

```bash
pip install -e .
python -m hpthub cms-download          # refresh CMS files into data/cms/
python -m hpthub registry              # build data/registry/hospitals.csv
python -m hpthub discover --limit 100  # crawl cms-hpt.txt for the 100 largest
python -m hpthub site                  # write data/catalog.csv, CATALOG.md, data.json
```

The **discover** GitHub Action runs this weekly and on demand
(Actions → discover → Run workflow, with a `limit`).

## Contributing

To fix a missing or wrong hospital website, add a row `ccn,domains` to
`data/registry/domains.csv` and open a PR. The next crawl verifies it.

Code is MIT-licensed. CMS data is public domain.

### Reviewing unsure hospitals

About 1,300 hospitals show "Not machine readable" because the catalog could not confirm them either
way: an uncertain website match, a site that refuses automated requests, or no known website.
`scripts/review_hospitals.py` re-checks them and lines them up for a person:

```bash
python scripts/review_hospitals.py --reason "uncertain match" --limit 50
python scripts/review_hospitals.py --ccn 250042 451301      # specific hospitals
```

For each hospital it reads `cms-hpt.txt` on every candidate website (all leads, not only the one in
use), looks for the price transparency link in the site's menu or footer ("Price Transparency",
"Standard Charges", "Hospital Charges Listing (machine readable format)", "Patient Liability
Estimator"...), follows it to the price file, and checks the file from its first 64 KB: CSV or JSON,
CMS template or not, the hospital and address it names, its EIN file name and its `last_updated_on`.
ZIP files are opened with range requests. No price file is downloaded in full, robots.txt is respected
for web pages, and bot protection is never bypassed: a refusal goes to the manual list.

Results go to `data/review/queue.csv` and `data/review/review.html`. Open the page, check each
hospital's website and file, and export your decisions; then

```bash
python scripts/apply_review.py review-decisions.csv
```

sets the confirmed websites in `data/registry/domains.csv` (source `manual`) and keeps every decision
in `data/review/manual_checks.csv`. The next crawl verifies the new websites. Sites that block cloud
servers are best checked by running the script from your own computer.

#### Three ways to review

- **The crawler on its own:** `python scripts/review_hospitals.py ...` as above.
- **Watch the crawler:** add `--watch`. Each page it opens shows in a browser window, with a bar that
  says what it is doing and found; pause, step, slow down or speed up. Same rules as the background
  crawler: the Hub's user agent, robots.txt, and a bot check counts as a refusal.
- **You drive, the machine checks:** `python scripts/assist_review.py`. A browser window opens on each
  hospital needing a person; click through the site yourself. A panel marks the website, price page
  and file (or picks up a price file the moment your browsing downloads one), then reads the start of
  the file and reports. You confirm and save. For a site that refuses the crawler, only the file you
  picked is read, through your window's session, and the notes say so. A file you download in the
  window is kept in `data/review/downloads/` as `<CCN>_<file name>`, and Check reads that copy.
- **A site that blocks the review window** (e.g. "Access Denied" from adventhealth.com): find the file in
  your own browser, then hand it over with the path you took:
  `python scripts/assist_review.py --file FILE --ccn 180043 --website adventhealth.com --url URL --path "Billing (menu) > Price Transparency (page) > Standard Charges file" --note "review window blocked"`.
  The window is never disguised to get past such a block.
- **Hand over files you downloaded:** `python scripts/assist_review.py --hand-off FOLDER` (files named
  `<CCN>_...` or in a folder named `<CCN>`), or `--file PATH --ccn 250042`.

These follow the routine a person uses: search the hospital's name, open its own site (not a
directory), look for "Price Transparency" in the footer or in the ☰ menu under Contact, and take the
machine-readable file. Assisted mode opens each hospital with a Google search of its name (`--start site`
opens the crawler's best website instead). You pick the right result; then **Take over from here**
lets the machine do the rest in your window (footer, menu, Contact, site search, file, check), one
narrated step at a time, until you press **Stop**. This needs no search API key. The crawler can search too with `--search`, through the Brave
Search API (set `BRAVE_SEARCH_API_KEY`); results that are directories (Healthgrades, Wikipedia, ...) or
whose title doesn't match the hospital are ignored. In watch mode, when a page shows no price link,
the crawler opens the ☰ menu and then sections like Contact, Patients or Billing, as a person would.

Assisted mode also records your path to each file: every link you click, its words and where it
sat (header, menu, footer, page). Going back removes the steps after, so each saved path is a
straight line from the hospital's site to its file (`data/review/paths.jsonl`).
`python scripts/path_patterns.py` reads all paths and reports how many clicks it takes, where the
first link sits, the link words at each step, common trails, files on other sites or vendors, and
words that led to prices that the crawler doesn't weigh yet (to add to `LEAD_WORDS`).

**Stopping.** Press Ctrl+C once: the request in progress finishes, the hospitals already checked are
saved, and the rest can be run again. A second Ctrl+C quits at once. (Typing `q` and Enter does the
same in terminals that pass typed lines to Python; Git Bash on Windows may not.) In the review
window, closing the window ends the session too.

**Tiers.** `scripts/review_pipeline.py` runs a batch through all three: `auto --batch NAME --sample 10`
(the crawler alone), `assist --batch NAME` (for its misses: you click the site, the machine finds the
file), and `status --batch NAME` (rates per tier, and the hospitals that still need a fully manual
look; a Skip in the window counts as one).

Decisions from all of these go to `data/review/assisted-decisions.csv` or the review page's export, and
`scripts/apply_review.py` applies either. `review_hospitals.py --skip-reviewed` then leaves out the
hospitals already decided by hand. Assisted and watch modes need `pip install playwright` and
`python -m playwright install chromium` (or `--chrome` to use your installed Chrome).

### Auditing every hospital

`scripts/audit_hub.py` checks every hospital on the Hub, the passing ones too, and lists where it
disagrees with the Hub. For each hospital it reads the first 64 KB of the price file the Hub lists
(CMS template? names this hospital? up to date? this hospital's EIN?). Only when there is no file, or
the file has a problem, does it run the full website review to look for the hospital's own file.

```bash
python scripts/audit_hub.py --limit 20     # try 20 first
python scripts/audit_hub.py                # all non-exempt hospitals; several hours, saved as it goes
python scripts/audit_hub.py --summary      # Hub status vs audit result, and the disagreements
```

Results go to `data/review/audit.csv` and `data/review/audit-summary.md`. Ctrl+C stops at any time;
running the same command again picks up where it stopped (`--redo` starts over). `--state GA` limits
it to one state, and `--deep` runs the full website review for every hospital.

Before reporting a finding, spot-check it: `python scripts/audit_hub.py --spot-check` picks 10 random
hospitals from each finding (and 10 confirmed ones as a control) into `data/review/spot-check.html`.
Open it in your own browser, mark each "Audit is right / wrong / can't tell", export the answers, and
`python scripts/audit_hub.py --spot-score <answers.csv>` gives each finding a "right X of N" rate.

### Domain registry validation

Run the following command to check the domain registry
for potential data quality issues:

    python scripts/validate_domains.py

The script checks for duplicate CCNs, invalid CCN
formatting, missing domains, missing source information,
and unmatched hospital identifiers.

Structural problems are reported as errors. Unmatched
CCNs and missing source information are reported as
warnings requiring further review.

The script does not modify registry data and requires
no additional Python dependencies.

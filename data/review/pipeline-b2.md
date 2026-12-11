# Review pipeline: batch b2

10 hospitals, picked 2026-12-08.

| Tier | Result | Count |
|---|---|---|
| 1. Automatic | crawler found the file alone | 4 of 10 |
| 2. Semi-automatic | machine found it after you picked the site | 3 of 6 |
| 3. Manual | needed you, or still needs you | 3 |

## Tier 1 found (spot-check a few by hand)

- 172005 Select Specialty Hospital Of Ks City: https://resources.selectmedical.com/pricing-transparency/critical-illness-recovery/43-1732618_Select_Specialty_Hospital-Kansas_City_standardcharges.csv
- 180043 Adventhealthmanchester: https://hospitalpricedisclosure.com/Download.aspx?pxi=es37dT7*__*ta95crXbYUSJaQ*-*
- 241367 Welia Health: https://www.weliahealth.org/wp-content/uploads/welia-charges.csv
- 263031 Ssm Health Rehabilitation Hospital: https://resources.selectmedical.com/pricing-transparency/inpatient-rehabilitation/26-3694972_SSM_Select_Rehab_Richmond_Heights_standardcharges.csv

## Tier 2

- 140289 Anderson Hospital: **machine found it** — after you picked the site
- 151312 Indiana University Health White Memorial Hospital: **machine found it** — after you picked the site
- 204006 Northern Light Acadia Hospital: **you found it** — found by hand, without Take over
- 340010 Unc Health Care Wayne: **you found it** — found by hand, without Take over
- 391308 Lecom Health Corry Memorial Hospital: **you found it** — found by hand, without Take over
- 524026 Waukesha County Mental Health Ctr: **machine found it** — after you picked the site (from its cms-hpt.txt)

## Why tier 1 missed

- 140289: blocked: check in a browser (andersonhospital.org: refused automated access (HTTP 403)); file: not checked: no price file found
- 151312: blocked: check in a browser (iuhealth.org: timed out); file: not checked: no price file found
- 204006: blocked: check in a browser (portalapprev.com: TLS certificate error; northernlighthealth.org: no cms-hpt.txt); file: not checked: no price file found
- 340010: blocked: check in a browser (unchealthcare.org: refused automated access (HTTP 403); wayneunc.org: refused au); file: not checked: no price file found
- 391308: current website confirmed (corryhospital.com: no cms-hpt.txt (HTTP 404)); file: readable, but names another hospital: Millcreek Medical Center
- 524026: needs a person; file: not checked: no price file found
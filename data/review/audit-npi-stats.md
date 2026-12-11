# Audit and NPI Registry

5845 hospitals.

## Audit result by NPI verdict (counts)

| Audit \ NPI | not looked up | matches | partly matches: same ZIP, different name | no NPI on the Hub or in the price file | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| confirmed | 3747 | 19 | 1 | 0 | 3767 |
| couldn't check | 1362 | 6 | 3 | 1 | 1372 |
| found a different file | 336 | 3 | 0 | 0 | 339 |
| file has a problem | 248 | 0 | 0 | 0 | 248 |
| no file found | 78 | 0 | 0 | 0 | 78 |
| out of date | 41 | 0 | 0 | 0 | 41 |

Row shares (% of each audit result):

| Audit \ NPI | not looked up | matches | partly matches: same ZIP, different name | no NPI on the Hub or in the price file |
| --- | ---: | ---: | ---: | ---: |
| confirmed | 99% | 1% | 0% | 0% |
| couldn't check | 99% | 0% | 0% | 0% |
| found a different file | 99% | 1% | 0% | 0% |
| file has a problem | 100% | 0% | 0% | 0% |
| no file found | 100% | 0% | 0% | 0% |
| out of date | 100% | 0% | 0% | 0% |

Chi-square = 12.3, df = 15, p = 0.658; Cramér's V = 0.03 (0 = no link, 1 = complete). 16 expected cell counts are under 5, so read the p-value with care.

NPI Registry names known for 32 of 5845 hospitals. Run python scripts/npi_check.py for all hospitals before reading the sections that use registry names.

## Audit result when the NPI Registry names the hospital differently

| Names differ | confirmed | couldn't check | found a different file | Total |
| --- | ---: | ---: | ---: | ---: |
| no | 19 (68%) | 6 (21%) | 3 (11%) | 28 |
| yes | 1 (25%) | 3 (75%) | 0 (0%) | 4 |

Chi-square = 5.0, df = 2, p = 0.0809; Cramér's V = 0.40 (0 = no link, 1 = complete). 4 expected cell counts are under 5, so read the p-value with care.

## Audit result when the price file names the hospital differently

Hospitals whose result is itself about the name (the file names another hospital, or doesn't clearly name this one) are left out here, since the audit used the file's name to reach them.

| Names differ | confirmed | found a different file | couldn't check | out of date | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| no | 3320 (90%) | 260 (7%) | 90 (2%) | 38 (1%) | 3708 |
| yes | 447 (92%) | 25 (5%) | 12 (2%) | 3 (1%) | 487 |

Chi-square = 3.2, df = 3, p = 0.359; Cramér's V = 0.03 (0 = no link, 1 = complete). 1 expected cell counts are under 5, so read the p-value with care.

## Time per hospital (seconds)

| Group | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| names differ | 4 | 0.1 | 0.4 | 1.4 | 3.6 | 7.4 | 2.6 |
| names agree | 28 | 0.2 | 0.4 | 0.6 | 1.9 | 10.2 | 1.9 |
| price file names it differently | 487 | 0.0 | 0.3 | 0.4 | 1.2 | 128.5 | 1.7 |
| price file name agrees | 3744 | 0.0 | 0.3 | 0.6 | 2.0 | 3621.8 | 5.7 |
| matches only under another registered name | 18 | 0.2 | 0.4 | 0.6 | 1.8 | 10.2 | 2.2 |
| NPI: matches | 28 | 0.2 | 0.4 | 0.6 | 1.9 | 10.2 | 1.9 |
| NPI: partly matches: same ZIP, different name | 4 | 0.1 | 0.4 | 1.4 | 3.6 | 7.4 | 2.6 |
| NPI: no NPI on the Hub or in the price file | 1 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 | 2.0 |
| NPI: not looked up | 5812 | 0.0 | 0.3 | 1.0 | 3.0 | 3621.8 | 6.7 |

Names differ vs names agree: Mann-Whitney U = 58, p = 0.932 (two-sided).

## Other reasons a hospital can be harder or slower

Each factor on its own: how common it is, how often the audit couldn't settle the hospital (couldn't check, a file problem or no file), and the time.

| Factor | Yes / No | Hospitals | Not settled | Median s (yes) | Median s (no) |
| --- | --- | ---: | ---: | ---: | ---: |
| NPI Registry names it differently | yes | 4 | 75% | 1.4 |  |
| NPI Registry names it differently | no | 28 | 21% |  | 0.6 |
| website shared with other hospitals | yes | 3295 | 26% | 1.1 |  |
| website shared with other hospitals | no | 2463 | 31% |  | 0.5 |
| price file on another site (vendor or parent system) | yes | 2730 | 24% | 0.8 |  |
| price file on another site (vendor or parent system) | no | 2423 | 14% |  | 0.7 |
| price file lists several locations | yes | 495 | 3% | 0.5 |  |
| price file lists several locations | no | 3862 | 5% |  | 0.7 |
| part of a health system | yes | 2091 | 28% | 1.4 |  |
| part of a health system | no | 3754 | 29% |  | 0.6 |

### Names differ vs agree, within each kind of website

If names still matter once the website is the same kind, the gap shows up within each row.

| Website | Names | Hospitals | Not settled | Median s | Test |
| --- | --- | ---: | ---: | ---: | --- |
| shared | differ | 1 | 0% | 0.1 | (too few hospitals for a test) |
| shared | agree | 14 | 0% | 0.6 |  |
| own | differ | 3 | 100% | 2.3 | Mann-Whitney U = 26, p = 0.568 (two-sided). |
| own | agree | 14 | 43% | 1.1 |  |

### All factors together

Hospitals used: 23 (those with every factor known). Time multiplier with the other factors held equal:

| Factor | Multiplier | 95% interval |
| --- | ---: | --- |
| NPI Registry names it differently | 0.16 | 0.02 to 1.71 |
| website shared with other hospitals | 0.48 | 0.15 to 1.53 |
| price file on another site (vendor or parent system) | 0.35 | 0.12 to 1.01 |
| price file lists several locations | 6.36 | 0.88 to 46.24 |
| part of a health system | 1.40 | 0.39 to 4.94 |

A multiplier whose interval includes 1.00 shows no clear effect on its own.

A link here is an association, not proof of a cause; the regression only adjusts for the factors listed.

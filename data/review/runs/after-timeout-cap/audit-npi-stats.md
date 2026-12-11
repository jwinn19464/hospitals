# Audit and NPI Registry

5842 hospitals.

## Audit result by NPI verdict (counts)

| Audit \ NPI | not looked up | matches | partly matches: same ZIP, different name | no NPI on the Hub or in the price file | Total |
| --- | ---: | ---: | ---: | ---: | ---: |
| confirmed | 3776 | 19 | 1 | 0 | 3796 |
| couldn't check | 1396 | 6 | 3 | 1 | 1406 |
| found a different file | 321 | 3 | 0 | 0 | 324 |
| file has a problem | 197 | 0 | 0 | 0 | 197 |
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

Chi-square = 11.9, df = 15, p = 0.688; Cramér's V = 0.03 (0 = no link, 1 = complete). 16 expected cell counts are under 5, so read the p-value with care.

NPI Registry names known for 32 of 5842 hospitals. Run python scripts/npi_check.py for all hospitals before reading the sections that use registry names.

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
| no | 3347 (90%) | 245 (7%) | 87 (2%) | 38 (1%) | 3717 |
| yes | 449 (92%) | 24 (5%) | 12 (2%) | 3 (1%) | 488 |

Chi-square = 2.8, df = 3, p = 0.418; Cramér's V = 0.03 (0 = no link, 1 = complete). 1 expected cell counts are under 5, so read the p-value with care.

## Time per hospital (seconds)

| Group | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| names differ | 4 | 0.7 | 3.4 | 4.8 | 6.5 | 10.0 | 5.1 |
| names agree | 28 | 0.6 | 0.8 | 1.2 | 3.3 | 11.0 | 2.9 |
| price file names it differently | 488 | 0.0 | 0.3 | 0.6 | 2.5 | 86.3 | 2.7 |
| price file name agrees | 3754 | 0.0 | 0.3 | 0.9 | 4.2 | 1256.9 | 4.9 |
| matches only under another registered name | 18 | 0.6 | 0.8 | 1.2 | 3.0 | 10.9 | 2.9 |
| NPI: matches | 28 | 0.6 | 0.8 | 1.2 | 3.3 | 11.0 | 2.9 |
| NPI: partly matches: same ZIP, different name | 4 | 0.7 | 3.4 | 4.8 | 6.5 | 10.0 | 5.1 |
| NPI: no NPI on the Hub or in the price file | 1 | 7.2 | 7.2 | 7.2 | 7.2 | 7.2 | 7.2 |
| NPI: not looked up | 5809 | 0.0 | 0.3 | 1.2 | 5.4 | 3609.0 | 6.6 |

Names differ vs names agree: Mann-Whitney U = 74, p = 0.317 (two-sided).

## Other reasons a hospital can be harder or slower

Each factor on its own: how common it is, how often the audit couldn't settle the hospital (couldn't check, a file problem or no file), and the time.

| Factor | Yes / No | Hospitals | Not settled | Median s (yes) | Median s (no) |
| --- | --- | ---: | ---: | ---: | ---: |
| NPI Registry names it differently | yes | 4 | 75% | 4.8 |  |
| NPI Registry names it differently | no | 28 | 21% |  | 1.2 |
| website shared with other hospitals | yes | 3295 | 25% | 2.6 |  |
| website shared with other hospitals | no | 2460 | 31% |  | 0.4 |
| price file on another site (vendor or parent system) | yes | 2717 | 23% | 0.9 |  |
| price file on another site (vendor or parent system) | no | 2421 | 14% |  | 0.9 |
| price file lists several locations | yes | 494 | 3% | 0.8 |  |
| price file lists several locations | no | 3877 | 5% |  | 1.0 |
| part of a health system | yes | 2090 | 27% | 3.1 |  |
| part of a health system | no | 3752 | 30% |  | 0.6 |

### Names differ vs agree, within each kind of website

If names still matter once the website is the same kind, the gap shows up within each row.

| Website | Names | Hospitals | Not settled | Median s | Test |
| --- | --- | ---: | ---: | ---: | --- |
| shared | differ | 1 | 0% | 4.3 | (too few hospitals for a test) |
| shared | agree | 14 | 0% | 1.1 |  |
| own | differ | 3 | 100% | 5.3 | Mann-Whitney U = 23, p = 0.85 (two-sided). |
| own | agree | 14 | 43% | 1.7 |  |

### All factors together

Hospitals used: 23 (those with every factor known). Time multiplier with the other factors held equal:

| Factor | Multiplier | 95% interval |
| --- | ---: | --- |
| NPI Registry names it differently | 3.89 | 0.51 to 29.44 |
| website shared with other hospitals | 0.68 | 0.25 to 1.84 |
| price file on another site (vendor or parent system) | 0.72 | 0.29 to 1.80 |
| price file lists several locations | 2.41 | 0.44 to 13.14 |
| part of a health system | 1.41 | 0.48 to 4.16 |

A multiplier whose interval includes 1.00 shows no clear effect on its own.

A link here is an association, not proof of a cause; the regression only adjusts for the factors listed.

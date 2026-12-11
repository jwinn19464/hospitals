# Audit time by category

5842 of 5842 hospitals have a time. Times are seconds per hospital.

## hub_status

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| pass | 4507 | 0.0 | 0.3 | 0.8 | 3.3 | 1044.3 | 3.8 |
| unknown | 622 | 0.0 | 1.2 | 5.1 | 14.9 | 1256.9 | 15.2 |
| blocked | 542 | 0.0 | 2.8 | 4.7 | 11.5 | 183.9 | 10.4 |
| fail | 171 | 0.1 | 5.1 | 7.8 | 11.6 | 3609.0 | 36.2 |

## hub_reason

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| listed in <site>/cms-hpt.txt | 4504 | 0.0 | 0.3 | 0.8 | 3.3 | 1044.3 | 3.8 |
| <site> blocks automated requests (HTTP 403) | 445 | 0.0 | 1.9 | 5.1 | 11.8 | 167.6 | 9.8 |
| uncertain match | 177 | 0.0 | 1.7 | 8.2 | 15.9 | 171.2 | 11.7 |
| no cms-hpt.txt at the root of <site> | 137 | 0.2 | 4.6 | 7.3 | 10.8 | 3609.0 | 38.5 |
| <site>: refused automated access (HTTP 403) | 103 | 1.2 | 4.4 | 8.4 | 16.6 | 163.3 | 12.7 |
| hospital website not known yet | 87 | 0.0 | 0.0 | 0.0 | 0.0 | 3.4 | 0.3 |
| could not check: TLS certificate error | 59 | 0.0 | 0.6 | 3.0 | 16.4 | 153.2 | 14.4 |
| <site> blocks automated requests (HTTP 202) | 57 | 0.2 | 3.1 | 3.1 | 3.3 | 127.4 | 9.0 |
| <site>: refused automated access (HTTP 202) | 49 | 3.1 | 3.1 | 4.1 | 5.7 | 45.2 | 5.4 |
| <site>: no cms-hpt.txt (HTTP 404) | 35 | 2.1 | 2.8 | 5.0 | 7.5 | 41.5 | 7.2 |
| <site> blocks automated requests | 33 | 2.1 | 4.6 | 10.0 | 19.6 | 183.9 | 21.2 |
| could not check: timed out | 32 | 0.1 | 4.2 | 86.1 | 90.2 | 165.1 | 64.1 |
| its cms-hpt.txt lists this hospital, but the price file link returns HTTP 404 (checked wit | 32 | 0.1 | 6.5 | 8.9 | 14.8 | 174.7 | 28.1 |
| could not check | 17 | 0.1 | 0.3 | 1.2 | 8.3 | 38.9 | 6.9 |
| <site>: returned a web page instead of a text file | 17 | 1.0 | 4.7 | 10.0 | 12.0 | 48.6 | 13.6 |
| price file link answered HTTP 404 to a HEAD request | 14 | 7.2 | 23.6 | 36.2 | 43.8 | 57.2 | 33.4 |
| could not check: website address does not resolve | 13 | 3.0 | 3.0 | 4.4 | 8.8 | 18.0 | 6.6 |
| could not check: connection failed | 13 | 3.0 | 19.8 | 23.1 | 28.3 | 1256.9 | 125.1 |
| <site> blocks automated requests (HTTP 429) | 6 | 10.0 | 10.2 | 11.3 | 17.6 | 20.8 | 13.8 |
| listed in <site>/cms-hpt.txt, but its entry has no usable price-file link | 4 | 4.1 | 4.2 | 4.3 | 4.7 | 5.6 | 4.6 |
| chc.la blocks automated requests (HTTP 202) | 1 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 |
| <site>: rate-limited automated access (HTTP 429) | 1 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 | 3.0 |
| the website's cms-hpt.txt does not list this hospital | 1 | 13.5 | 13.5 | 13.5 | 13.5 | 13.5 | 13.5 |
| listed in prague.hospital/cms-hpt.txt | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| no cms-hpt.txt at the root of conchocounty.hospital | 1 | 3.8 | 3.8 | 3.8 | 3.8 | 3.8 | 3.8 |
| listed in coralvita.ai/cms-hpt.txt | 1 | 3.5 | 3.5 | 3.5 | 3.5 | 3.5 | 3.5 |
| listed in mhhs.healthcare/cms-hpt.txt | 1 | 2.4 | 2.4 | 2.4 | 2.4 | 2.4 | 2.4 |
| could not check: HTTP 522 | 1 | 84.7 | 84.7 | 84.7 | 84.7 | 84.7 | 84.7 |

## audit

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| confirmed | 3796 | 0.0 | 0.3 | 0.7 | 2.3 | 45.0 | 2.5 |
| couldn't check | 1406 | 0.0 | 0.0 | 3.2 | 8.8 | 3609.0 | 10.7 |
| found a different file | 324 | 3.2 | 6.3 | 10.2 | 20.5 | 1256.9 | 27.0 |
| file has a problem | 197 | 2.2 | 7.7 | 14.1 | 24.6 | 183.9 | 23.2 |
| no file found | 78 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| out of date | 41 | 4.2 | 6.0 | 8.7 | 18.3 | 36.6 | 12.7 |

## agrees

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| yes | 3861 | 0.0 | 0.3 | 0.7 | 3.0 | 1044.3 | 3.7 |
| (blank) | 1406 | 0.0 | 0.0 | 3.2 | 8.8 | 3609.0 | 10.7 |
| no | 575 | 0.0 | 2.0 | 7.0 | 15.4 | 1256.9 | 16.0 |

## detail

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| the Hub's file is readable and names this hospital | 3796 | 0.0 | 0.3 | 0.7 | 2.3 | 45.0 | 2.5 |
| no file on the Hub, website refused the crawler | 581 | 1.0 | 3.2 | 5.3 | 13.4 | 3609.0 | 19.0 |
| couldn't check: skipped: apps.para-hcfs.com did not answer 8 times earlier in this run | 307 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| no file on the Hub, the website review found | 304 | 0.0 | 0.0 | 6.5 | 13.6 | 1256.9 | 19.2 |
| couldn't check: zip: server did not say how big the file is, contents not listed | 124 | 1.1 | 2.1 | 5.6 | 14.6 | 28.2 | 8.9 |
| readable, but the file does not clearly name this hospital | 107 | 3.6 | 8.9 | 15.1 | 23.1 | 178.3 | 21.3 |
| couldn't check: zip: server ignores range requests, contents not listed | 103 | 1.2 | 1.6 | 4.3 | 8.3 | 29.4 | 6.5 |
| couldn't check: the end of the JSON file: the server would not send just the end | 99 | 1.4 | 3.5 | 5.8 | 25.4 | 50.1 | 14.3 |
| readable, but last updated over a year ago | 79 | 4.2 | 6.2 | 10.1 | 19.9 | 1044.3 | 29.7 |
| couldn't check: file link refused automated access | 64 | 0.1 | 0.2 | 0.4 | 1.0 | 6.5 | 0.9 |
| readable, but names another hospital | 59 | 4.0 | 8.1 | 11.2 | 19.6 | 130.9 | 17.3 |
| no: file link answers HTTP 404 | 53 | 4.1 | 7.8 | 13.5 | 33.1 | 174.7 | 29.2 |
| no: the link opens a web page, not a data file | 38 | 3.3 | 5.6 | 9.8 | 20.2 | 62.5 | 18.8 |
| couldn't check: skipped: intermountainhealthcare.org did not answer 2 times earlier in thi | 25 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| couldn't check: TLS certificate error | 23 | 0.3 | 0.5 | 0.7 | 2.8 | 7.2 | 1.9 |
| couldn't check: skipped: rca.elevatepfs.com did not answer 2 times earlier in this run | 16 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| couldn't check: zip: unreadable directory | 11 | 1.4 | 11.4 | 14.1 | 16.2 | 18.2 | 12.9 |
| couldn't check: skipped: linkprotect.cudasvc.com did not answer 2 times earlier in this ru | 10 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| no: Excel workbook | 8 | 6.6 | 9.6 | 10.8 | 16.7 | 20.8 | 12.7 |
| couldn't check: zip: end of file answered HTTP None, contents not listed | 8 | 1.0 | 3.5 | 11.6 | 14.7 | 16.1 | 9.5 |
| couldn't check: timed out | 6 | 30.4 | 34.7 | 42.1 | 42.2 | 42.2 | 38.5 |
| no: CSV, not the CMS template | 5 | 6.5 | 8.6 | 9.5 | 15.0 | 25.3 | 13.0 |
| couldn't check: zip: end of file answered HTTP 416, contents not listed | 5 | 16.1 | 16.4 | 16.5 | 17.4 | 18.2 | 16.9 |
| no: CSV with charges, not the CMS template | 3 | 4.7 | 6.5 | 8.3 | 9.5 | 10.7 | 7.9 |
| no: file link answers HTTP 522 | 2 | 25.5 | 29.7 | 34.0 | 38.2 | 42.4 | 34.0 |
| couldn't check: connection failed | 2 | 0.1 | 0.2 | 0.2 | 0.3 | 0.4 | 0.2 |
| couldn't check: skipped: urldefense.com did not answer 2 times earlier in this run | 2 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| couldn't check: skipped: apps.para-hcfs.com did not answer 7 times earlier in this run | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| couldn't check: zip: end of file answered HTTP 501, contents not listed | 1 | 1.1 | 1.1 | 1.1 | 1.1 | 1.1 | 1.1 |

## file_verdict

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| yes: CMS CSV template (tall) | 2258 | 0.0 | 0.3 | 0.9 | 4.1 | 1256.9 | 5.6 |
| yes: CMS CSV template (wide) | 1056 | 0.0 | 0.3 | 0.5 | 4.0 | 167.9 | 4.2 |
| yes: CMS JSON template | 913 | 0.1 | 0.4 | 1.1 | 4.1 | 171.2 | 3.6 |
| (blank) | 704 | 0.0 | 3.1 | 4.8 | 11.7 | 3609.0 | 17.1 |
| couldn't check: skipped: <site> did not answer 8 times earlier in this run | 307 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| couldn't check: zip: server did not say how big the file is, contents not listed | 124 | 1.1 | 2.1 | 5.6 | 14.6 | 28.2 | 8.9 |
| couldn't check: zip: server ignores range requests, contents not listed | 103 | 1.2 | 1.6 | 4.3 | 8.3 | 29.4 | 6.5 |
| couldn't check: the end of the JSON file: the server would not send just the end | 99 | 1.4 | 3.5 | 5.8 | 25.4 | 50.1 | 14.3 |
| couldn't check: file link refused automated access (HTTP 403) | 61 | 0.1 | 0.2 | 0.4 | 1.0 | 6.5 | 1.0 |
| couldn't check: skipped: <site> did not answer 2 times earlier in this run | 53 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| readable, but names another hospital | 43 | 4.0 | 8.1 | 11.4 | 22.0 | 64.2 | 16.5 |
| no: the link opens a web page, not a data file | 29 | 3.3 | 5.8 | 16.1 | 24.3 | 62.5 | 22.2 |
| couldn't check: SSLError: HTTPSConnectionPool(host='<site>', port=443): Max retries exceed | 23 | 0.3 | 0.5 | 0.7 | 2.8 | 7.2 | 1.9 |
| no: file link answers HTTP 404 | 16 | 5.4 | 7.8 | 12.3 | 20.0 | 174.7 | 33.2 |
| couldn't check: zip: unreadable directory | 11 | 1.4 | 11.4 | 14.1 | 16.2 | 18.2 | 12.9 |
| couldn't check: zip: end of file answered HTTP None, contents not listed | 8 | 1.0 | 3.5 | 11.6 | 14.7 | 16.1 | 9.5 |
| no: Excel workbook (.xlsx) | 6 | 6.6 | 9.6 | 13.4 | 17.0 | 20.8 | 13.5 |
| couldn't check: zip: end of file answered HTTP 416, contents not listed | 5 | 16.1 | 16.4 | 16.5 | 17.4 | 18.2 | 16.9 |
| no: CSV, not the CMS template | 4 | 6.5 | 8.1 | 11.8 | 17.6 | 25.3 | 13.8 |
| couldn't check: file link refused automated access (HTTP 202) | 3 | 0.2 | 0.2 | 0.3 | 0.3 | 0.3 | 0.3 |
| couldn't check: ConnectTimeout: HTTPConnectionPool(host='<site>', port=80): Max retries ex | 3 | 42.1 | 42.1 | 42.1 | 42.2 | 42.2 | 42.1 |
| yes: CMS CSV header, but the charge columns are not CMS's | 2 | 4.4 | 28.2 | 52.1 | 75.9 | 99.8 | 52.1 |
| couldn't check: ConnectionError: HTTPSConnectionPool(host='<site>', port=443): Read timed  | 2 | 30.4 | 30.8 | 31.3 | 31.8 | 32.2 | 31.3 |
| no: file link answers HTTP 522 | 2 | 25.5 | 29.7 | 34.0 | 38.2 | 42.4 | 34.0 |
| couldn't check: ConnectionError: HTTPSConnectionPool(host='<site>', port=443): Max retries | 2 | 0.1 | 0.2 | 0.2 | 0.3 | 0.4 | 0.2 |
| no: CSV with charges, not the CMS template | 2 | 4.7 | 6.2 | 7.7 | 9.2 | 10.7 | 7.7 |
| couldn't check: skipped: <site> did not answer 7 times earlier in this run | 1 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| couldn't check: zip: end of file answered HTTP 501, contents not listed | 1 | 1.1 | 1.1 | 1.1 | 1.1 | 1.1 | 1.1 |
| couldn't check: ConnectTimeout: HTTPSConnectionPool(host='<site>', port=443): Max retries  | 1 | 42.2 | 42.2 | 42.2 | 42.2 | 42.2 | 42.2 |

## website_verdict

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| (blank) | 4603 | 0.0 | 0.3 | 0.7 | 2.7 | 50.1 | 2.9 |
| blocked: check in a browser | 703 | 1.0 | 3.2 | 6.3 | 16.7 | 3609.0 | 20.3 |
| current website confirmed | 359 | 3.3 | 6.2 | 10.0 | 19.7 | 1256.9 | 25.6 |
| needs a person | 133 | 0.0 | 0.0 | 0.0 | 8.5 | 34.2 | 5.4 |
| better website found | 44 | 5.1 | 9.4 | 14.4 | 30.5 | 86.3 | 20.8 |

## requests

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 439 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 1 | 3666 | 0.0 | 0.3 | 0.5 | 2.0 | 45.0 | 2.1 |
| 2 | 351 | 1.0 | 2.4 | 5.4 | 14.6 | 50.1 | 10.0 |
| 3 | 237 | 1.3 | 2.1 | 4.2 | 11.8 | 42.8 | 8.7 |
| 4 | 174 | 1.0 | 2.2 | 5.2 | 25.0 | 91.9 | 15.0 |
| 5 | 30 | 2.1 | 4.1 | 6.3 | 9.7 | 13.6 | 7.1 |
| 6 | 196 | 2.9 | 3.1 | 3.2 | 4.4 | 3609.0 | 28.6 |
| 7 | 76 | 3.3 | 4.7 | 6.1 | 14.0 | 86.6 | 13.2 |
| 8 | 149 | 2.4 | 5.9 | 8.8 | 17.0 | 94.0 | 13.0 |
| 9 | 68 | 4.1 | 5.8 | 8.3 | 13.4 | 85.0 | 12.5 |
| 10 | 99 | 4.1 | 4.7 | 7.2 | 16.4 | 62.5 | 13.3 |
| 11-20 | 315 | 3.6 | 8.7 | 12.9 | 21.9 | 1256.9 | 27.4 |
| 21-50 | 42 | 11.0 | 19.2 | 23.9 | 47.5 | 1044.3 | 67.7 |

## sites_contacted

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 439 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 1 | 4315 | 0.0 | 0.3 | 0.9 | 3.3 | 62.5 | 3.5 |
| 2 | 495 | 1.0 | 3.1 | 4.7 | 11.4 | 3609.0 | 18.3 |
| 3 | 98 | 2.1 | 5.5 | 8.0 | 16.0 | 171.2 | 14.4 |
| 4 | 262 | 2.9 | 6.0 | 10.3 | 20.5 | 1256.9 | 24.3 |
| 5 | 94 | 2.4 | 5.2 | 8.8 | 16.4 | 165.1 | 16.2 |
| 6 | 51 | 4.2 | 8.9 | 15.4 | 27.9 | 174.7 | 28.7 |
| 7 | 48 | 3.6 | 7.1 | 10.7 | 19.1 | 183.9 | 18.2 |
| 8 | 18 | 8.7 | 13.6 | 17.9 | 20.2 | 44.4 | 18.9 |
| 9 | 8 | 9.1 | 11.6 | 17.5 | 36.9 | 1044.3 | 151.3 |
| 10 | 7 | 7.5 | 49.0 | 90.9 | 95.1 | 95.9 | 68.9 |
| 11-20 | 7 | 14.2 | 20.4 | 33.7 | 125.1 | 157.1 | 70.9 |

## most_requests_one_site

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 439 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 1 | 3666 | 0.0 | 0.3 | 0.5 | 2.0 | 45.0 | 2.1 |
| 2 | 565 | 1.0 | 2.6 | 6.1 | 17.1 | 91.9 | 12.2 |
| 3 | 733 | 2.0 | 3.2 | 5.4 | 11.5 | 3609.0 | 18.9 |
| 4 | 78 | 3.0 | 5.5 | 7.0 | 10.0 | 123.9 | 10.5 |
| 5 | 80 | 4.1 | 5.4 | 7.5 | 11.2 | 169.9 | 12.8 |
| 6 | 67 | 5.1 | 7.1 | 10.9 | 29.9 | 167.9 | 24.1 |
| 7 | 70 | 6.1 | 8.6 | 12.3 | 20.1 | 1256.9 | 35.0 |
| 8 | 34 | 7.1 | 8.8 | 14.6 | 19.5 | 46.4 | 17.1 |
| 9 | 20 | 8.2 | 10.5 | 16.4 | 24.1 | 44.4 | 18.6 |
| 10 | 21 | 9.0 | 10.7 | 18.8 | 58.2 | 62.5 | 28.9 |
| 11-20 | 65 | 10.1 | 16.4 | 20.9 | 30.0 | 183.9 | 34.0 |
| 21-50 | 4 | 23.5 | 24.9 | 28.5 | 34.0 | 41.1 | 30.4 |

## time_note

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| (blank) | 5007 | 0.0 | 0.3 | 0.8 | 3.1 | 10.0 | 2.0 |
| mostly waiting its turn for a busy site shared with other ho | 625 | 10.0 | 13.1 | 17.6 | 25.4 | 62.5 | 21.0 |
| a site didn't answer | 50 | 30.4 | 84.6 | 90.4 | 142.1 | 1044.3 | 121.2 |
| many requests | 45 | 10.0 | 11.5 | 19.4 | 27.2 | 129.2 | 29.9 |
| one slow request took most of the time | 44 | 10.1 | 17.9 | 21.8 | 28.3 | 3609.0 | 105.9 |
| 4 request | 23 | 10.0 | 16.6 | 22.8 | 27.1 | 41.0 | 22.6 |
| 2 request | 18 | 10.4 | 13.6 | 19.1 | 24.0 | 74.9 | 23.5 |
| 1 request | 10 | 10.1 | 10.8 | 15.9 | 30.2 | 49.9 | 22.0 |
| 3 request | 8 | 10.1 | 10.3 | 16.8 | 31.1 | 1256.9 | 173.6 |
| 5 request | 4 | 23.1 | 23.5 | 24.5 | 29.8 | 43.3 | 28.9 |
| 9 request | 1 | 19.5 | 19.5 | 19.5 | 19.5 | 19.5 | 19.5 |
| 7 request | 1 | 20.8 | 20.8 | 20.8 | 20.8 | 20.8 | 20.8 |
| 10 request | 1 | 11.9 | 11.9 | 11.9 | 11.9 | 11.9 | 11.9 |
| 12 request | 1 | 14.2 | 14.2 | 14.2 | 14.2 | 14.2 | 14.2 |
| 6 request | 1 | 10.7 | 10.7 | 10.7 | 10.7 | 10.7 | 10.7 |
| www.hendersonhospital.com kept sending very slowly | 1 | 149.3 | 149.3 | 149.3 | 149.3 | 149.3 | 149.3 |
| www.valleyhospital.net kept sending very slowly | 1 | 153.2 | 153.2 | 153.2 | 153.2 | 153.2 | 153.2 |
| www.springvalleyhospital.com kept sending very slowly | 1 | 157.1 | 157.1 | 157.1 | 157.1 | 157.1 | 157.1 |

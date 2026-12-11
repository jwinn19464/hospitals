# Audit time by category

5845 of 5845 hospitals have a time. Times are seconds per hospital.

## hub_status

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| pass | 4507 | 0.0 | 0.3 | 0.6 | 1.8 | 502.2 | 2.2 |
| unknown | 622 | 0.0 | 1.1 | 4.0 | 8.9 | 500.8 | 17.1 |
| blocked | 543 | 0.1 | 1.2 | 3.2 | 5.5 | 274.4 | 7.5 |
| fail | 173 | 0.1 | 4.0 | 6.3 | 10.2 | 3621.8 | 82.9 |

## hub_reason

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| listed in <site>/cms-hpt.txt | 4504 | 0.0 | 0.3 | 0.6 | 1.8 | 502.2 | 2.2 |
| <site> blocks automated requests (HTTP 403) | 446 | 0.1 | 1.0 | 3.2 | 5.1 | 248.3 | 5.3 |
| uncertain match | 177 | 0.0 | 1.1 | 5.0 | 10.9 | 253.6 | 9.9 |
| no cms-hpt.txt at the root of <site> | 139 | 0.1 | 3.8 | 5.8 | 9.5 | 3621.8 | 94.3 |
| <site>: refused automated access (HTTP 403) | 103 | 1.2 | 3.5 | 5.7 | 7.0 | 489.9 | 13.4 |
| hospital website not known yet | 87 | 0.0 | 0.0 | 0.0 | 0.0 | 3.1 | 0.2 |
| could not check: TLS certificate error | 59 | 0.1 | 0.6 | 3.4 | 9.6 | 124.2 | 10.1 |
| <site> blocks automated requests (HTTP 202) | 57 | 0.3 | 3.1 | 3.1 | 3.2 | 167.6 | 15.0 |
| <site>: refused automated access (HTTP 202) | 49 | 2.0 | 3.1 | 3.2 | 5.5 | 167.6 | 11.0 |
| <site>: no cms-hpt.txt (HTTP 404) | 35 | 1.2 | 2.2 | 4.2 | 7.2 | 25.8 | 5.6 |
| <site> blocks automated requests | 33 | 2.0 | 4.6 | 5.8 | 10.2 | 274.4 | 25.2 |
| could not check: timed out | 32 | 0.1 | 3.9 | 200.7 | 247.1 | 281.8 | 148.4 |
| its cms-hpt.txt lists this hospital, but the price file link returns HTTP 404 (checked wit | 32 | 0.1 | 6.5 | 8.9 | 15.5 | 258.3 | 38.2 |
| could not check | 17 | 0.1 | 0.3 | 1.2 | 2.0 | 12.0 | 2.4 |
| <site>: returned a web page instead of a text file | 17 | 1.4 | 3.3 | 5.3 | 7.6 | 58.6 | 11.0 |
| price file link answered HTTP 404 to a HEAD request | 14 | 7.1 | 10.7 | 16.1 | 17.7 | 20.1 | 14.7 |
| could not check: website address does not resolve | 13 | 3.0 | 3.2 | 5.2 | 8.9 | 18.3 | 6.5 |
| could not check: connection failed | 13 | 2.1 | 9.4 | 11.7 | 16.7 | 500.8 | 59.8 |
| <site> blocks automated requests (HTTP 429) | 6 | 1.2 | 1.6 | 2.6 | 5.4 | 10.6 | 4.1 |
| listed in <site>/cms-hpt.txt, but its entry has no usable price-file link | 4 | 4.2 | 4.3 | 4.4 | 4.8 | 5.5 | 4.6 |
| chc.la blocks automated requests (HTTP 202) | 1 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 |
| <site>: rate-limited automated access (HTTP 429) | 1 | 3.2 | 3.2 | 3.2 | 3.2 | 3.2 | 3.2 |
| could not check: HTTP 522 | 1 | 80.5 | 80.5 | 80.5 | 80.5 | 80.5 | 80.5 |
| the website's cms-hpt.txt does not list this hospital | 1 | 7.5 | 7.5 | 7.5 | 7.5 | 7.5 | 7.5 |
| listed in prague.hospital/cms-hpt.txt | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| no cms-hpt.txt at the root of conchocounty.hospital | 1 | 3.8 | 3.8 | 3.8 | 3.8 | 3.8 | 3.8 |
| listed in coralvita.ai/cms-hpt.txt | 1 | 3.4 | 3.4 | 3.4 | 3.4 | 3.4 | 3.4 |
| listed in mhhs.healthcare/cms-hpt.txt | 1 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 | 0.2 |

## audit

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| confirmed | 3767 | 0.0 | 0.3 | 0.5 | 1.0 | 42.8 | 1.2 |
| couldn't check | 1372 | 0.1 | 1.1 | 2.3 | 4.6 | 513.3 | 8.0 |
| found a different file | 339 | 2.2 | 5.2 | 8.0 | 11.8 | 3621.8 | 51.1 |
| file has a problem | 248 | 2.3 | 7.6 | 11.8 | 18.4 | 274.4 | 24.3 |
| no file found | 78 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| out of date | 41 | 4.1 | 6.1 | 9.0 | 15.7 | 28.4 | 11.8 |

## agrees

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| yes | 3837 | 0.0 | 0.3 | 0.5 | 1.2 | 502.2 | 2.5 |
| (blank) | 1372 | 0.1 | 1.1 | 2.3 | 4.6 | 513.3 | 8.0 |
| no | 636 | 0.0 | 1.0 | 5.2 | 10.6 | 3621.8 | 29.4 |

## detail

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| the Hub's file is readable and names this hospital | 3767 | 0.0 | 0.3 | 0.5 | 1.0 | 42.8 | 1.2 |
| no file on the Hub, website refused the crawler | 567 | 1.1 | 3.1 | 3.9 | 6.6 | 513.3 | 15.8 |
| couldn't check: TLS certificate error | 333 | 0.2 | 0.3 | 0.3 | 1.0 | 3.4 | 0.7 |
| no file on the Hub, the website review found | 321 | 0.0 | 2.4 | 5.1 | 8.9 | 3621.8 | 50.9 |
| couldn't check: zip: server did not say how big the file is, contents not listed | 125 | 1.1 | 1.2 | 2.1 | 5.0 | 8.0 | 3.3 |
| couldn't check: zip: server ignores range requests, contents not listed | 124 | 1.2 | 1.5 | 2.0 | 3.1 | 19.9 | 3.0 |
| no: file link answers HTTP 404 | 106 | 4.4 | 8.6 | 11.2 | 16.6 | 258.3 | 20.6 |
| readable, but the file does not clearly name this hospital | 104 | 3.9 | 8.4 | 11.5 | 18.2 | 262.7 | 19.9 |
| couldn't check: the end of the JSON file: the server would not send just the end | 102 | 1.4 | 1.6 | 2.8 | 3.9 | 13.2 | 3.3 |
| readable, but last updated over a year ago | 79 | 4.1 | 6.2 | 9.7 | 12.4 | 502.2 | 17.1 |
| couldn't check: file link refused automated access | 62 | 0.1 | 0.2 | 0.4 | 0.9 | 3.1 | 0.7 |
| readable, but names another hospital | 58 | 3.1 | 7.0 | 9.3 | 14.0 | 180.6 | 17.7 |
| no: the link opens a web page, not a data file | 38 | 2.7 | 5.7 | 8.6 | 20.9 | 173.3 | 19.7 |
| couldn't check: timed out | 11 | 30.6 | 30.9 | 33.0 | 42.1 | 42.3 | 36.4 |
| couldn't check: zip: unreadable directory | 11 | 1.6 | 3.3 | 3.9 | 4.2 | 5.2 | 3.7 |
| no: Excel workbook | 8 | 5.7 | 9.4 | 11.4 | 14.8 | 18.5 | 11.8 |
| couldn't check: zip: end of file answered HTTP None, contents not listed | 8 | 1.0 | 1.0 | 1.6 | 2.2 | 3.1 | 1.8 |
| couldn't check: connection failed | 7 | 0.1 | 0.3 | 0.4 | 5.6 | 35.7 | 6.9 |
| no: CSV, not the CMS template | 5 | 6.6 | 8.2 | 8.7 | 14.2 | 25.2 | 12.6 |
| couldn't check: zip: end of file answered HTTP 416, contents not listed | 5 | 1.1 | 1.3 | 3.0 | 3.8 | 4.0 | 2.6 |
| no: CSV with charges, not the CMS template | 3 | 8.5 | 10.2 | 12.0 | 37.8 | 63.6 | 28.0 |
| couldn't check: zip: end of file answered HTTP 501, contents not listed | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |

## file_verdict

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| yes: CMS CSV template (tall) | 2226 | 0.0 | 0.3 | 0.7 | 2.0 | 3621.8 | 8.4 |
| yes: CMS CSV template (wide) | 1069 | 0.0 | 0.3 | 0.4 | 2.0 | 255.9 | 3.0 |
| yes: CMS JSON template | 916 | 0.0 | 0.3 | 0.7 | 1.1 | 253.6 | 1.9 |
| (blank) | 692 | 0.0 | 2.1 | 3.5 | 6.6 | 513.3 | 15.2 |
| couldn't check: SSLError: HTTPSConnectionPool(host='<site>', port=443): Max retries exceed | 333 | 0.2 | 0.3 | 0.3 | 1.0 | 3.4 | 0.7 |
| couldn't check: zip: server did not say how big the file is, contents not listed | 125 | 1.1 | 1.2 | 2.1 | 5.0 | 8.0 | 3.3 |
| couldn't check: zip: server ignores range requests, contents not listed | 124 | 1.2 | 1.5 | 2.0 | 3.1 | 19.9 | 3.0 |
| couldn't check: the end of the JSON file: the server would not send just the end | 102 | 1.4 | 1.6 | 2.8 | 3.9 | 13.2 | 3.3 |
| no: file link answers HTTP 404 | 67 | 5.1 | 8.9 | 11.3 | 16.2 | 258.3 | 19.7 |
| couldn't check: file link refused automated access (HTTP 403) | 60 | 0.1 | 0.2 | 0.4 | 0.9 | 3.1 | 0.7 |
| readable, but names another hospital | 42 | 3.1 | 6.8 | 9.1 | 14.1 | 180.6 | 17.3 |
| no: the link opens a web page, not a data file | 30 | 2.7 | 6.2 | 10.2 | 23.5 | 173.3 | 22.5 |
| couldn't check: zip: unreadable directory | 11 | 1.6 | 3.3 | 3.9 | 4.2 | 5.2 | 3.7 |
| couldn't check: zip: end of file answered HTTP None, contents not listed | 8 | 1.0 | 1.0 | 1.6 | 2.2 | 3.1 | 1.8 |
| no: Excel workbook (.xlsx) | 6 | 6.6 | 10.6 | 12.8 | 16.1 | 18.5 | 12.9 |
| couldn't check: ConnectionError: HTTPSConnectionPool(host='<site>', port=443): Read timed  | 6 | 30.6 | 30.8 | 30.9 | 32.5 | 33.0 | 31.5 |
| couldn't check: RetryError: HTTPSConnectionPool(host='<site>', port=443): Max retries exce | 5 | 0.2 | 0.4 | 0.4 | 10.6 | 35.7 | 9.5 |
| couldn't check: zip: end of file answered HTTP 416, contents not listed | 5 | 1.1 | 1.3 | 3.0 | 3.8 | 4.0 | 2.6 |
| no: CSV, not the CMS template | 4 | 6.6 | 8.2 | 11.4 | 16.9 | 25.2 | 13.7 |
| couldn't check: ConnectTimeout: HTTPConnectionPool(host='<site>', port=80): Max retries ex | 4 | 42.1 | 42.1 | 42.1 | 42.1 | 42.2 | 42.1 |
| yes: CMS CSV header, but the charge columns are not CMS's | 2 | 4.4 | 47.2 | 90.0 | 132.7 | 175.5 | 90.0 |
| couldn't check: file link refused automated access (HTTP 202) | 2 | 0.2 | 0.2 | 0.2 | 0.3 | 0.3 | 0.2 |
| couldn't check: ConnectionError: HTTPSConnectionPool(host='<site>', port=443): Max retries | 2 | 0.1 | 0.2 | 0.3 | 0.5 | 0.6 | 0.3 |
| no: CSV with charges, not the CMS template | 2 | 12.0 | 24.9 | 37.8 | 50.7 | 63.6 | 37.8 |
| couldn't check: zip: end of file answered HTTP 501, contents not listed | 1 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 | 1.0 |
| couldn't check: ConnectTimeout: HTTPSConnectionPool(host='<site>', port=443): Max retries  | 1 | 42.3 | 42.3 | 42.3 | 42.3 | 42.3 | 42.3 |

## website_verdict

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| (blank) | 4556 | 0.0 | 0.3 | 0.5 | 1.3 | 42.8 | 1.4 |
| blocked: check in a browser | 696 | 1.1 | 3.1 | 4.8 | 8.0 | 3610.5 | 23.9 |
| current website confirmed | 411 | 2.2 | 5.5 | 8.7 | 14.2 | 3621.8 | 35.9 |
| needs a person | 134 | 0.0 | 0.0 | 0.0 | 8.2 | 28.3 | 4.6 |
| better website found | 48 | 4.0 | 8.5 | 10.4 | 14.9 | 217.2 | 18.3 |

## requests

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 78 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 1 | 4005 | 0.0 | 0.3 | 0.4 | 1.0 | 42.8 | 1.1 |
| 2 | 376 | 1.0 | 1.5 | 2.2 | 4.0 | 19.9 | 3.2 |
| 3 | 187 | 1.2 | 2.0 | 2.1 | 4.2 | 11.7 | 3.7 |
| 4 | 185 | 1.1 | 1.5 | 2.2 | 4.1 | 200.9 | 9.8 |
| 5 | 19 | 2.3 | 3.2 | 4.3 | 7.5 | 240.9 | 17.7 |
| 6 | 192 | 2.7 | 3.1 | 3.2 | 4.2 | 281.8 | 11.2 |
| 7 | 74 | 3.2 | 4.6 | 5.7 | 7.0 | 63.6 | 7.2 |
| 8 | 156 | 2.5 | 4.0 | 5.8 | 7.4 | 3610.5 | 31.6 |
| 9 | 72 | 4.1 | 5.7 | 7.5 | 9.8 | 247.2 | 15.3 |
| 10 | 111 | 3.8 | 4.8 | 6.8 | 13.1 | 489.9 | 25.9 |
| 11-20 | 352 | 3.7 | 8.1 | 11.1 | 17.0 | 3621.8 | 37.2 |
| 21-50 | 38 | 11.1 | 17.3 | 21.6 | 56.1 | 3621.0 | 159.2 |

## sites_contacted

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 78 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 1 | 4624 | 0.0 | 0.3 | 0.6 | 1.4 | 42.8 | 1.5 |
| 2 | 511 | 1.1 | 3.1 | 3.5 | 8.0 | 513.3 | 12.3 |
| 3 | 100 | 2.2 | 5.5 | 6.8 | 11.5 | 3610.5 | 48.7 |
| 4 | 273 | 2.8 | 4.7 | 6.3 | 10.1 | 500.8 | 23.9 |
| 5 | 107 | 2.5 | 5.3 | 8.9 | 11.8 | 260.5 | 18.6 |
| 6 | 56 | 3.8 | 7.2 | 10.6 | 17.0 | 256.7 | 29.9 |
| 7 | 55 | 3.7 | 6.2 | 9.2 | 13.2 | 3621.8 | 146.6 |
| 8 | 17 | 7.1 | 11.3 | 16.4 | 24.5 | 180.6 | 28.5 |
| 9 | 9 | 6.8 | 10.3 | 12.9 | 24.8 | 502.2 | 74.2 |
| 10 | 7 | 6.6 | 89.8 | 170.6 | 250.1 | 251.0 | 158.3 |
| 11-20 | 8 | 15.7 | 18.3 | 56.2 | 90.4 | 92.2 | 54.7 |

## most_requests_one_site

| Category | Hospitals | Min | Q1 | Median | Q3 | Max | Mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 78 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |
| 1 | 4005 | 0.0 | 0.3 | 0.4 | 1.0 | 42.8 | 1.1 |
| 2 | 605 | 1.0 | 1.5 | 2.5 | 4.7 | 200.9 | 5.4 |
| 3 | 658 | 2.0 | 3.1 | 4.2 | 6.6 | 502.2 | 15.5 |
| 4 | 88 | 3.1 | 5.5 | 6.7 | 9.3 | 123.5 | 8.9 |
| 5 | 100 | 4.1 | 5.8 | 7.7 | 10.5 | 3610.5 | 50.3 |
| 6 | 81 | 5.0 | 7.6 | 10.5 | 16.5 | 255.9 | 20.7 |
| 7 | 85 | 6.0 | 8.6 | 11.6 | 17.1 | 251.3 | 20.4 |
| 8 | 37 | 7.1 | 8.8 | 11.9 | 16.2 | 3621.0 | 115.4 |
| 9 | 25 | 8.1 | 11.5 | 16.9 | 24.0 | 3621.8 | 182.2 |
| 10 | 17 | 9.0 | 10.3 | 13.0 | 16.2 | 253.6 | 27.7 |
| 11-20 | 62 | 10.1 | 14.9 | 18.9 | 25.2 | 513.3 | 43.2 |
| 21-50 | 4 | 23.6 | 24.8 | 28.4 | 34.7 | 43.7 | 31.1 |

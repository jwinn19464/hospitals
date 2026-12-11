# Hub audit: 650 hospitals checked

Rows: the Hub's status. Columns: what the audit found.

| Hub status | confirmed | out of date | found a different file | file has a problem | no file found | couldn't check | exempt | total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| blocked | 0 | 0 | 24 | 9 | 0 | 54 | 0 | 87 |
| fail | 0 | 0 | 30 | 23 | 0 | 27 | 0 | 80 |
| pass | 63 | 24 | 54 | 108 | 0 | 39 | 0 | 288 |
| unknown | 1 | 3 | 85 | 57 | 0 | 49 | 0 | 195 |

Agrees with the Hub: 230. Disagrees: 251. Can't say: 169.


## Kinds of file problems

- 58 × no: file link answers HTTP 404
- 48 × readable, but the file does not clearly name this hospital
- 31 × no file on the Hub, the website review found
- 28 × readable, but names another hospital
- 22 × no: the link opens a web page, not a data file
- 5 × no: Excel workbook
- 3 × no: CSV, not the CMS template
- 2 × no: CSV with charges, not the CMS template

## Why some couldn't be checked

- 125 × no file on the Hub, website refused the crawler
- 11 × couldn't check: timed out
- 11 × couldn't check: zip: server did not say how big the file is, contents not listed
- 8 × couldn't check: the end of the JSON file: the server would not send just the end
- 8 × couldn't check: zip: server ignores range requests, contents not listed
- 4 × readable, but the file does not clearly name this hospital
- 2 × readable, but names another hospital

## Hub passes, but no good file for this hospital: 108

- 042008 Arkansas Extended Care Hospital-Ft Smith (AR), Hub pass: no: Excel workbook (.xlsx); CMS requires its CSV or JSON template
- 030037 Honorhealth Tempe Medical Center (AZ), Hub pass: readable, but the file does not clearly name this hospital: HonorHealth Florence Medical Center
- 033045 Reunion Rehabilitation Hospital Peoria Llc (AZ), Hub pass: no: the link opens a web page, not a data file
- 033043 Reunion Rehabilitation Hospital Phoenix Llc (AZ), Hub pass: no: the link opens a web page, not a data file
- 054078 Aurora Las Encinas (CA), Hub pass: no: CSV, not the CMS template
- 054083 Kedren Community Mental Health Center (CA), Hub pass: readable, but the file does not clearly name this hospital: Kedren Community Health Center, Inc.
- 050115 Palomar Health Downtown Campus (CA), Hub pass: no: the link opens a web page, not a data file; the website review found https://hospitalpricedisclosure.com/Download.aspx?pxi=TeRmqVv6zqH12Bs0PUR7KA*-* (readable, but na
- 063036 Central Park Rehabilitation Hospital (CO), Hub pass: no: the link opens a web page, not a data file
- 061308 San Luis Valley Health Conejos County Hospital (CO), Hub pass: readable, but the file does not clearly name this hospital: San Luis Valley Health / San Luis CCH; the website review found https://sanluis.pt.panaceainc.com/MRFDownload/
- 063038 Inverness Rehabilitation Hospital (CO), Hub pass: no: the link opens a web page, not a data file
- 060100 The Medical Center Of Aurora & South Hospital (CO), Hub pass: readable, but the file does not clearly name this hospital: Aurora St Lukes South Shore of Aurora Health Care Metro Inc / Aurora St. Luke's 
- 070008 Johnson Memorial Hospital (CT), Hub pass: no: file link answers HTTP 404
- 070016 Saint Mary's Hospital (CT), Hub pass: no: file link answers HTTP 404
- 070002 St Francis Hospital & Medical Center (CT), Hub pass: no: file link answers HTTP 404
- 080003 St Francis Hospital (DE), Hub pass: no: file link answers HTTP 404
- 102009 Kindred Hospital-Bay Area-Tampa (FL), Hub pass: readable, but the file does not clearly name this hospital: Kindred Hospital Bay Area - St. Petersburg; the website review found https://hospitalpricedisclosure.com/downl
- 113300 Athur M Blank Hospital (GA), Hub pass: no: the link opens a web page, not a data file; the website review found https://www.choa.org/-/media/Files/Childrens/billing/standard-charges/2026/204144787_childrens-he
- 111314 Lifebrite Community Hospital Of Early (GA), Hub pass: no: Excel workbook (.xlsx); CMS requires its CSV or JSON template
- 111329 St Marys Good Samaritan Hospital (GA), Hub pass: no: file link answers HTTP 404
- 161331 Mercy Medical Center-New Hampton (IA), Hub pass: no: file link answers HTTP 404
- 161377 Mercyone Centerville Medical Center (IA), Hub pass: no: file link answers HTTP 404
- 160080 Mercyone Clinton Medical Center (IA), Hub pass: no: file link answers HTTP 404
- 160083 Mercyone Des Moines Medical Center (IA), Hub pass: no: file link answers HTTP 404
- 160069 Mercyone Dubuque Medical Center (IA), Hub pass: no: file link answers HTTP 404
- 161378 Mercyone Dyersville Medical Center (IA), Hub pass: no: file link answers HTTP 404
- ... and 83 more in audit.csv

## Hub doesn't pass, but the audit found a readable file for this hospital: 143

- 010781 J Paul Jones Hospital (AL), Hub fail: the Hub lists no price file; the website review found https://jpauljones.pt.panaceainc.com/MRFDownload/jpauljones/jpauljones
- 012008 Select Specialty Hospital - Birmingham (AL), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/pricing-transparency/critical-illness-recovery/25-1813128_Select_Specialty_Hospi
- 040001 Siloam Springs Regional Hospital (AR), Hub unknown: readable, but names another hospital: Freeman Neosho Hospital; the website review found https://www.freemanhealth.com/wp-content/uploads/263635210_siloam-springs-regional
- 040022 Northwest Medical Center-Springdale (AR), Hub unknown: readable, but names another hospital: Freeman Health System - Freeman West; the website review found https://www.freemanhealth.com/wp-content/uploads/205896848_northwest-
- 040088 South Arkansas Regional Hospital Llc (AR), Hub fail: no: file link answers HTTP 404; the website review found https://app-bhns01saas32d4fp001.cms.optimizely.com/globalassets/documents/hospital-charges/710236856_bhmc-eldorad
- 033049 Banner Rehabilitation Hospital - Tucson (AZ), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/Pricing-Transparency/inpatient-rehabilitation/93-1340330_Select_Medical_Rehab_Ho
- 033042 Banner Rehabilitation Hospital-West (AZ), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/Pricing-Transparency/inpatient-rehabilitation/82-3481322_banner_rehab_hospital-w
- 034034 Destiny Springs Healthcare (AZ), Hub fail: no: file link answers HTTP 404; the website review found https://www.destinyspringshealthcare.com/_files/ugd/579823_eb7db2b89803407a90b9c18a5c9c739f.csv?dn=81-4160201_Des
- 030153 East Valley Er & Hospital (AZ), Hub fail: no: file link answers HTTP 404; the website review found https://eastvalleyhospital.com/wp-content/uploads/2026/08/ev_standard_charges_862195601_east-valley-hospital-llc_
- 032005 Select Specialty Hospital Arizona (AZ), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/pricing-transparency/critical-illness-recovery/25-1813117_Select_Specialty_Hospi
- 053306 Children's Hospital At Mission (CA), Hub fail: no: file link answers HTTP 404; the website review found https://choc.org/files/charges/330528802_Childrens-Hospital-at-Mission_MRF.csv
- 053304 Children's Hospital Of Orange County (CA), Hub fail: no: file link answers HTTP 404; the website review found https://choc.org/files/charges/952321786_Childrens-Hospital-of-Orange_MRF.csv
- 050668 Laguna Honda Hospital & Rehabilitation Center (CA), Hub unknown: the Hub lists no price file; the website review found https://lagunahonda.sf.gov/documents/61505/946000417_laguna-honda-hospital--rehabilitation-center_standardcharges.cs
- 050587 Loma Linda University Medical Center East Campus H (CA), Hub fail: the Hub lists no price file; the website review found https://pricetransparency.healthcare/llu-mc/charges/export
- 050778 Loma Linda University Children's Hospital (CA), Hub fail: the Hub lists no price file; the website review found https://pricetransparency.healthcare/llu-mc/charges/export
- 050327 Loma Linda University Medical Center (CA), Hub fail: the Hub lists no price file; the website review found https://pricetransparency.healthcare/llu-bmc/charges/export
- 050770 Loma Linda University Medical Center-Murrieta (CA), Hub fail: the Hub lists no price file; the website review found https://pricetransparency.healthcare/llu-murrieta/charges/export
- 050038 Santa Clara Valley Medical Center (CA), Hub unknown: the Hub lists no price file; the website review found https://stgenhospital.blob.core.windows.net/services/pricefile/946000533_santa-clara-valley-medical-center_standardc
- 053301 Ucsf Benioff Children's Hospital Oakland (CA), Hub unknown: readable, but the file does not clearly name this hospital: Ucsf Medical Center; the website review found https://app.box.com/index.php?rm=box_download_shared_file&shared
- 050457 Ucsf Health Stanyan Hospital (CA), Hub unknown: readable, but names another hospital: Saint Francis Memorial Hospital; the website review found https://app.box.com/index.php?rm=box_download_shared_file&shared_name=xsx8
- 064030 West Pines Behavioral Hospital (CO), Hub fail: the Hub lists no price file; the website review found https://www.westpinesbehavioral.com/wp-content/uploads/pricing/2026/644/87-3232965_Acadia-SCL-Health-JV-LLC_standard
- 104059 Eastside Psychiatric Hospital (FL), Hub unknown: no: file link answers HTTP 404; the website review found https://apalacheecenter.org/wp-content/uploads/2026/03/591162148_Eastside-Psychiatric-Hospital_standardcharges44.
- 104087 North Port Behavioral Health (FL), Hub fail: the Hub lists no price file; the website review found https://www.northportbehavioral.com/wp-content/uploads/pricing/2026/646/88-0599082_North-Port-Behavioral-Hospital-LL
- 093300 Children's National Hospital (DC), Hub unknown: the Hub lists no price file; the website review found https://stronger.childrensnational.org/files/530196580_childrens-national-hospital_standardcharges.csv
- 100025 Sacred Heart Hospital (FL), Hub blocked: the Hub lists no price file; the website review found https://healthcare.ascension.org/-/media/project/ascension/healthcare/price-transparency-files/fl-csv/590634434_sacr
- ... and 118 more in audit.csv

## Hub's file link should change (another hospital's, a web page, ...): a good file found elsewhere: 193

- 010169 Atmore Community Hospital (AL), Hub pass: readable, but last updated 619 days ago (2025-04-01); the website review found https://www.atmorehealth.org/docs/631143638_atmore-community-hospital_standardcharges.csv
- 010023 Baptist Medical Center South (AL), Hub pass: readable, but names another hospital: THE HEALTH CARE AUTHORITY FOR BAPTIST HEALTH / Montgomery Cancer Center; the website review found https://baptistfirst.pt.panaceainc
- 010058 Bibb Medical Center (AL), Hub pass: readable, but last updated 405 days ago (11/01/2025); the website review found https://www.bibbmedicalcenter.com/_files/ugd/7e0044_cfc8941aea9f4e33a01d9d33599258da.csv?dn
- 010781 J Paul Jones Hospital (AL), Hub fail: the Hub lists no price file; the website review found https://jpauljones.pt.panaceainc.com/MRFDownload/jpauljones/jpauljones
- 012008 Select Specialty Hospital - Birmingham (AL), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/pricing-transparency/critical-illness-recovery/25-1813128_Select_Specialty_Hospi
- 040001 Siloam Springs Regional Hospital (AR), Hub unknown: readable, but names another hospital: Freeman Neosho Hospital; the website review found https://www.freemanhealth.com/wp-content/uploads/263635210_siloam-springs-regional
- 040022 Northwest Medical Center-Springdale (AR), Hub unknown: readable, but names another hospital: Freeman Health System - Freeman West; the website review found https://www.freemanhealth.com/wp-content/uploads/205896848_northwest-
- 040088 South Arkansas Regional Hospital Llc (AR), Hub fail: no: file link answers HTTP 404; the website review found https://app-bhns01saas32d4fp001.cms.optimizely.com/globalassets/documents/hospital-charges/710236856_bhmc-eldorad
- 033049 Banner Rehabilitation Hospital - Tucson (AZ), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/Pricing-Transparency/inpatient-rehabilitation/93-1340330_Select_Medical_Rehab_Ho
- 033042 Banner Rehabilitation Hospital-West (AZ), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/Pricing-Transparency/inpatient-rehabilitation/82-3481322_banner_rehab_hospital-w
- 034034 Destiny Springs Healthcare (AZ), Hub fail: no: file link answers HTTP 404; the website review found https://www.destinyspringshealthcare.com/_files/ugd/579823_eb7db2b89803407a90b9c18a5c9c739f.csv?dn=81-4160201_Des
- 030153 East Valley Er & Hospital (AZ), Hub fail: no: file link answers HTTP 404; the website review found https://eastvalleyhospital.com/wp-content/uploads/2026/08/ev_standard_charges_862195601_east-valley-hospital-llc_
- 032005 Select Specialty Hospital Arizona (AZ), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/pricing-transparency/critical-illness-recovery/25-1813117_Select_Specialty_Hospi
- 034025 The Healing Place (AZ), Hub pass: readable, but last updated 402 days ago (11/4/2025); the website review found https://www.polarahealth.com/s/860206928_the-healing-place_standardchargescsv.csv
- 054158 Aliso Ridge Behavioral Health, Llc (CA), Hub pass: readable, but last updated 630 days ago (2025-03-21); the website review found https://www.ocspecialtyhealth.com/wp-content/uploads/2026/04/811504286_Aliso_Ridge_Behavior
- 053306 Children's Hospital At Mission (CA), Hub fail: no: file link answers HTTP 404; the website review found https://choc.org/files/charges/330528802_Childrens-Hospital-at-Mission_MRF.csv
- 053304 Children's Hospital Of Orange County (CA), Hub fail: no: file link answers HTTP 404; the website review found https://choc.org/files/charges/952321786_Childrens-Hospital-of-Orange_MRF.csv
- 050057 Kaweah Health Medical Center (CA), Hub pass: readable, but the file does not clearly name this hospital: Kaweah Health Mental Health Hospital; the website review found https://www.kaweahhealth.org/sites/default/file
- 050138 Kaiser Foundation Hospital - Los Angeles (CA), Hub pass: readable, but the file does not clearly name this hospital: KAISER FOUNDATION HOSPITAL - WEST LA / WEST LOS ANGELES MEDICAL CENTER; the website review found https://healt
- 050668 Laguna Honda Hospital & Rehabilitation Center (CA), Hub unknown: the Hub lists no price file; the website review found https://lagunahonda.sf.gov/documents/61505/946000417_laguna-honda-hospital--rehabilitation-center_standardcharges.cs
- 050587 Loma Linda University Medical Center East Campus H (CA), Hub fail: the Hub lists no price file; the website review found https://pricetransparency.healthcare/llu-mc/charges/export
- 050778 Loma Linda University Children's Hospital (CA), Hub fail: the Hub lists no price file; the website review found https://pricetransparency.healthcare/llu-mc/charges/export
- 050327 Loma Linda University Medical Center (CA), Hub fail: the Hub lists no price file; the website review found https://pricetransparency.healthcare/llu-bmc/charges/export
- 050770 Loma Linda University Medical Center-Murrieta (CA), Hub fail: the Hub lists no price file; the website review found https://pricetransparency.healthcare/llu-murrieta/charges/export
- 050038 Santa Clara Valley Medical Center (CA), Hub unknown: the Hub lists no price file; the website review found https://stgenhospital.blob.core.windows.net/services/pricefile/946000533_santa-clara-valley-medical-center_standardc
- ... and 168 more in audit.csv

## Out of date (last updated over a year ago): 27

- 040002 Johnson Regional Medical Center (AR), Hub pass: readable, but last updated 381 days ago (11/25/2025); the website review found no newer file
- 010126 Troy Regional Medical Center (AL), Hub pass: readable, but last updated 710 days ago (12/31/2024); the website review found no newer file
- 034035 Avenir Behavioral Health Center (AZ), Hub pass: readable, but last updated 437 days ago (9/30/2025); the website review found no newer file
- 110025 Southeast Georgia Health System- Brunswick Campus (GA), Hub pass: readable, but last updated 709 days ago (1/1/2025); the website review found no newer file
- 110146 Southeast Georgia Health System- Camden Campus (GA), Hub pass: readable, but last updated 682 days ago (1/28/2025); the website review found no newer file
- 140084 Vista Medical Center East (IL), Hub pass: readable, but last updated 620 days ago (3/31/2025); the website review found no newer file
- 170183 Kansas Surgery & Recovery Center (KS), Hub pass: readable, but last updated 626 days ago (3/25/2025); the website review found no newer file
- 194112 Beacon Behavioral Hospital - Central (LA), Hub pass: readable, but last updated 436 days ago (10/1/2025); the website review found no newer file
- 194102 Beacon Behavioral Hospital, Llc (LA), Hub pass: readable, but last updated 436 days ago (10/1/2025); the website review found no newer file
- 194084 Beacon Behavioral Hospital- New Orleans, Llc (LA), Hub pass: readable, but last updated 436 days ago (10/1/2025); the website review found no newer file
- 194080 Beacon Behavioral Hospital - Northshore, Llc (LA), Hub unknown: readable, but last updated 436 days ago (10/1/2025); the website review found no newer file
- 213300 Mount Washington Pediatric Hospital (MD), Hub pass: readable, but last updated 401 days ago (11/5/2025); the website review found no newer file
- 261340 Mosaic Medical Center - Maryville (MO), Hub unknown: readable, but last updated 441 days ago (2025-09-26); the website review found no newer file
- 261328 Mosaic Medical Center Albany (MO), Hub unknown: readable, but last updated 441 days ago (2025-09-26); the website review found no newer file
- 290779 Boulder City Hospital (NV), Hub pass: readable, but last updated 437 days ago (9/30/2025); the website review found no newer file
- 290039 Mountainview Hospital (NV), Hub pass: readable, but last updated 801 days ago (2024-10-01); the website review found no newer file
- 291304 Pershing General Hospital (NV), Hub pass: readable, but last updated 787 days ago (10/15/2024); the website review found no newer file
- 290003 Sunrise Hospital And Medical Center (NV), Hub pass: readable, but last updated 801 days ago (2024-10-01); the website review found no newer file
- 361313 Ohiohealth Morrow County Hospital (OH), Hub pass: readable, but last updated 415 days ago (2025-10-22); the website review found no newer file
- 374021 Parkside, Inc (OK), Hub pass: readable, but last updated 381 days ago (11/25/2025); the website review found no newer file
- 393304 Children's Home Of Pittsburgh (PA), Hub pass: readable, but last updated 385 days ago (11/21/2025); the website review found no newer file
- 390237 Regional Hospital Of Scranton (PA), Hub pass: readable, but last updated 739 days ago (2024-12-02); the website review found no newer file
- 420030 Colleton Medical Center (SC), Hub pass: readable, but last updated 801 days ago (2024-10-01); the website review found no newer file
- 431314 Bennett County Hospital And Nursing Home - Cah (SD), Hub pass: readable, but last updated 707 days ago (1/3/2025); the website review found no newer file
- 453321 Driscoll Children's Hospital Rio Grande Valley (TX), Hub pass: readable, but last updated 431 days ago (2025-10-06); the website review found no newer file
- ... and 2 more in audit.csv

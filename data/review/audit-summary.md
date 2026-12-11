# Hub audit: 5993 hospitals checked

Rows: the Hub's status. Columns: what the audit found.

| Hub status | confirmed | out of date | found a different file | file has a problem | no file found | couldn't check | exempt | total |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| blocked | 107 | 2 | 104 | 16 | 0 | 322 | 0 | 551 |
| fail | 25 | 0 | 62 | 26 | 0 | 76 | 0 | 189 |
| pass | 3601 | 37 | 72 | 105 | 0 | 724 | 0 | 4539 |
| unknown | 101 | 3 | 100 | 72 | 107 | 331 | 0 | 714 |

Agrees with the Hub: 3931. Disagrees: 609. Can't say: 1453.


## Kinds of file problems

- 60 × readable, but the file does not clearly name this hospital
- 53 × readable, but names another hospital
- 48 × no file on the Hub, the website review found
- 30 × no: the link opens a web page, not a data file
- 15 × no: file link answers HTTP 404
- 6 × no: Excel workbook
- 5 × no: CSV, not the CMS template
- 2 × no: CSV with charges, not the CMS template

## Why some couldn't be checked

- 652 × no file on the Hub, website refused the crawler
- 333 × couldn't check: TLS certificate error
- 124 × couldn't check: zip: server did not say how big the file is, contents not listed
- 124 × couldn't check: zip: server ignores range requests, contents not listed
- 102 × couldn't check: the end of the JSON file: the server would not send just the end
- 62 × couldn't check: file link refused automated access
- 11 × couldn't check: timed out
- 11 × couldn't check: zip: unreadable directory
- 9 × readable, but the file does not clearly name this hospital
- 8 × couldn't check: zip: end of file answered HTTP None, contents not listed
- 6 × readable, but names another hospital
- 5 × couldn't check: zip: end of file answered HTTP 416, contents not listed
- 2 × no: file link answers HTTP 404
- 2 × couldn't check: connection failed
- 1 × couldn't check: zip: end of file answered HTTP 501, contents not listed

## Hub passes, but no good file for this hospital: 105

- 042008 Arkansas Extended Care Hospital-Ft Smith (AR), Hub pass: no: Excel workbook (.xlsx); CMS requires its CSV or JSON template
- 030037 Honorhealth Tempe Medical Center (AZ), Hub pass: readable, but the file does not clearly name this hospital: HonorHealth Florence Medical Center
- 033045 Reunion Rehabilitation Hospital Peoria Llc (AZ), Hub pass: no: the link opens a web page, not a data file
- 033043 Reunion Rehabilitation Hospital Phoenix Llc (AZ), Hub pass: no: the link opens a web page, not a data file
- 054078 Aurora Las Encinas (CA), Hub pass: no: CSV, not the CMS template
- 054083 Kedren Community Mental Health Center (CA), Hub pass: readable, but the file does not clearly name this hospital: Kedren Community Health Center, Inc.
- 051339 Palo Verde Hospital (CA), Hub pass: no: the link opens a web page, not a data file
- 050115 Palomar Health Downtown Campus (CA), Hub pass: no: the link opens a web page, not a data file; the website review found https://hospitalpricedisclosure.com/Download.aspx?pxi=TeRmqVv6zqH12Bs0PUR7KA*-* (readable, but na
- 050636 Palomar Medical Center Poway (CA), Hub pass: no: the link opens a web page, not a data file
- 063036 Central Park Rehabilitation Hospital (CO), Hub pass: no: the link opens a web page, not a data file
- 063038 Inverness Rehabilitation Hospital (CO), Hub pass: no: the link opens a web page, not a data file
- 061308 San Luis Valley Health Conejos County Hospital (CO), Hub pass: readable, but the file does not clearly name this hospital: San Luis Valley Health / San Luis CCH; the website review found https://sanluis.pt.panaceainc.com/MRFDownload/
- 060100 The Medical Center Of Aurora & South Hospital (CO), Hub pass: readable, but the file does not clearly name this hospital: Aurora St Lukes South Shore of Aurora Health Care Metro Inc / Aurora St. Luke's 
- 102009 Kindred Hospital-Bay Area-Tampa (FL), Hub pass: readable, but the file does not clearly name this hospital: Kindred Hospital Bay Area - St. Petersburg; the website review found https://hospitalpricedisclosure.com/downl
- 103301 Nicklaus Children's Hospital (FL), Hub pass: no: the link opens a web page, not a data file
- 113300 Athur M Blank Hospital (GA), Hub pass: no: the link opens a web page, not a data file; the website review found https://www.choa.org/-/media/Files/Childrens/billing/standard-charges/2026/204144787_childrens-he
- 111314 Lifebrite Community Hospital Of Early (GA), Hub pass: no: Excel workbook (.xlsx); CMS requires its CSV or JSON template
- 110101 Southwell Medical, A Campus Of Trmc (GA), Hub pass: readable, but the file does not clearly name this hospital: Southwell Medical
- 160045 St Lukes Hospital (IA), Hub pass: no: file link answers HTTP 404
- 141322 Abraham Lincoln Memorial Hospital (IL), Hub pass: no: the link opens a web page, not a data file
- 140135 Decatur Memorial Hospital (IL), Hub pass: no: the link opens a web page, not a data file
- 141352 Jacksonville Memorial Hospital (IL), Hub pass: no: the link opens a web page, not a data file
- 140148 Memorial Medical Center (IL), Hub pass: no: the link opens a web page, not a data file
- 141339 Taylorville Memorial Hospital (IL), Hub pass: no: the link opens a web page, not a data file
- 154061 Medical Behavioral Hospital - Mishawaka (IN), Hub pass: readable, but the file does not clearly name this hospital: Medical Behavioral Hospital of Michigan, LLC
- ... and 80 more in audit.csv

## Hub doesn't pass, but the audit found a readable file for this hospital: 504

- 021314 Southeast Alaska Regional Health Consortium (AK), Hub unknown: the Hub's file is readable and names this hospital
- 010034 Community Hospital Inc (AL), Hub blocked: the Hub lists no price file; the website review found http://www.chal.org/STANDARD_CHARGES_COMMUNITY_HOSPITAL_INC_2026.csv
- 013029 Encompass Health Rehabilitation Hospital North  Al (AL), Hub unknown: the Hub's file is readable and names this hospital
- 010781 J Paul Jones Hospital (AL), Hub fail: the Hub lists no price file; the website review found https://jpauljones.pt.panaceainc.com/MRFDownload/jpauljones/jpauljones
- 010078 Northeast Alabama Regional Medical Center (AL), Hub fail: the Hub lists no price file; the website review found https://rmccares.org/wp-content/uploads/636000090_regional-medical-center-anniston_standardcharges.csv
- 010065 Russell Medical Center (AL), Hub fail: the Hub lists no price file; the website review found https://rm.121cms.com/wp-content/uploads/630385130_russell-hospital-corporation_standardcharges.csv
- 012008 Select Specialty Hospital - Birmingham (AL), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/pricing-transparency/critical-illness-recovery/25-1813128_Select_Specialty_Hospi
- 011300 Washington County Hospital (AL), Hub unknown: the Hub's file is readable and names this hospital
- 040161 Arkansas Heart Hospital-Encore (AR), Hub unknown: the Hub's file is readable and names this hospital
- 044022 Conway Behavioral Health (AR), Hub blocked: the Hub's file is readable and names this hospital
- 041326 Delta Memorial Hospital (AR), Hub unknown: the Hub's file is readable and names this hospital
- 043032 Encompass Health Rehab Hosp A Partner Of Wash Reg (AR), Hub unknown: the Hub's file is readable and names this hospital
- 041336 Magnolia Regional Medical Center (AR), Hub blocked: the Hub lists no price file; the website review found https://app-bhns01saas32d4fp001.cms.optimizely.com/globalassets/documents/hospital-charges/710236856_bhmc-magnolia_s
- 041309 Lawrence Memorial Hospital (AR), Hub fail: the Hub lists no price file; the website review found https://www.lawrencememorial.info/storage/cms/library/documents/731547175_lawrence-memorial-health-foundation-inc_st
- 041313 Ozark Health (AR), Hub blocked: the Hub lists no price file; the website review found https://www.ozarkhealth.net/assets/documents/710407683_ozark-health-inc_standardcharges-c552bcc99e.csv
- 044020 Riverview Behavioral Health (AR), Hub blocked: the Hub's file is readable and names this hospital
- 042009 Regency Hospital Of Northwest Arkansas (AR), Hub unknown: the Hub lists no price file; the website review found https://resources.selectmedical.com/Pricing-Transparency/critical-illness-recovery/20-0226432_Regency_Hospital_of_Sp
- 040782 South Mississippi County Regional Medical Center (AR), Hub unknown: the Hub's file is readable and names this hospital
- 040001 Siloam Springs Regional Hospital (AR), Hub unknown: readable, but names another hospital: Freeman Neosho Hospital; the website review found https://www.freemanhealth.com/wp-content/uploads/263635210_siloam-springs-regional
- 040022 Northwest Medical Center-Springdale (AR), Hub unknown: readable, but names another hospital: Freeman Health System - Freeman West; the website review found https://www.freemanhealth.com/wp-content/uploads/205896848_northwest-
- 044006 Valley Behavioral Health System (AR), Hub blocked: the Hub's file is readable and names this hospital
- 044004 Vista Health Fayetteville (AR), Hub blocked: the Hub's file is readable and names this hospital
- 040088 South Arkansas Regional Hospital Llc (AR), Hub fail: no: file link answers HTTP 404; the website review found https://app-bhns01saas32d4fp001.cms.optimizely.com/globalassets/documents/hospital-charges/710236856_bhmc-eldorad
- 033049 Banner Rehabilitation Hospital - Tucson (AZ), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/Pricing-Transparency/inpatient-rehabilitation/93-1340330_Select_Medical_Rehab_Ho
- 033042 Banner Rehabilitation Hospital-West (AZ), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/Pricing-Transparency/inpatient-rehabilitation/82-3481322_banner_rehab_hospital-w
- ... and 479 more in audit.csv

## Hub's file link should change (another hospital's, a web page, ...): a good file found elsewhere: 338

- 010023 Baptist Medical Center South (AL), Hub pass: readable, but names another hospital: THE HEALTH CARE AUTHORITY FOR BAPTIST HEALTH / Montgomery Cancer Center; the website review found https://baptistfirst.pt.panaceainc
- 010782 Clay County Hospital (AL), Hub pass: no: the link opens a web page, not a data file; the website review found https://www.claycountyhospital.com/docs/636002184_clay-county-hospital_standardcharges.csv.csv
- 010034 Community Hospital Inc (AL), Hub blocked: the Hub lists no price file; the website review found http://www.chal.org/STANDARD_CHARGES_COMMUNITY_HOSPITAL_INC_2026.csv
- 010781 J Paul Jones Hospital (AL), Hub fail: the Hub lists no price file; the website review found https://jpauljones.pt.panaceainc.com/MRFDownload/jpauljones/jpauljones
- 010078 Northeast Alabama Regional Medical Center (AL), Hub fail: the Hub lists no price file; the website review found https://rmccares.org/wp-content/uploads/636000090_regional-medical-center-anniston_standardcharges.csv
- 010065 Russell Medical Center (AL), Hub fail: the Hub lists no price file; the website review found https://rm.121cms.com/wp-content/uploads/630385130_russell-hospital-corporation_standardcharges.csv
- 012008 Select Specialty Hospital - Birmingham (AL), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/pricing-transparency/critical-illness-recovery/25-1813128_Select_Specialty_Hospi
- 041336 Magnolia Regional Medical Center (AR), Hub blocked: the Hub lists no price file; the website review found https://app-bhns01saas32d4fp001.cms.optimizely.com/globalassets/documents/hospital-charges/710236856_bhmc-magnolia_s
- 041309 Lawrence Memorial Hospital (AR), Hub fail: the Hub lists no price file; the website review found https://www.lawrencememorial.info/storage/cms/library/documents/731547175_lawrence-memorial-health-foundation-inc_st
- 041313 Ozark Health (AR), Hub blocked: the Hub lists no price file; the website review found https://www.ozarkhealth.net/assets/documents/710407683_ozark-health-inc_standardcharges-c552bcc99e.csv
- 042009 Regency Hospital Of Northwest Arkansas (AR), Hub unknown: the Hub lists no price file; the website review found https://resources.selectmedical.com/Pricing-Transparency/critical-illness-recovery/20-0226432_Regency_Hospital_of_Sp
- 040001 Siloam Springs Regional Hospital (AR), Hub unknown: readable, but names another hospital: Freeman Neosho Hospital; the website review found https://www.freemanhealth.com/wp-content/uploads/263635210_siloam-springs-regional
- 040022 Northwest Medical Center-Springdale (AR), Hub unknown: readable, but names another hospital: Freeman Health System - Freeman West; the website review found https://www.freemanhealth.com/wp-content/uploads/205896848_northwest-
- 040088 South Arkansas Regional Hospital Llc (AR), Hub fail: no: file link answers HTTP 404; the website review found https://app-bhns01saas32d4fp001.cms.optimizely.com/globalassets/documents/hospital-charges/710236856_bhmc-eldorad
- 033049 Banner Rehabilitation Hospital - Tucson (AZ), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/Pricing-Transparency/inpatient-rehabilitation/93-1340330_Select_Medical_Rehab_Ho
- 033042 Banner Rehabilitation Hospital-West (AZ), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/Pricing-Transparency/inpatient-rehabilitation/82-3481322_banner_rehab_hospital-w
- 034034 Destiny Springs Healthcare (AZ), Hub fail: no: file link answers HTTP 404; the website review found https://www.destinyspringshealthcare.com/_files/ugd/579823_eb7db2b89803407a90b9c18a5c9c739f.csv?dn=81-4160201_Des
- 033038 Globalrehab - Scottsdale, Llc (AZ), Hub unknown: the Hub lists no price file; the website review found https://resources.selectmedical.com/pricing-transparency/inpatient-rehabilitation/27-4160293_GlobalRehab-Scottsdale_
- 030153 East Valley Er & Hospital (AZ), Hub fail: no: file link answers HTTP 404; the website review found https://eastvalleyhospital.com/wp-content/uploads/2026/08/ev_standard_charges_862195601_east-valley-hospital-llc_
- 032006 Phoenix Specialty Hospital (AZ), Hub unknown: the Hub lists no price file; the website review found https://resources.selectmedical.com/pricing-transparency/critical-illness-recovery/25-1813117_Select_Specialty_Hospi
- 032001 Select Specialty Hospital Phoenix (AZ), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/pricing-transparency/critical-illness-recovery/25-1813117_Select_Specialty_Hospi
- 032005 Select Specialty Hospital Arizona (AZ), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/pricing-transparency/critical-illness-recovery/25-1813117_Select_Specialty_Hospi
- 032002 Select Specialty Hospital-Tucson Northwest (AZ), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/pricing-transparency/critical-illness-recovery/81-2297468_Select_Specialty_Hospi
- 030011 St Joseph's Hospital (AZ), Hub blocked: the Hub lists no price file; the website review found https://chisjh.org/410695603-1023086055_st-josephs-area-health-services_standardcharges.csv
- 053039 California Rehabilitation Institute, Llc (CA), Hub blocked: the Hub lists no price file; the website review found https://resources.selectmedical.com/pricing-transparency/inpatient-rehabilitation/61-1725865_California_Rehab_Instit
- ... and 313 more in audit.csv

## Out of date (last updated over a year ago): 42

- 010779 Bullock County Hospital (AL), Hub pass: readable, but last updated 745 days ago (11/24/2024); the website review found no newer file
- 011308 Crenshaw Community Hospital (AL), Hub pass: readable, but last updated 422 days ago (10/13/2025); the website review found no newer file
- 010150 The Health Care Authority Of The City Of Greenville- Lv Stabler Hospital (AL), Hub pass: readable, but last updated 474 days ago (8/22/2025); the website review found no newer file
- 040002 Johnson Regional Medical Center (AR), Hub pass: readable, but last updated 379 days ago (11/25/2025); the website review found no newer file
- 034035 Avenir Behavioral Health Center (AZ), Hub pass: readable, but last updated 435 days ago (9/30/2025); the website review found no newer file
- 110025 Southeast Georgia Health System- Brunswick Campus (GA), Hub pass: readable, but last updated 707 days ago (1/1/2025); the website review found no newer file
- 110146 Southeast Georgia Health System- Camden Campus (GA), Hub pass: readable, but last updated 680 days ago (1/28/2025); the website review found no newer file
- 010126 Troy Regional Medical Center (AL), Hub pass: readable, but last updated 708 days ago (12/31/2024); the website review found no newer file
- 171321 Meade District Hospital (KS), Hub pass: readable, but last updated 708 days ago (2024-12-31); the website review found no newer file
- 140084 Vista Medical Center East (IL), Hub pass: readable, but last updated 618 days ago (3/31/2025); the website review found no newer file
- 170183 Kansas Surgery & Recovery Center (KS), Hub pass: readable, but last updated 624 days ago (3/25/2025); the website review found no newer file
- 194112 Beacon Behavioral Hospital - Central (LA), Hub pass: readable, but last updated 434 days ago (10/1/2025); the website review found no newer file
- 194084 Beacon Behavioral Hospital- New Orleans, Llc (LA), Hub pass: readable, but last updated 434 days ago (10/1/2025); the website review found no newer file
- 194080 Beacon Behavioral Hospital - Northshore, Llc (LA), Hub unknown: readable, but last updated 434 days ago (10/1/2025); the website review found no newer file
- 194102 Beacon Behavioral Hospital, Llc (LA), Hub pass: readable, but last updated 434 days ago (10/1/2025); the website review found no newer file
- 213300 Mount Washington Pediatric Hospital (MD), Hub pass: readable, but last updated 399 days ago (11/5/2025); the website review found no newer file
- 224032 Worcester Recovery Center And Hospital (MA), Hub pass: readable, but last updated 441 days ago (9/24/2025); the website review found no newer file
- 231314 McKenzie Health System (MI), Hub pass: readable, but last updated 557 days ago (05/31/2025); the website review found no newer file
- 261340 Mosaic Medical Center - Maryville (MO), Hub unknown: readable, but last updated 439 days ago (2025-09-26); the website review found no newer file
- 261328 Mosaic Medical Center Albany (MO), Hub unknown: readable, but last updated 439 days ago (2025-09-26); the website review found no newer file
- 290779 Boulder City Hospital (NV), Hub pass: readable, but last updated 435 days ago (9/30/2025); the website review found no newer file
- 291304 Pershing General Hospital (NV), Hub pass: readable, but last updated 785 days ago (10/15/2024); the website review found no newer file
- 334022 Brylin Hosp (NY), Hub pass: readable, but last updated 420 days ago (10/15/2025); the website review found no newer file
- 290039 Mountainview Hospital (NV), Hub pass: readable, but last updated 799 days ago (2024-10-01); the website review found no newer file
- 290003 Sunrise Hospital And Medical Center (NV), Hub pass: readable, but last updated 799 days ago (2024-10-01); the website review found no newer file
- ... and 17 more in audit.csv

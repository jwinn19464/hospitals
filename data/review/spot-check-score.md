| Finding | Audit right | Audit wrong | Can't tell | Not answered |
| --- | ---: | ---: | ---: | ---: |
| Hub doesn't pass, audit found a readable file | 10 of 10 | 0 | 0 | 0 |
| Hub passes, audit found no good file | 7 of 8 | 1 | 2 | 0 |
| The Hub's link should change | 9 of 9 | 0 | 1 | 0 |
| Out of date | 1 of 8 | 7 | 2 | 0 |
| File doesn't clearly name the hospital | 8 of 9 | 1 | 1 | 0 |
| Confirmed (control group) | 10 of 10 | 0 | 0 | 0 |

Where the audit was wrong:

- 390048 Geisinger-Lewistown Hospital (PA), Hub passes, audit found no good file: The csv file eventually does download automatically
- 454161 Medical City Mental Health And Wellness Center (TX), Out of date: The newest file is not the one listed by the Hub. It is a large file that I was only able to get information from after compressing it and sending it to Claude Opus 5.5. It names Medical City Frisco, 5500 Frisco Square Blvd, Frisco, TX 75034, last updated on 2026-09-01. The CCN of 454161 does not return any match in the CMS database. The most recent file is at https://www.medicalcityhealthcare.com/patient-resources/patient-financial-resources/pricing-transparency-cms-required-file-of-standard-charges
- 010126 Troy Regional Medical Center (AL), Out of date: There is a newer file updated on 12/31/2025 at this page:https://troymedicalcenter.com/patients-visitors/list-of-standard-charges-or-shoppable-services/.
- 291304 Pershing General Hospital (NV), Out of date: The site said, "Please note that the information provided was last updated on 02/26/2025.", though the last updated date in the file was not updated accordingly. However, the version on the site is 3.0.0, while the Hub link contained version 2.0.0. The newest version is found on the price page.

- 190190 Caldwell Memorial Hospital, Inc (LA), Out of date: The newest file on the site was updated on 3/23/2026 and is found on the price page.
- 361329 Wyandot Memorial Hospital (OH), Out of date: A newer file, updated on 4/6/2026, was found on the price page, though the site claimed that the file was last updated on 3/30/26.
- 010169 Atmore Community Hospital (AL), Out of date: A newer file, updated on 4/1/2026, was found on the price page.

- 453301 Driscoll Childrens Hospital (TX), Out of date: A newer file, updated on 3/31/2026, was found on the price page, though Claude Opus 5.5 was used to read the compressed file.

- 230069 Trinity Health Livingston Hospital (MI), File doesn't clearly name the hospital: The link on the Hub's file is identical to the link on the site under Trinity Health Livingston Hospital. This file is very large though as it is 5M kB when compressed.
Furthermore, the address is not in Howell, MI, but 7555 Grand River Rd., Brighton MI 48114 | 7575 Grand River Dr., Brighton, MI 48114. Furthermore, Trinity Health Livingston Hospital moved from its legacy Howell campus (620 Byron Rd.) to a new hospital campus in Brighton at 7555 Grand River Ave., Brighton, MI 48114, opening on April 19, 2026. Also, two names are listed: St Joseph Mercy Livingston Hospital | Trinity Health Medical Center - Brighton.

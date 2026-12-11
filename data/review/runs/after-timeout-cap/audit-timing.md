# Audit timing: 5842 hospitals timed

- Requests to any one website were spaced at least 1 s apart (one at a time per site, shared by all workers).
- Time per hospital: median 1.2 s, 90% under 14.4 s, longest 3609.0 s.
- Requests per hospital: median 1, most 41; total 15,880.
- Most requests to one website for one hospital: 25.
- Time spent waiting between requests (politeness): 348 min in total.

## Whole runs

| Started | Wall time | Hospitals | Workers | Finished | Sum of hospital times | Speed-up |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| 2026-12-11T08:58:03+00:00 | 1:11:37 | 5845 | 32 | yes | 14:36:02 | 12.2 |

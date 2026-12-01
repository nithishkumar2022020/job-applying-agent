# Employer coverage audit — 30 November 2026

Scope: ten established/product employers and ten AI/stack-aligned employers from the existing catalogue. These are bounded public inspections, not a vacancy quota or proof that every company opening was collected. One existing access cooldown was retained without a fresh request. API-grounded AI search remains disabled.

| Employer | Result | Remaining scope |
| --- | --- | --- |
| [Cockroach Labs](https://www.cockroachlabs.com/careers/) | manual_check_required | No reusable complete feed verified; manual gap remains |
| [Commonwealth Bank](https://www.commbank.com.au/about-us/careers/graduate-intern-programs.html) | linked_board | Existing Workday feed remains access-restricted; cached records retained |
| [Coforge](https://careers.coforge.com/) | manual_check_required | Public access/parse failure retained for review; no blocker bypass |
| Concentrix | manual_check_required | Existing restriction cooldown; not freshly checked |
| [Confluent](https://www.confluent.io/careers/) | manual_check_required | Public access/parse failure retained for review; no blocker bypass |
| [CrowdStrike](https://www.crowdstrike.com/en-us/careers/) | linked_board | Existing Workday feed remains access-restricted; cached records retained |
| CyberArk | manual_check_required | Public access/parse failure retained for review; no blocker bypass |
| [Commvault](https://www.commvault.com/careers) | Native embedded India catalogue registered; eight India metadata records, none relevant in this scan | Page-bounded partial scan; details deferred and no absence-based retirement |
| DBS | manual_check_required | No reusable complete feed verified; manual gap remains |
| [Manhattan Associates](https://www.manh.com/about-us/careers) | linked_board | Existing Workday feed remains access-restricted; cached records retained |
| Cyient | manual_check_required | Public access/parse failure retained for review; no blocker bypass |
| [Mercor](https://work.mercor.com/jobs/list_AAABoWsjEohggV1F8gdLEoVO/retail-trader) | position_page_observed | Single retail-trader position only; not employer-wide coverage |
| [Mihup](https://www.mihup.ai/) | manual_check_required | No reusable complete feed verified; manual gap remains |
| [MathCo](https://mathco.com/careers/) | manual_check_required | No reusable complete feed verified; manual gap remains |
| [Moveworks](https://www.moveworks.com/us/en/company/careers) | manual_check_required | Public access/parse failure retained for review; no blocker bypass |
| Mu Sigma | manual_check_required | No reusable complete feed verified; manual gap remains |
| [Nanonets](https://nanonets.com/careers) | Official Ashby link verified; native board returned zero listings | Empty board is not proof of no company vacancies |
| Nagarro | manual_check_required | No reusable complete feed verified; manual gap remains |
| Niramai | manual_check_required | No reusable complete feed verified; manual gap remains |
| Neysa | manual_check_required | No reusable complete feed verified; manual gap remains |

## Connector and scope corrections

- `official_embedded_jobs` reads literal public JSON and actual linked employer application URLs, without executing scripts or trusting marketing excerpts as eligibility evidence.
- India metadata survives detail budgets. The embedded-page scope is deliberately incomplete and never retires absent records.
- A single structured JobPosting is now a position watch, not a complete employer board (inspection version 4).
- Bolna's official site additionally linked its Ashby board. Source registration does not imply the small startup meets the user's preferred company size or compensation.
- Restrictions, timeouts and missing feeds remain visible gaps. No unauthorised StartupArena import, CAPTCHA bypass, vacancy quota or new-job-count claim.

## Rollout

Changes remain local on `gemini`; no push or deployment. Application accuracy and supervised submission now take priority over further source expansion. See `RELEVANCE_SPRINT.md` for reassessment decisions; changed candidate counts are not all newly discovered vacancies.

# Relevance and evidence sprint — 2026-11-30

Final assessment version **18** (initial sprint: 17); additive evidence metadata and existing track names/IDs are preserved. No commits, pushes, deployments or live employer fetches. Existing unrelated edits remain intact.

## Follow-up gain audit — final version 18

**Net +35 means 36 additions minus one thermal-modelling exclusion, not 35 new jobs.** The captured v16 baseline has 37 canonical review records; the saved v17 set has 72. Additions: Bosch 21, Eurofins 14, Valeo 1. All 36 previously had the no-relevant-stack/graduate exclusion; two also had explicit 3-/5-year exclusions. The broadened technical branch admitted one-year software stretches and ECE roles with unknown experience. The eight Commvault records contributed no candidates.

**The count gain was not an unqualified success.** After correction, 18 of the 36 additions survive as review leads, and 18 are rejected. Another 18 previously retained v16 leads are rejected using recovered experience/seniority evidence. **36 of the audited 72 survive in memory, all review.** This is a subset audit, not a full-inventory v18 count or eligibility quota.

### Root causes corrected

- Trusted source sections sometimes omit a separate ATS experience footer present in the combined cached description. Recover bounded SmartRecruiters listing metadata of the form “N–M years [experience] Experience level:”. This is a listing-level fact, not a preferred skill.
- The v17 preferred-heading improvement exposed that boundary bug: Embedded DevOps 3–6 and Embedded C++ 5–8 became unknown when a preceding preferred heading swallowed separately appended metadata. Version 18 recovers it, also fixing older false inclusions such as GenAI systems engineer 5–8, embedded SW 4–8, and security function developer 8–12.
- Mandatory experience after an unspaced sentence boundary, such as “field.5+ years”, was missed by the decimal guard. It now parses without double-counting decimal fragments.
- Generic titles no longer hide explicit body assertions such as “As a Senior Software Engineer”, “We are seeking ... Senior Software Engineer” or an opening “Lead Engineer”. Merely collaborating with senior engineers does not exclude a graduate role.
- ECU cannot override mechanics/manufacturing/project-management titles. ECU Mechanics Designer and ECU PjM are now excluded.

Unitless “6–10” in the Automotive software specialist metadata remains unknown, with a specific units-unconfirmed review warning and evidence; years are not invented. Model-Based Design Engineer_ECT remains a borderline one-year-stretch control/firmware alternative, not GenAI/backend: expert-level wording and actual duties require human review. Two C++/HiL title-only listings and Valeo SiPi remain unconfirmed alternatives, not eligible-job claims. Degree/graduation ambiguities remain warnings unless an existing clear hard rule applies.

### Bolna cached follow-up

AI Solutions Engineer is a genuine title-matching false negative for a **low-code prompt/agent deployment alternative**, not a conventional backend-role claim. Its actual duties require writing/testing system prompts, building conversation flows, red-teaming agents and hands-on LLM prompting. Version 18 recognizes AI/GenAI Solutions Engineer only with concrete role-specific prompt/agent/software implementation duties. Title/company boilerplate alone cannot qualify it; sales/support titles and explicit sales-quota/closing-deal duties remain excluded.

In memory: **review**, retaining published OnSite/FullTime Bengaluru fields. Numeric experience, degree, compensation and employer scale remain unconfirmed; customer-facing scope has an explicit review warning. “Freshers who joined” is company history, not a zero-year requirement. Product Engineer Backend and Voice AI remain excluded at two required years; Senior Product Engineer remains excluded at three-plus years. All other cached Bolna roles remain excluded. This agent added no feed.

### Read-only method and validation

Compared `/tmp/roleatlas-before-sprint-live.json`, the saved 72 public records, and original SQLite rows through `mode=ro`. Selected only career, skills/experience and education profile blocks; no contact details were printed. No real-store `_records`, reassessment writes, snapshot writes, restart or network fetch was performed. Tests use fixtures/temporary stores.

Final follow-up tests: **24 sprint tests and 74 adjacent tests pass**. Full suite: **297 run, one unrelated failure** in `test_research_rotates_established_and_ai_with_cooldowns` (chosen/remaining overlap). Research-rotation code was not changed. Diff check passes. No further discovery expansion.

### All 72 saved v17 records with in-memory v18 outcome

Identical titles remain separate requisitions. “v16 retained” means present in the captured baseline, not validated as eligible.

| Saved ID | Employer / title | v17 set entry | v18 outcome | Key reason / review |
| --- | --- | --- | --- | --- |
| a34f5eb572468960f646ef03 | Amazon / Software Dev Engineer I, Amazon University Talent Acquisition | v16 retained | review | Experience unconfirmed; review remaining evidence |
| deb5664b5c8c4958c5ed5daf | AMETEK / AI Engineer/ Developer | v16 retained | review | Zero-year minimum; review remaining evidence |
| 8f4c7fc4ca95b071d6716409 | Bosch / Generative AI & Agent Systems Engineer | v16 retained | excluded | Requires 5+ years; only 0.5 full-time years verified |
| e90b1d01306eb3d4b8a67140 | Bosch / Generative AI & Agent Systems Engineer | v16 retained | excluded | Requires 5+ years; only 0.5 full-time years verified |
| 4422912f527d9c2b561f2199 | Bosch / Generative AI & Agent Systems Engineer | v16 retained | excluded | Requires 5+ years; only 0.5 full-time years verified |
| 0cdf981d3b62275b84a66df7 | Bosch / Data Engineering & Agentic AI | v16 retained | excluded | Requires 8+ years; only 0.5 full-time years verified |
| de4721322e323c0b5476e52a | Bosch / AI / ML and Generative AI research assistant | v16 retained | excluded | Requires 2+ years; only 0.5 full-time years verified |
| fbfd9ab3109bec6c9d126f31 | Bosch / AI/ML Expert | v16 retained | excluded | Requires 6+ years; only 0.5 full-time years verified |
| 0d1956737149f2a7e7d78c3b | Accenture / AI/ML Computational Science Associate | v16 retained | review | Zero-year minimum; review remaining evidence |
| a6d7c1fca59b15ba8e49c020 | Bosch / Data Scientist | v16 retained | excluded | Requires 3+ years; only 0.5 full-time years verified |
| 19d0058c0b3e32fc026ad326 | Eurofins / IT Test Automation Engineer | v16 retained | review | Zero-year minimum; review remaining evidence |
| 0c75533299d481f2bb0e149a | Qualcomm / Associate Engineer - WLAN Firmware | v16 retained | review | Experience unconfirmed; review remaining evidence |
| 678995ba6efc107b8e2ffd5b | Bosch / Embedded SW engineer - EPT2 | v16 retained | excluded | Requires 4+ years; only 0.5 full-time years verified |
| 6a9b4738ac721509d77cc585 | Bosch / Embedded SW engineer - EPT2 | v16 retained | excluded | Requires 4+ years; only 0.5 full-time years verified |
| 4404f7754698955cdeb937f3 | Bosch / Embedded SW engineer - EPT2 | v16 retained | excluded | Requires 4+ years; only 0.5 full-time years verified |
| 6bcc92b4304d3c7155d1b292 | Bosch / Embedded_Devops_ECT | v17 addition | excluded | Requires 3+ years; only 0.5 full-time years verified |
| 41b825f94829f50223a835ee | Bosch / Full Stack Software Developer with AI expertise, Pune | v16 retained | excluded | Requires 3+ years; only 0.5 full-time years verified |
| 1ff236292e397924857a4526 | Bosch / Quality Engineer | v16 retained | excluded | Requires 5+ years; only 0.5 full-time years verified |
| 02d4784281b9ad0e7a5c7cbe | Broadridge / Python full stack + AWS (ETL) | v16 retained | review | Experience unconfirmed; review remaining evidence |
| 78348c825949cfce3940105b | Qualcomm / Associate Engineer | v16 retained | review | Experience unconfirmed; review remaining evidence |
| 4497c09d5f947a389b509e26 | Amadeus / Information Security Engineer | v16 retained | review | Experience unconfirmed; review remaining evidence |
| 5cef4011af5436e6d0e2263d | Bosch / 2026 EGM Ethernet Validation Engineer for SDV project in Braking System | v16 retained | excluded | Requires 3+ years; only 0.5 full-time years verified |
| a5ea0b2fc01b5aeb99478205 | Bosch / Applied Computer Vision Engineer - Data Driven Development | v16 retained | review | Experience unconfirmed; review remaining evidence |
| bc63ae63a584a8c6fcd1891d | Bosch / C# & C++ developer | v16 retained | excluded | Requires 5+ years; only 0.5 full-time years verified |
| 06f5247e0633c5f0bcb42cec | Bosch / C# & C++ developer | v16 retained | excluded | Requires 5+ years; only 0.5 full-time years verified |
| ad56747c8cc18259ceed1a32 | Bosch / C# & C++ developer | v16 retained | excluded | Requires 5+ years; only 0.5 full-time years verified |
| cfa96180f6f679e39e42fc30 | Bosch / HiL Test Engineer | v16 retained | review | One-year stretch; broader alternative, review other warnings |
| 0078c66ad0f97f6a4ce9ef61 | Bosch / HiL Test Engineer | v16 retained | review | One-year stretch; broader alternative, review other warnings |
| 2735837286eb3754a9ad8422 | Bosch / Model-Based Design (MBD) Engineer_ECT | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| 99ba80d2c9e59f4ba0405614 | Bosch / Research Engineer: AI/ML enhanced control engineering | v16 retained | review | Experience unconfirmed; review remaining evidence |
| f2f526904d967ff557b06ce6 | Bosch / Security Function developer | v16 retained | excluded | Requires 8+ years; only 0.5 full-time years verified |
| a61afa5476ec9dd1231bcb32 | Bosch / Vehicle Diagnostics Engineer, COB | v16 retained | excluded | Requires 3+ years; only 0.5 full-time years verified |
| e28f6ffa2782e145f0de344f | Bosch / 2026_Embedded_Application_SW_Developer_SDV_Ethernet_COB_EGM3 | v17 addition | excluded | Senior role is unsuitable for six months full-time experience; Requires 6+ years; only 0.5 full-time years verified |
| 801388161244f8309513a6f9 | Bosch / 2027_BGSW_Embedded_Application_Software_Developer_Integrator_ASW_COB_EGM1_SGM | v17 addition | excluded | Senior role is unsuitable for six months full-time experience; Requires 5+ years; only 0.5 full-time years verified |
| 20bbd7495c067edbcefbf939 | Bosch / Automotive software specialist- C/C++ | v17 addition | review | Experience unconfirmed; review remaining evidence |
| a15a19b51e2022d39e7ca7d7 | Bosch / C++ experts for ADAS HiL Framework development | v17 addition | review | Title-only alternative; description/experience/degree unconfirmed |
| 61ee144cc6ef4d00dd65e697 | Bosch / C++ experts for ADAS HiL Framework development | v17 addition | review | Title-only alternative; description/experience/degree unconfirmed |
| dc8b5bc674b1fdf6f4a18af0 | Bosch / ECU Mechanics Designer - ADAS | v17 addition | excluded | Unrelated engineering, operations or laboratory discipline; not a software/GenAI or ECE technical opening |
| 0b0bbb5cb5e03aa17c569ac0 | Bosch / ECU PjM | v17 addition | excluded | Unrelated engineering, operations or laboratory discipline; not a software/GenAI or ECE technical opening |
| 657c68ca0783062ada772a95 | Bosch / Embedded C++ Developer_ECT1 | v17 addition | excluded | Requires 5+ years; only 0.5 full-time years verified |
| 137e118396b40770ef53ad75 | Bosch / Embedded SW Developer | v17 addition | excluded | Requires 3+ years; only 0.5 full-time years verified |
| a5e4d5cb1953f9b0f8c6cd40 | Bosch / Embedded SW Developer | v17 addition | excluded | Requires 3+ years; only 0.5 full-time years verified |
| ae3112541f4f1e1556e93ab8 | Bosch / HMI Developer - EPS1 | v17 addition | excluded | Requires 8+ years; only 0.5 full-time years verified |
| f69882eeb341576baf55bbf0 | Bosch / Hardware Design Engineer (Power Electronics) | v17 addition | excluded | Requires 6+ years; only 0.5 full-time years verified |
| 7a44178126bf77268be83c18 | Bosch / MS/EHS: Embedded Software Engineer [CCS]_2026 | v17 addition | excluded | Requires 7+ years; only 0.5 full-time years verified |
| 5c98bc99455f245fea1e0837 | Bosch / Reliability Engineer | v17 addition | excluded | Requires 5+ years; only 0.5 full-time years verified |
| ff7d32cc41f5a077c23551cd | Bosch / Security Test Engineer | v17 addition | excluded | Requires 6+ years; only 0.5 full-time years verified |
| c0d7c41fe22d3dc61bab06d2 | Bosch / Semiconductor Application Engineer – Automotive Radar & Ultrasonic Sensing | v17 addition | excluded | Requires 6+ years; only 0.5 full-time years verified |
| 4369b7ccd692bac8f50b69a3 | Bosch / Software for HW Evaluation_Embedded_Engg_BSH | v17 addition | excluded | Requires 6+ years; only 0.5 full-time years verified |
| 957fed40b85bbe747998b725 | Bosch / Test Engineer -MBD/MiL/SiL | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| a66fb6d0b48033b47305f8c5 | Bosch / Test Engineer -MBD/MiL/SiL | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| 403d23db667255074ef5c573 | Eurofins / .Net Angular Developer | v17 addition | excluded | Senior role is unsuitable for six months full-time experience |
| 6c6786573a2dcda7b1484fd5 | Eurofins / Dot Net Developer (With Angular) | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| aa2fc16b39d6eebbfa41dd1c | Eurofins / Dot Net Developer (With Angular) | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| 1ce43f3f4a8975154f6ef79c | Eurofins / Fullstack Developer (.Net+Angular) | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| abe3241f4be6dd8d6301910b | Eurofins / Fullstack Developer (.Net+Angular) | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| af2332cd32bd5491c2ef0646 | Eurofins / Fullstack Engineer (.Net) | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| 905e17d0fdcf76291a9f1dfb | Eurofins / Fullstack Engineer (.Net) | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| 89ea188f126030a03fd00610 | Eurofins / Software Engineer | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| d171a9b3c9fab201d7efd37f | Eurofins / Software Engineer | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| 7ba0b9e87c212e7033ebc188 | Eurofins / Software Engineer | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| 096c3828853ebf0ec450350c | Eurofins / Software Engineer | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| b22f938c85edd30eb8d98dc8 | Eurofins / Software Engineer | v17 addition | review | One-year stretch; broader alternative, review other warnings |
| a8b6db24fc57f6e567448edc | Eurofins / Software Engineer | v17 addition | excluded | Senior role is unsuitable for six months full-time experience |
| 1116bf963074501bccc35306 | Eurofins / Software Engineer | v17 addition | excluded | Senior role is unsuitable for six months full-time experience |
| a654b721a2deb8acbb747896 | Valeo / Electronics Engineer - SiPi | v17 addition | review | Title-only alternative; description/experience/degree unconfirmed |
| edc5a2743a1b51ecd90fc5ff | Wipro / DEVELOPER L1 | v16 retained | review | Experience unconfirmed; review remaining evidence |
| 864a408ed9467e7eee1b3214 | CRED / fraud analytics engineer | v16 retained | review | One-year stretch; broader alternative, review other warnings |
| 02ebf8cd69cda748e5c01003 | Mindtickle / Security and Automation Engineer | v16 retained | review | One-year stretch; broader alternative, review other warnings |
| 33eb9837072e59b51d0e169b | Sigmoid / Data Scientist | v16 retained | review | One-year stretch; broader alternative, review other warnings |
| f07b49431c5e8b94d7692a2b | Sigmoid / Database Migration Engineer | v16 retained | review | Experience unconfirmed; review remaining evidence |
| 0b0182fcc7c23ec86abab209 | Haptik / Voice AI Engineer (Hybrid) | v16 retained | review | Experience unconfirmed; review remaining evidence |

## Original v17 findings (historical)

Reviewed `relevance-review-2026-11-30.json` and public cached role descriptions. Reassessment used a synthetic skills/education profile, never private contact details. These are cached observations, not fresh vacancy checks or an eligibility quota.

| Evidence/example | Before | After |
| --- | --- | --- |
| Model Based Development Engineer: vehicle-energy models, thermal management, refrigeration; preferred Python scripting | `genai_stack`, review | `unmatched`, excluded with an explicit domain reason. Python cannot rescue unrelated thermal modelling. |
| HiL Test Engineer: ECU/HIL integration and Python; 1–3 years | `genai_stack` | `graduate_technical`, review; one-year stretch remains explicit. |
| WLAN Firmware, Embedded SW, Ethernet Validation roles: firmware/ECU/network validation | Python could promote these to `genai_stack` | ECE alternatives, not confirmed GenAI/backend matches; source-linked relevance evidence records the distinction. |
| Software developer title says Pune; listing says Bengaluru | No explicit location-conflict warning | Review warning and both location observations; no confirmed office fit. |
| Fixture: Graduate Software Engineer, Principal Support Services (same company name) | Company suffix triggered senior/support exclusions | Engineering role retained; original title preserved, company suffix not used as role evidence. Genuine sales/support titles still excluded. |
| Fixture: required 0–1 years, Preferred Skills: 3 years | Preferred requirement could become mandatory | Required minimum stays zero; preferred skill provenance remains visible. |
| Fixture: bachelor accepted plus masters-required wording, incompatible batch | Degree contradiction not explicit | Source-backed degree/batch observations and explicit review warning, not an invented eligibility decision. |
| Fixture: graduation 2024–2026 or 2024, 2025 and 2026 | First year alone could create a false batch mismatch | Whole advertised range/list evaluated; 2025 is included. |

Company/benefits text is not skill evidence. Nice-to-have, good-to-have and preferred skill headings remain separate from requirements. Preferred degree/experience sections cannot lower a mandatory experience minimum or create a postgraduate-only exclusion. Clear `Educational qualification: MS/MTech/PhD` rules remain hard exclusions when no bachelor alternative is stated. Other postgraduate/contradictory wording stays review-visible.

Six explicit full-time months take precedence over an internship-inflated total; internship months are never added. Stretch requirements remain capped at one year. India, excluded-state-only rejection, mixed-location review, on-site/hybrid constraints, non-permanent/sales/support exclusions and unknown compensation/work-mode handling remain intact. Missing degree information is a review warning. `office_experience_confirmed` still measures office/experience evidence, not complete eligibility or guaranteed pay.

## Parent integration

- `scan_sources` now routes `official_embedded_jobs` through `detail_context`, alongside SmartRecruiters/Openroles. A mocked native-connector regression verifies excluded states, known IDs and recent-title reuse without network access. The parent owns native parsing, detail budgets, identity and configuration; this change makes no junior-role claim about Commvault metadata.
- **Required follow-up in parent-owned `company_feeds` prefilter:** apply the same company-aware `screening_title` before seniority/support/commercial/employment checks when company identity is available. Otherwise a company such as “Principal Support Services” can prevent detail fetching before this corrected assessor runs. Preserve original titles/IDs and mixed-location policy. This sprint deliberately does not change that prefilter.
- Reassessment happens through the existing fingerprint/version path; persisted legacy IDs and aliases are not regenerated. No database or exported job snapshot was rewritten for this sprint's cached comparison.

## Verification

- New sprint suite: **18 tests pass**, covering thermal false matches, ECE versus backend, company suffixes, company/preferred boundaries, required/preferred years/degrees, contradictory degrees/batches/cities, unknown facts, six-month accounting, legacy IDs, policy preservation and native runtime context.
- Existing relevance/employment/mixed-location suites: **22 tests pass**.
- Final `.venv/bin/python -m unittest discover -s tests -p 'test_*.py'`: **277 tests pass**. Non-failing resource warnings remain. An intermediate run encountered another agent's transient document-module syntax error; the final rerun is green without editing that module.
- `git diff --check` passes for the modified tracked assessment/evidence files.

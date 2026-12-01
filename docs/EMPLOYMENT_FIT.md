# Full-time employment screening

Assessment version 13 excludes explicit internships, apprenticeships, part-time work, contract/contractor/fixed-term engagements, temporary/seasonal roles, freelance work, volunteering/unpaid roles and training-only placements. Full-time hours do not override an internship, apprenticeship or contract classification. A possible future permanent conversion is not current permanent employment.

Permanent graduate and graduate-engineer-trainee jobs are not excluded just for having “graduate” or “trainee” in the title. Prior internship experience, mentoring interns, contract testing and full-time education do not by themselves describe the current job's employment type.

Evidence comes from the title, available structured employment fields and explicit role-level employment statements, not company/benefits boilerplate. Lever's `categories.commitment`, Ashby's `employmentType`, SmartRecruiters' `typeOfEmployment` and available OpenRoles/official JobPosting employment fields are preserved. Missing fields stay unknown: those listings remain review-only with “Full-time employment type unconfirmed; verify before applying”, not confirmed full-time matches. This is not a guarantee that every source exposes contract terms. Saved/archived listings remain resolvable; exclusions remove them from the default candidate feed, not the database. “Include excluded” deliberately still shows rejected records.

Current listing commitment metadata wins over older cached detail text. Assessment-version invalidation re-evaluates existing records without requiring a new external search or changing their first-discovery dates. Reassessment does not claim a new vacancy or prove closure.

Validation: employment-specific fixtures plus existing Python/JavaScript suites. Native feed tests use mocked responses. No applications, email sends or live model calls occur.

Primary field references: [Ashby postings API](https://developers.ashbyhq.com/docs/public-job-posting-api), [Lever postings API](https://github.com/lever/postings-api).

# Common Workday profile details — extension 0.6.1

The Profile tab now exposes middle name, phone country code, known languages, current address lines 1/2, city, state, residence country, postal code, portfolio URL, institution, separate degree and field of study, optional GPA and scale, available start date, current employment status, current employer and current title. Existing contact/social links, verified full-time months, graduation year, notice period and search salary target remain. The saved portfolio is displayed as-is, not replaced or claimed independently verified.

Save once on the website: the existing automatic-sync connection refreshes the new allowlisted values without exports. Unknown fields are blank; no institution, grade, language, employer, date or proficiency is invented. Degree and specialisation are now edited separately rather than through one misleading label. Existing profile sections/search preferences survive normal form edits.

- Additional address line is separate from line 1. Institution addresses and previous/permanent addresses cannot receive the current residence by inference.
- A generic Website proposal is unchecked until reviewed; explicit Portfolio URL uses the saved portfolio. Employer website fields remain protected.
- Current company/title sync only when Currently employed is explicitly selected, and only explicitly current-role labels map automatically. Generic/repeated company or historical employer records are not silently populated from the current job.
- GPA requires an explicitly matching employer maximum or an “out of” scale, without conversion. Missing/different scales remain manual. Backend Save rejects grades above their stated scale.
- Available dates are literal saved dates. Only native date controls or explicit YYYY-MM-DD text formats are supported; employment/education dates and ambiguous date formats stay manual.
- Known languages do not imply fluency/proficiency; multi-select/custom language widgets may need manual entry.
- Phone-country dropdowns can match unique explicit calling codes; shared/ambiguous codes are not guessed. Existing full-time/internship separation and no-overwrite protections remain.
- Compensation answers, work authorisation, demographic answers, consent and screening essays remain manual. The salary field on the website is still a search preference, not an approved application salary answer.

Reload extension 0.6.1 and refresh employer tabs for the new mapping keys; existing pairing remains valid. Refresh the local website to see the expanded form. No new permissions, model calls, automatic submissions or public profile export were added.

Validation uses a throwaway profile/database and fake native employer form: Save → reload → authenticated sync, portfolio/contact/education/current role/date filling, GPA-scale mismatch, invalid Save rejection and mobile reflow. Fixtures do not certify full Workday support; repeated history and unsupported custom widgets still require review/manual handling.

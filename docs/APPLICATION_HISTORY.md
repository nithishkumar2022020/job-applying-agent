# Record-aware work and education filling

Use the private website **Profile → Work & education history**. Load existing
history, add employment/internship or education records, and order them to match
the numbered sections on the employer form. Confirm each factual record and
save once. Paired extensions sync changes without profile exports.

Editing a record clears its confirmation. Saving merges only history into the
latest profile using `If-Match`; another history edit causes a visible conflict
instead of silently overwriting it. Existing primary-profile edits, preferences,
bookmarks and application history remain separate. Saving work history does not
recalculate full-time experience or count internships as full-time employment.

The additive private profile field is `application_history`, containing ordered
`employment` and `education` lists, each limited to 20 records. Export/sync uses
the optional `records` field on the existing schema-version-1 payload. Stable IDs
and unconfirmed records retain their positions: entry 2 cannot slide into entry
1 because the first is unconfirmed. Old flat profiles still work.

## Supported matching

- Explicit numbered Workday-style `workExperience-1` / `education-1` containers,
  or numbered work/education headings/legends.
- Employer, title, work location/city/state/country, description, employment type;
  institution, degree, major and explicit grading scale.
- Native month fields, clearly labelled month/year components, unique month
  options, and explicit `MM/YYYY` or `YYYY-MM` text formats.
- Only confirmed records fill. Numbered section 1 uses entry 1, independently of
  the current-employer or primary-education fields. Dynamic widgets still use
  existing approval/unique-choice safeguards; unsupported controls stay manual.
- Repeated unnumbered education fields, duplicate section numbering, missing
  entries, changed record identity and unconfirmed facts do not receive a guessed
  record. A currently-working checkbox remains a separate manual control.
- Month precision never invents an exact day. GPA scale mismatches do not get a
  converted grade. Existing employer answers are never overwritten.

Previously approved generic field rules cannot override a numbered history
section. Identical repeated questions with insufficient identity can receive
distinct one-time approved text answers, but are not remembered as a single
reusable answer for every occurrence.

## Validation and remaining work

The actual-DOM history fixture covers two distinct jobs (full-time/internship),
two education records, separate dates, month dropdowns, GPA mismatch, missing and
unconfirmed records, duplicate numbering, changed section identity and ambiguous
unnumbered schools. No employer traffic or submission occurs. The website editor
fixture covers add/edit/confirmation/save, unchanged total tenure, fresh-profile
merge and simultaneous-history-edit rejection. Python/Node tests validate both
ends of the sync payload.

This is not yet autonomous creation/deletion of employer history rows, record
selection for arbitrary unlabeled repeaters, all Workday custom date widgets or
full-page wizard recovery. Bounded SPA navigation is described in
`APPLICATION_WIZARD.md`. Missing employer rows stop that runner instead of
silently omitting saved history. The goal is not marked complete based on these
fixtures.

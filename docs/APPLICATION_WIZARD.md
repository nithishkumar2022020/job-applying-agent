# Bounded application-step assistance

Open the extension and expand **Assist through supported application steps**.
Approve the displayed scope and click **Complete supported steps**. This is an
explicitly approved execution loop, not a page that merely lists plans:

1. Refresh the paired saved profile. Changed/unavailable facts pause execution.
2. Fill compatible empty, high-confidence profile and confirmed history fields.
3. Check required/invalid native controls and unsupported required widgets.
4. Advance one unambiguous Next/Continue control only if the current form is
   valid and an accessible progress list proves an upcoming step exists.
5. Wait for a real step-identity change, refresh profile again, then repeat.
6. Stop at final review, missing answers/documents/consent, a record-row gap,
   changed URL, access challenge, ambiguity, repeated/stalled step or five clicks.

The runner never clicks final Submit, does not check consent, does not add/delete
history rows, and does not convert unknown values into guesses. Employers can
autosave entered facts or receive partial data when Next is clicked. Stop cannot
undo an already completed click or an employer autosave.

## What is supported and tested

The actual-DOM fixture is a deliberately unsuitable senior-role application,
not a discovered vacancy or an attempt to relax discovery filters. It runs through
contact → employment → education and reaches a visible final Submit control
without clicking it or agreeing to consent. Separate cases prove missing-answer
pause/resume, absent progress, cross-origin action refusal, click limit, stalled
step no-retry and missing history rows. No real employer traffic occurs.

The UI controller test mocks Chrome injection while testing explicit approval,
one-step execution, profile refresh before each step and changed-profile pause.
Existing attachment/final-submit regressions remain separate. No fixture result
is evidence of a successful real application.

## Boundaries and next work

This initially supports same-document/SPA steps with native fields and explicit
progress semantics. A full navigation destroys the page runtime; it intentionally
hands control back rather than claiming an invisible worker continued. Unknown
history layouts, required custom widgets, login, CAPTCHA, uploads without approved
documents and ambiguous controls require user action. Draft remaining text
answers using the grounded-answer panel, fill/review them, then restart bounded
step assistance. Existing nonempty employer answers are never overwritten.

Generic browser/ATS coverage, automatic missing-row creation, integrated approved
document retrieval and real-employer trials remain active goal work. This does
not establish an unrestricted autonomous agent or complete the overall goal.

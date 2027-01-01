# Second researcher trial

Use an isolated account or disposable profile with the candidate SMAnp wheel installed.
Review the two projects before executing any code. The Python plugins run with your permissions.
Do not use a production decision for this trial.

1. Locate the calculation in each project from its README and pyproject.toml.
   Trace the double and tie cases on paper. Note the steps performed by SMAnp.
2. Inspect each archive with `smanp plugin check --static ARCHIVE` and `smanp plugin inspect ARCHIVE`.
   If the archives are absent, run `smanp plugin build squared` and `smanp plugin build spread`.
   Compare each plugin digest with the supplied inventory when available.
3. After reviewing the source, run `python -B verify.py` from this directory.
   Expect priorities 0.2 and 0.8, spread 0.6, equal weights and zero spread for ties,
   and rejection of ratings 0 and 11.
4. If the kit includes trial.smanp, open it in a fresh profile. Decline review once
   and confirm it stays closed. Review the embedded source and approve only if you trust it.
   Run Local priority spread. Use the CLI to change the ratings to 2 and 1, then to 10 and 10.
   The method is calculation-only. It has no custom desktop editor.
   Save a copy and verify its result after reopening.
5. Record OS, runtime, package digests, files followed, expected and actual results,
   unclear steps and any help required. Repeat after corrections. Return the observations
   without including private decisions.

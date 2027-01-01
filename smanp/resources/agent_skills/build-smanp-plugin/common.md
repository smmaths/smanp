Ask for the mathematical rule, a hand-calculated example and invalid inputs.
Read `smanp plugin guide prioritizer` or `smanp plugin guide analysis`.
Run `smanp plugin examples` and copy a relevant example into a new directory
or start with `smanp plugin new --prioritizer ratings` or `smanp plugin new --analysis summary`.

Use the public smanp.plugin API. Keep the calculation in one short named function,
with units and assumptions explained alongside it. Keep Qt in ui.py.
Include worked cases with expected results independent of the implementation.
Test through calculate or run_analysis, including ties, missing data and invalid inputs.
A synthesizer analysis needs a host session. A local analysis takes AnalysisContext.

Run `smanp plugin check --static PROJECT`, then `smanp plugin build PROJECT`
and check the resulting archive with the same static command.
Report the digest, test evidence and limitations. Never grant trust on behalf of the reviewer.

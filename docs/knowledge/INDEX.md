# Knowledge index

Read [the workflow](README.md) before adding or applying lessons. Search by the task, affected paths, tool, or error; inspect applicability before reuse.

## Existing canonical sources
- [Local ReferencePath guidance](../modeling.md#local-guidance-at-a-referencepath-sample) documents when ENU roundoff makes short chords unreliable. See [the forward and reverse threshold regression](../../tests/test_path_guidance.py) for PR #23. The tolerance applies only to sample selection in guidance.
- [NAV geometry and wind](../modeling.md#14-nav-calculations) — Use one ENU origin for the reference leg, intercept and plot. Reprojecting the cut from its own start changes the eastward scale. See the [oblique and shallow-angle regression cases](../../tests/test_nav_intercept.py) before changing endpoint tolerances.

## Reusable entries

No new lessons have been extracted by this setup. Add an entry only when supported by actual evidence.

| ID / entry | Trigger and scope | Status | Last verified / evidence |
| --- | --- | --- | --- |

Use [TEMPLATE.md](TEMPLATE.md); keep details in their canonical document and link here. Do not turn this index into a transcript or broad file inventory.

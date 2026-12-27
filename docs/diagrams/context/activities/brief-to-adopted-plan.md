# Activity diagram · Brief to adopted plan

**Status:** F02 confirmation and F01 candidate activities are implemented. Full F03 checks are planned. See feature handoffs for test evidence.

**Print:** A4 portrait.

1. In Studio, open Generate floor plan and use Saved plans to select or create an owned project and choose its plan.
2. Open F02 to review and confirm a structured brief. For changes, revise the existing brief and confirm a new version.
3. In Saved plans, select the exact version and request a candidate. Resolve unsupported inputs in Requirements or retry temporary failures.
4. The provider branch adapts valid rectangular output. The fallback branch evaluates the authored catalogue and labels the reason if retrieval succeeds. If neither path succeeds, choose retry, another version, or a manual draft.
5. Compare the candidate with the active plan and review its provenance, findings, and pending checks. Move zones or edit supported walls and openings. Reject, retry with replacement confirmation, or acknowledge the checks and choose adoption.
6. If the saved head advanced, compare the current head and explicitly apply the reviewed layout against that revision. Confirm before replacing an existing dirty draft.
7. Adoption opens an unsaved working copy with the exact candidate brief attached. Choose Save draft separately. Reopen the saved revision with its source link.

[F02](../../../features/F02-requirements.md) · [F01](../../../features/F01-generation.md) · [Revision sequence](../sequences/save-revision.md)

# State chart · Candidate review

**Status:** F01 workflow verified through fixture and retrieval runs on the disposable Compose stack. Full F03 validation is planned.

**Print:** A4 portrait.

| From | Event and guard | To |
| --- | --- | --- |
| Ready | Designer requests selected exact brief and expected head | Pending |
| Pending | Owner, brief or head preflight fails | Ready with actionable error |
| Pending | Bounded provider attempt is unusable or unavailable | Catalogue eligibility |
| Pending or Catalogue eligibility | Usable canonical geometry is persisted | Review |
| Catalogue eligibility | No eligible entry | Ready with retry and manual options |
| Review | Designer edits a zone, wall or opening | Review with affected findings invalidated and acknowledgement reset |
| Review | Refresh reauthorizes source and recovers account, plan and tab copy | Review with current head known |
| Pending or Review | Refresh restores only the identity of an uncertain request | Designer can retry with the same request identity |
| Review | Retry succeeds after confirming replacement of edited review | Review of another source or replayed source |
| Review | Reject | Ready, private immutable source retained |
| Review | Base advanced | Comparison required |
| Comparison required | Designer reviews latest for this candidate and explicitly applies the layout against that revision | Adopted unsaved draft |
| Comparison required | Another revision arrives before application | Comparison for the new head |
| Review | Checks acknowledged and dirty replacement confirmed, if needed | Adopted unsaved draft |

The active plan and revision history stay intact during generation and review. Adoption is a working-copy action. A separate save writes the revision.

[Feature evidence](../../../features/F01-generation.md) · [Draft state](plan-draft.md)

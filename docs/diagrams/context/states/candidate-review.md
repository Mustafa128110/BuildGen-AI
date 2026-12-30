
# State chart · Candidate review

**Status** F01 review and F03 automatic validation are implemented in Saved plans.

**Print** A4 portrait.

| From | Event and guard | To |
| --- | --- | --- |
| Ready | Designer requests selected exact brief and expected head | Pending |
| Pending | Owner, brief or head preflight fails | Ready with actionable error |
| Pending | Bounded provider attempt is unusable or unavailable | Catalogue eligibility |
| Pending or Catalogue eligibility | Usable canonical source is persisted | Review source, checking exact candidate report |
| Catalogue eligibility | No eligible entry | Ready with retry and manual options |
| Review source or review copy | Commit a zone, wall or opening edit | Review copy with new draft token and exact source brief, earlier report hidden and acknowledgement reset |
| Checking | Current report returns and matches the exact snapshot | Ready for acknowledgement with matching findings |
| Checking | Report fails or does not match the current snapshot | Validation unavailable. Keep the candidate in review and disable acknowledgement and adoption |
| Validation unavailable | Retry validation | Checking the same captured snapshot |
| Ready for acknowledgement | Acknowledge the current report | Acknowledged for that report only |
| Review | Refresh | Reauthorize source and recover account, plan and tab copy, request matching report and reset acknowledgement |
| Pending or Review | Refresh restores only an uncertain request identity | Retry with the same request identity |
| Review | Confirm replacement and retry | Reset acknowledgement. A new source or replay gets its own review and report |
| Review | Reject | Ready. The immutable source is retained |
| Review | Base advanced | Compare latest head with its linked brief in a separate preview. Acknowledgement resets |
| Comparison required | Another revision arrives before application | Comparison for the new head |
| Acknowledged | Current matching report is still active, verify reviewed head where required, confirm replacement of dirty draft where required | Adopted working draft. Starts its own report using the source brief and reviewed save base |

A late validation response cannot change the active findings or enable acknowledgement. An edit, replacement, comparison of an advanced head, or a new report invalidates the previous acknowledgement. Structural defects block adoption. A completed report with advisory failures or unknown findings can be acknowledged and adopted. Adoption is an unsaved working-copy action. Save appends a revision separately.

[F01 workflow](../../../features/F01-generation.md) · [F03 evidence](../../../features/F03-validation.md) · [Draft state](plan-draft.md)

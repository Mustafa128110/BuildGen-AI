# State chart · Candidate review

**Status:** planned design for F01, F03, F04 and F10. State labels below describe workflow concepts. Confirm actual persisted state or events at implementation.  
**Print:** A4 portrait.

## Candidate lifecycle

| From | Event and guard | To |
| --- | --- | --- |
| Awaiting candidate | Compatible generation or labelled retrieval returns schema-valid geometry | Awaiting validation |
| Awaiting candidate | Provider fails and compatible fallback is unavailable, or output cannot be used | Unresolved |
| Awaiting validation | Check result available | Ready for review, with outcome attached |
| Ready for review | User rejects the proposal | Rejected |
| Ready for review | User approves and the adoption rules permit the candidate on its current base | Adopted |
| Ready for review | Adoption is attempted against a stale base | Conflict for recovery |

Keep validation outcome separate from lifecycle state. The permissions for adopting a plan with failed checks, and the way recovery or retry works, still need to be agreed. A timeout or unsupported repair stays unresolved and leaves the existing geometry intact.

## Evidence

[Generation](../../../features/F01-generation.md) · [Validation](../../../features/F03-validation.md) · [Repair](../../../features/F04-repair.md) · [Plan and revision decision](../../../progress/decisions/0001-plan-revision-contract.md)

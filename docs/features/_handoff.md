# Feature handoff format

Start this record when a feature chat receives its researched brief. Use the owner's prompt or revised SRS to define the approved scope. Agree on diagram files before implementation, then complete the remaining fields as evidence becomes available.

| Field | Record |
| --- | --- |
| Identity and status | Feature ID, milestone, and `planned`, `existing prototype`, `preview`, or `implemented` with a qualifying note. Link acceptance IDs and source brief when available. |
| Start here | Page, action, router, or exported use case that starts the feature. |
| Changes delivered | Name the feature or issue fixed. Briefly explain the behavior delivered or the problem and its solution. Point to the relevant paths and symbols and link to verification evidence. Record this in Markdown and keep it concise. |
| Code map | Actual path and symbol → responsibility → caller or consumer. Cover the UI, API, domain logic, and storage path that the next agent needs to trace. Label proposed paths as such and avoid listing unrelated files. |
| Contracts and need | Public input/output, errors, permissions, data version, owning module, consumers, and why the boundary is needed. Link the authoritative schema and examples when available. |
| PostgreSQL and artifacts | Tables or fields changed, migration, keys/constraints/ownership, existing-data handling, and storage impact. If a feature consumes existing records or computes a view, record the reused contract and why no schema change is needed. |
| Acceptance and evidence | Expected user-visible result, failure paths, feature-specific tests and fixtures, commands run and their results. Record exact manual checks and any unverified behavior. |
| Approved diagram scope | Before implementation, record the owner's agreement on each exact repository path, whether to create or update it, and why. Record an explicit agreement if no diagram changes are needed. Link the approved brief or identify the approval in the feature chat. |
| Diagram delivery | Link only the approved diagram files that were created or updated, with the code, migration, or fixture that supports each change. If another file is needed, explain why and get approval before editing it. Record any approved additions to the scope. |
| Follow-up | Limitations, enhancements worth discussing, and decisions that need owner approval. Keep tentative ideas visibly separate from shipped behavior. |
| Verification reference | Commit or PR once available. If the work is still local, say so. |

Use branch/PR history for chronology. Keep the current handoff focused on what the next agent needs to continue. Use the [maintenance record](../progress/maintenance.md) for shared fixes without a single feature owner and link to the entry if it affects this feature.

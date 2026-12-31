# BuildGen progress

Open this folder as the entry point for an Obsidian view, or browse the relative Markdown links in Git. Open the repository as the vault if you want links to features, source code, and tests to resolve.

| File | Maintain when |
| --- | --- |
| [Decisions](decisions.md) | A shared architecture decision is made, changed, or deferred. Record its status and a short rationale. |
| [Code map](codebase.md) | A runtime entry point or a cross-feature dependency changes. Link detailed feature maps rather than listing every file. |
| [Maintenance](maintenance.md) | A shared fix has no single feature owner. This file also owns the source-comment policy. |

## Milestone status

The [FYP-I schedule](../project-context.md#fyp-i-implementation-schedule) sets planned scope. The [feature index](../features/index.md) and handoffs describe current evidence.

| Status | Milestone |
| --- | --- |
| Verified | Compose API connects to PostgreSQL as `buildgen_app`. The connection probe wrote and read a temporary table. |
| Implemented | [Password authentication](../features/authentication.md) uses PostgreSQL accounts, unique usernames and emails, readable form validation, and revocable sessions. |
| Owner follow-up | OTP delivery, verified email enrollment and recovery. |
| Implemented and verified | [Canonical geometry and revisions](../features/projects-revisions.md), including PostgreSQL concurrency and two-tab conflict recovery. |
| Implemented and verified | [F02 custom design requirements](../features/F02-requirements.md), including exact brief versions and legacy upgrade on disposable PostgreSQL. |
| Implemented and verified | [F01 floor plan generation](../features/F01-generation.md), including exact brief use, labelled fallback, editable review, transactional source links and two-tab recovery on disposable PostgreSQL. |
| Implemented and verified | [F03 floor plan validation](../features/F03-validation.md), including exact historical brief linkage, transient draft reports and the edited adoption workflow on disposable PostgreSQL. |
| Implemented and verified | [F05 interactive 2D editor](../features/F05-editor.md) uses persisted heads, canonical SVG edits and validation, with immutable save and stale-draft recovery. |
| Implemented and verified | [F06 real-time 3D visualization](../features/F06-visualization.md) orbits the same saved or draft geometry, updates after committed edits, and retains the losing view during stale-save recovery. |
| Implemented and verified on dev | [F07 architectural measurements](../features/F07-measurements.md) shows the selected room's dimensions and polygon area from the committed snapshot. Authored rooms were tested through resize and imported rooms through translation. |
| Verified on dev with a live ResPlan worker | A confirmed structured brief with an entrance target generated an editable candidate, passed through F03 review and adoption, and reopened after a Studio edit, 3D review and save. See the [core workflow test](../../tests/README.md#live-resplan-core-workflow). |
| Planned | F04, F08, F09 and F10 previews and the remaining structured visual-input workflow. |

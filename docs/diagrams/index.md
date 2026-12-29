# BuildGen diagram index

Give a diagram chat only the relevant Markdown context file under `context/`. Each file defines its own scope, status, evidence, and A4 orientation. Use feature records to determine which files to update, then check relationships, class names and transitions against source evidence. Keep current implementation, research previews and target designs clearly labelled.

| Diagram | Context | What it answers |
| --- | --- | --- |
| ERD | [PostgreSQL data model](context/erd.md) | How accounts, projects, briefs, plans and revision history relate. |
| Class | [Authentication and plan contracts](context/class.md) | How implemented authentication and revision types relate. |
| Component | [Current system](context/components/system.md) | Which runtime components communicate and through what interfaces. |
| State chart | [Candidate review](context/states/candidate-review.md) | Which events and guards change a candidate's lifecycle. |
| State chart | [Plan draft and save](context/states/plan-draft.md) | How the editor transitions through unsaved changes, save, and conflict recovery. |
| Object | [Sample project reference](context/objects/project-reference.md) | What one concrete, test-backed instance contains. |
| Object | [Two-room canonical fixture](context/objects/two-room-plan.md) | Which geometry elements and references a concrete plan contains. |
| Sequence | [Confirm brief](context/sequences/confirm-brief.md) | How review, confirmation, retry and exact reopening work across browser, API and PostgreSQL. |
| Sequence | [Request floor plan candidate](context/sequences/request-floor-plan-candidate.md) | How the exact brief, bounded provider, catalogue and immutable source interact. |
| Sequence | [Save revision](context/sequences/save-revision.md) | How the verified save and stale conflict flow across components. |
| Sequence | [Validate plan snapshot](context/sequences/validate-plan-snapshot.md) | How an authorized preview validates its exact geometry and linked brief and ignores late responses. |
| Sequence | [Password sign-in](context/sequences/password-sign-in.md) | How credentials become a revocable session and how member routes check it. |
| Activity | [Brief to adopted plan](context/activities/brief-to-adopted-plan.md) | What the user and system do at each decision. |

## Source and print workflow

1. When a feature lands, update affected contexts using the verified code, schema, tests or fixture values. Preserve common names and identities across diagram types.
2. In a separate diagram chat, generate PlantUML from one context. Ask it to flag missing facts. Review the resulting relationships, roles, and conditions against the cited evidence.
3. Store approved editable diagram text under [source/](source/README.md). Render to SVG and place it on an A4 page in the indicated orientation. Use roughly 15 mm margins as a starting point, check the final PDF at print size, and split dense diagrams into separate views.
4. Record the evaluation commit or tag when printing. Current working-tree contexts may include changes beyond the last Git commit, so use the approved evaluation snapshot for the exported pack.

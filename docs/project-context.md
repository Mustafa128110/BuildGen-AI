# BuildGen FYP context

BuildGen is the **Constraint Aware Residential Design Assistant**, a BS Computer Science final-year project at SZABIST Karachi. It turns a confirmed written brief and structured visual input into an editable floor plan, supports geometry review in 2D and 3D, and produces traceable handoff artifacts.

## Scope and milestones

- The prototype targets single-storey, rectilinear residential plans within one Karachi jurisdiction and plot category. Exact applicability and rule versions still need confirmation.
- FYP-I targets 31 December 2026, with 5 January 2027 as the preferred demonstration date. Deliver F01, F02, F03, F05, F06, and F07. Demonstrate one supported repair, one labelled sample rule, one basic IFC handoff, and a two-candidate comparison as previews for F04, F08, F09, and F10. Structured canvas input belongs in FYP-I.
- FYP-II completes those four previews and adds calibrated sketch tracing and preliminary quantities and costing. Account and project management and revision history support the workflow.
- Intended use is concept review, design comparison, BIM handoff, and preliminary quantity review. Permit certification, structural safety certification, MEP, surveying, unrestricted multi-storey design, and construction-ready estimates are outside scope.

See the [feature index](features/index.md) for current progress and the [architecture](architecture.md) for implementation boundaries. Milestones describe intended deliverables. Feature records describe what is evidenced in the checkout.

## FYP-I implementation schedule

Source: the user-provided schedule titled **12.1. FYP-I**. Month numbers are relative to that schedule. This table records planned work.

| Workstream | Planned steps and months |
| --- | --- |
| [Shared geometry and REST interfaces](progress/decisions/0001-plan-revision-contract.md) | **Month 1:** metric geometry, stable IDs and revision records. **Months 1–2:** React requests, FastAPI responses and error states. |
| [F01 · Natural-language floor plan generation](features/F01-generation.md) | **Months 1–2:** dataset rights, candidate fixtures and retrieval. **Months 2–3:** prompted generation and fallback integration. |
| [F02 · Custom design requirements](features/F02-requirements.md) | **Months 1–2:** connect and confirm structured brief fields. |
| [F03 · Automatic floor plan validation](features/F03-validation.md) | **Months 2–3:** schema, overlap, containment and connectivity checks. **Month 3:** highlight geometry issues in the editor. |
| [F05 · Interactive 2D floor plan editor](features/F05-editor.md) | **Months 1–2:** connect the existing canvas to editable geometry. **Months 2–3:** undo/redo and save/reopen revisions via REST. |
| [F06 · Real-time 3D visualization](features/F06-visualization.md) | **Months 2–3:** synchronize the existing 3D view after applied edits. |
| [F07 · Architectural measurements and information](features/F07-measurements.md) | **Months 2–3:** refresh room dimensions, labels and areas. |
| System integration and testing | **Months 3–4:** brief-to-3D demo, error recovery, UI refinement, and working previews for F04, F08, F09 and F10. **Month 4:** pilot, defect fixes and rehearsal. |

## Research and evidence

Compare retrieval, prompted generation, and adapter-tuned generation where feasible. Measure schema validity, hard constraints, area error, adjacency, correction effort, latency, and peak GPU memory. Preserve raw and repaired results separately. Split by source building or design family to reduce leakage.

BuildGen ResPlan 70/30 is the integrated spatial model for layout inference. Optional Qwen2.5-7B-Instruct chat prepares an unconfirmed structured brief, and the separately evaluated Qwen 1.5B fine-tuning experiment is research evidence. Report served-worker results separately from offline renderer refinements. Authored fixtures and compatible retrieval support reproducible app tests. Record exact dataset releases, permissions, and anonymization as applicable before incorporating data. The held-out and reviewer sample sizes are provisional. [F01 handoff](features/F01-generation.md)

## Feature briefs

Each implementation chat receives its feature ID and the owner's researched brief or revised SRS. Use those to refine the acceptance criteria in the feature record. If a brief changes a milestone or a cross-feature contract, record the decision where later chats can find it. This context is a repository reference for the user-supplied proposal and SRS process.

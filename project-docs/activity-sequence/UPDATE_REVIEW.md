# Review against the updated SRS and proposal

Reviewed 4 December 2026. **Updates were required and have been applied.** The set remains 11 activity diagrams and 10 sequence diagrams. Three workflow changes affect generation fallback, live draft visualization and the sample-rule demo. Phase labels and source references also changed. Existing diagrams already cover the remaining committed workflows.

## SRS check

The current source is `../SRS.docx`. Its text was compared paragraph by paragraph with `../Document_A_SRS_Ready_Specification.docx`, which the previous diagram collection used. The updated file still identifies itself as version 1.1, dated 26 October 2026; this review uses the supplied file contents rather than inferring a new version number. File hashes are recorded in `source-baseline.json`.

| Updated SRS location | Previous diagram gap | Applied correction |
| --- | --- | --- |
| Sections 1.4, 2.2, 2.5 and 4.7; UC07; FR-F1-02 | Generation was described as retrieval first with model availability gated. A failed provider ended the activity without tracing the retrieval fallback. | A03 and S02 now make prompted generation a FYP-I target and explicitly show the offered, labelled retrieval fallback after generation failure or unavailability. The user selects the fallback; its candidate keeps retrieval provenance. A changed mode/request body uses a new idempotency key. No automatic reclassification of retrieval as AI is introduced. |
| Sections 4.8 and 4.11; UC08/UC11; FR-F6-02 | A06 was saved-revision-only, S05 showed only backend reads, and the edit workflow omitted live draft 3D. | A04/S03 reference immediate draft refresh. A06/S05 show an applied 2D edit refreshing 3D and provisional measurements from the same draft, an explicit UNSAVED label, ordinary save handling, and saved-revision identity after successful persistence. E29/E30 remain saved-revision endpoints. Late saved responses cannot replace an active draft preview. A01 now reflects both contexts. |
| Section 4.15; UC15 alternate flow and preconditions; FR-F8-01 | A09/S08 handled only verified packs and unknown outcomes. They omitted the configurable sample-rule demo. | A09/S08 now separate the labelled FYP-I sample threshold evaluation from verified local-rule assessment. Demo outcomes cannot become local compliance conclusions. Unverified packs and missing inputs remain unknown. No numeric or legal threshold is invented. |
| Sections 1.4, 3.1, introduction to Section 4, and UC10/UC13/UC14/UC15/UC16 targets | Existing labels did not reflect the revised preview/completion boundaries; quantity computation was not clearly deferred to FYP-II. | A05/S04: one supported repair-case preview in FYP-I, full repair in FYP-II. A07/S06: basic IFC preview in FYP-I, full IFC in FYP-II. A08/S07: quantities and preliminary costing in FYP-II. A09/S08: one configurable sample-rule preview in FYP-I, verified local rules in FYP-II. A10/S09: two-candidate comparison preview in FYP-I, full alternatives in FYP-II. A01 reflects this split. |
| Sections 2.1, 2.4, 3.3 and 3.4 | Current source references needed updating. | The React/TypeScript to FastAPI REST to PostgreSQL architecture already matches the revised SRS. The source basis now points to the updated SRS and final Word proposal; the retained technical contracts apply where consistent with the revised behavior. |

Authentication, ownership, immutable revisions, save conflicts, explicit candidate adoption, bounded repair outcomes, IFC verification/download, partial pricing, revision history and calibrated tracing remain valid. UC01-UC18 identifiers and the actor model are unchanged. No additional standalone diagram is required for the simple supporting use cases.

## Project proposal check

The current source is `../FYP Project Proposal.docx`, read in full, including its feature and schedule tables. Its requirements were checked against the diagrams. An earlier proposal copy is no longer present at its previous path, so this is a current-requirements coverage check, not a claimed exact old/new proposal diff.

| Proposal location | Finding | Effect on diagrams |
| --- | --- | --- |
| Sections 1-6 and 11.1 | Human-supervised single-storey rectilinear layouts, written/structured visual input, validation, bounded repair, editing, 3D, measurements, IFC, alternatives and partial costing are retained. | Existing overall coverage remains sufficient. No new actor, feature family or runtime service is needed. |
| Section 5 | Retrieval uses the same validation pipeline; Qwen produces structured geometry; repair is bounded; users approve revisions; all saved views/reports share a revision. | Existing architecture and approval boundaries remain correct. S02 now makes the retrieval fallback interaction explicit. Draft previews are an unsaved context, not a second saved source of truth. |
| Sections 5-7 and 9 | Training, dataset rights, hardware feasibility and optional larger-model/HouseDiffusion work are research dependencies, not ordinary browser interactions. | No training-service, external model API or data-ingestion actor is added. Model unavailability remains visible. |
| Sections 6 and 9 | Rule applicability and priced items require reviewed sources; unknown and unpriced scope must remain visible. | Verified local assessment and costing safeguards remain. The new sample demo is separately labelled. |
| Sections 10-12 | Student responsibility assignments and relative-month planning concern delivery organization. | Students are not invented as runtime actors. Scope labels follow the more specific updated SRS definitions below. |

## Remaining document differences and open contract detail

1. **Phase wording differs.** The proposal Section 12.1 includes repair and IFC work broadly in FYP-I; Section 12.2 schedules rule checking and alternatives in FYP-II. The updated SRS is more specific: limited FYP-I repair/IFC/rule/alternatives previews, followed by full FYP-II delivery. The diagrams use those explicit SRS preview definitions without claiming that the proposal schedule was rewritten or formally reconciled.
2. **Older technical planning files remain stale in places.** Documents B/C and their API cards still contain the older weekly timing, model gate and quantity-delivery labels. Diagram phase labels now follow the updated SRS. Ownership, idempotency, revision, validation and saved-output contracts remain in use because the updated SRS retains/references them. The broader planning package was not rewritten as part of this review.
3. **The sample-rule interface is not specified.** UC15 now requires a separate demo, but Document C/OpenAPI does not define its hosting, request/response DTO, persistence or interaction with the verified-pack report. A09/S08 show the required conceptual separation and mark this contract as TBD. They do not invent a new REST route, pass unverified data through the legal-rule engine, or claim a persisted compliance report for the demo. The exact sample predicate and threshold remain configurable rather than fabricated.
4. **Dates are targets, not workflow changes.** The SRS names a 31 December 2026 build target and a preferred 5 January 2027 demo. The proposal retains relative months. These do not change interaction order and are not inserted as runtime actions or asserted as approved university deadlines.

## Diagram changes and validation

Behavior changes: A01, A03, A04, A06, A09, A10, S02, S03, S05, S08 and S09. Phase-only label changes also affect A05, A07, A08, S04, S06 and S07. A02, A11, S01 and S10 retain their workflows and scope. Every individual SVG/PNG now carries a visible scope caption, so phase information accompanies images inserted into another document. The PDF front matter, HTML index, coverage notes and source references have been updated.

The complete collection is regenerated in PlantUML source, SVG, PNG, PDF and offline HTML form, with a refreshed ZIP archive. Validation checks cover PlantUML rendering, the 21 complete source/image sets, local HTML links, PDF page count/order and visual page review. These checks validate documentation output; they are not application acceptance-test results.

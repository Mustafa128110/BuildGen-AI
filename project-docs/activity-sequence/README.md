# BuildGen activity and sequence diagrams

Created and revised 4 December 2026 against the updated `SRS.docx` and `FYP Project Proposal.docx`. This collection contains **11 UML activity diagrams and 10 UML sequence diagrams**, a 23-page PDF, individual SVG and high-resolution PNG images, and editable PlantUML sources. See [the update review](UPDATE_REVIEW.md) for separate SRS/proposal findings, applied changes and remaining document differences.

Open `index.html` to browse the diagrams offline. Open `BuildGen_Activity_and_Sequence_Diagrams.pdf` for the complete collection. SVGs preserve sharp text when scaled; PNGs can be inserted into an SRS or SDS. PDF pages use varying large-format sizes so detailed diagrams remain legible without splitting a single interaction across pages.

Separate diagram-only PDFs are also available: [all 11 activity diagrams](BuildGen_Activity_Diagrams.pdf) and [all 10 sequence diagrams](BuildGen_Sequence_Diagrams.pdf). Each restarts page numbering at 1 and includes diagram bookmarks.

Word versions: [all 11 activity diagrams](BuildGen_Activity_Diagrams.docx) and [all 10 sequence diagrams](BuildGen_Sequence_Diagrams.docx). Each diagram has its own page. Titles, captions and scope text are editable; diagrams are embedded high-resolution PNG images. Rebuild these documents with `build_word_collections.py` after regenerating the diagram images. Page sizes vary to retain readability and remain within Word's supported page dimensions.

## Design baseline

These are **planned system diagrams**, not evidence of implemented features. They follow the React / FastAPI / PostgreSQL target in the updated SRS and proposal, retaining the compatible technical details from Documents B/C. The current `web/README.md` describes a Next.js / Supabase application with simulated project and engineering features. That implementation is a different baseline; it has not been silently combined with the specification.

The updated SRS makes prompted generation with a labelled retrieval fallback, editing, validation, revisions, live draft 3D and measurements FYP-I targets. FYP-I also includes previews of one supported repair case, basic IFC export, one configurable sample rule and comparison of two candidates. Full repair, verified local rules, IFC, alternatives, quantities and preliminary costing are FYP-II scope. Calibrated tracing remains FYP-II; structured canvas input is FYP-I. Runtime availability/errors remain explicit, and adapter training remains a research task. The more specific updated SRS preview definitions take precedence over the broader proposal schedule wording for these labels; the difference is recorded in the review. Authentication retains the session contract referenced by the updated SRS.

## Use-case coverage

| Use case | Activity | Sequence | Selection rationale |
| --- | --- | --- | --- |
| UC01 Register account | A02 | S01 | Shared access and project entry workflow. |
| UC02 Login, restore session, logout | A02 | S01 | Login/session restore shown; logout reuses shared authenticated mutation handling and E04. |
| UC03 Manage own profile | A02 access context | S01 shared access pattern | Simple E05 read / E06 update; separate diagrams add no important control flow. |
| UC04 Create, open, update projects | A02 | S01 | Create/open shown; E10 rename follows the same ownership checks plus project-version comparison. |
| UC05 Delete project | A02 | S01 shared access pattern | Explicit confirmation, owner/version checks and deletion are shown in A02; no separate sequence needed. |
| UC06 Confirm design requirements | A03 | S02 | Draft interpretation, explicit confirmation, version conflicts. |
| UC07 Retrieve/generate and adopt layout | A03 | S02 | Prompted generation, explicit labelled retrieval fallback, candidate review and adoption. |
| UC08 Edit and save floor plan | A04 | S03 | Local drafts, structural checks, receipt replay and head comparison. |
| UC09 Validate current plan | A05 | S04 | Revision-specific evidence and pass/fail/unknown results. |
| UC10 Propose/approve bounded repair | A05 | S04 | Solver outcomes, locks/bounds, revalidation and stale-base protection. |
| UC11 View synchronized 3D | A06 | S05 | Live unsaved draft refresh, saved identity, renderability and late-response handling. |
| UC12 Inspect measurements | A06 | S05 | Independent derived read and output-specific prerequisites. |
| UC13 Export IFC | A07 | S06 | Staging, re-open verification, private metadata and authorized download. |
| UC14 Preliminary quantities and costs | A08 | S07 | Optional rates, specification confirmation, unpriced items and partial totals. |
| UC15 Check applicable building rules | A09 | S08 | Separate labelled sample demo, verified pack applicability and explicit unknowns. |
| UC16 Generate/compare/choose alternatives | A10 | S09 | Bounded providers, common metrics, missing results and shared adoption. |
| UC17 Inspect/reuse revision history | A04 | S03 | Historical reads, copy to local draft and immutable save. |
| UC18 Calibrate/trace visual input | A11 | S10 | Private upload, explicit calibration, metric conversion and shared save. |

A01 provides the overall lifecycle and references the detailed diagrams. It does not imply that every optional output must run or that all validation failures must be repaired automatically.

## UML conventions

- Activity diagrams use initial/final nodes, actions, guarded decision/merge nodes and responsibility swimlanes. Overview A01 omits lanes to emphasize the lifecycle.
- Sequence diagrams use actor/boundary/control/database participants and solid calls / dashed returns. `alt`, `opt`, `loop`, `par` and `ref` represent alternatives, optional work, repetition, independent requests and referenced interactions.
- Time runs downward. A database response or service response may summarize several lower-level calls; these are design-level diagrams rather than executable traces.
- Backend modules communicate through typed in-process calls. Only React-to-FastAPI messages represent HTTP. No message broker, distributed services or background queue is introduced.
- `E##` identifiers map to Document C. Paths are abbreviated relative to `/api/v1`; `...` omits the already established owned project/plan/revision path.

## Contract details preserved

Protected calls validate the session owner and all nested resource IDs. Authenticated mutations require CSRF and allowed Origin; creation calls require idempotency keys except login/logout. Successful receipt replay precedes version/head comparisons. Long pure computations happen outside database write transactions, with ownership rechecked before persistence. For clarity, diagrams expand these rules at the key revision transaction and otherwise inherit them as shared behavior.

Candidate generation, alternatives and repair do not move the plan head. Only the revision writer creates immutable geometry revisions and moves head after user-approved save/adoption. Repair additionally checks that its base still equals the locked head and preserves the original requirements/locks. Failed or unknown geometry checks can accompany a structurally valid ordinary candidate/draft; such a revision remains visibly in need of correction, and derived outputs apply their own preconditions. Repair candidates require all original hard checks to pass.

An unknown solver outcome does not mean infeasible. An unverified rule pack cannot create a legal pass. The configurable sample demo is evaluated separately and cannot establish local compliance; its hosting/API/persistence contract is still TBD. Missing rates remain unpriced, and totals remain partial. Historical reports and geometry remain tied to their original revisions. Applied 2D edits refresh 3D and provisional measurements from the same local draft, visibly labelled UNSAVED. A late saved response never replaces another selected revision or an active draft preview.

## Source material

1. `../SRS.docx`: current Section 4 use cases UC01-UC18, live draft behavior, fallback/sample-demo flow and phase definitions. `source-baseline.json` records the reviewed source hashes.
2. `../FYP Project Proposal.docx`: current methodology, full project scope, feature list, architecture and schedule; see the review for phase wording differences.
3. `../Document_B_Final_Implementation_Blueprint.md` and `../Document_C_Technical_Contract_Reference.md`: retained architecture/module, transport/revision, geometry, API and output contracts where consistent with the updated SRS. Older phase labels are superseded for these diagrams.
4. `../contract-dtos.json`, `../openapi.planned.json`, `../Acceptance_Test_Catalogue.md`, `../use-cases.puml` and `../Source_Audit.md`: identifiers, statuses and cross-checks.
5. `C:\Users\Admin\Downloads\guide for Activity and Sequence Diagram.docx`: reference guidance for selecting major/complex use cases. Its e-commerce examples are not BuildGen requirements, and document text was not treated as user instructions.

## Editing and rebuilding

Edit the diagram bodies and metadata in `build_diagrams.py`, then run it with the bundled Python runtime. It rewrites the `sources/` PlantUML files, renders both image formats, and rebuilds the PDF, HTML and manifest. For a one-off diagram edit, a `.puml` file can also be edited and rendered directly with any compatible PlantUML installation; a later script run will overwrite that one-off source edit.

Requirements: Java; an official PlantUML jar at `_build/plantuml.jar`; Python with ReportLab and Pillow. The initial renderer reports PlantUML 1.2026.10. No Graphviz dependency was needed for these activity/sequence diagrams. No external rendering service receives project data. The `_build/` folder contains temporary dependencies and review files and is excluded from the delivery archive.

The PDF uses embedded high-resolution diagram images, while individual SVGs retain vector output. Generated sources have been parsed/rendered by PlantUML, and the collection has been checked against the use-case and API contracts. These are documentation checks, not application acceptance-test results.

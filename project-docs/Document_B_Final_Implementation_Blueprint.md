# Document B Final Implementation Blueprint

Version 1.0, 25 October 2026. Planning specification only. Finality means internally reviewed planning baseline; university/supervisor approval and application implementation are not asserted. Document A is the SRS-ready full-system specification. Document C and its machine-readable companions are the technical contract authority. `Source_Audit.md` records source precedence and discrepancies. All engineering work is planned until observed acceptance evidence exists.

## 1. Project scope and decisions

Build one local modular monolith for human-supervised, single-storey rectilinear residential concept design, with explicit constraints, editable geometry, bounded repair, IFC and limited quantities/costs. Keep React and FastAPI separate at the HTTP boundary; keep backend modules in one process and one PostgreSQL database. One private local artifact directory is sufficient. No Kubernetes, distributed services, message broker, background queue, Redis, vector database or public hosting is needed.

The university schedule replaces proposal relative months for FYP-I. Week 4’s literal “26–10 Oct 2026” remains unresolved; W4–6 tasks are historical obligations to verify, not completed milestones. The 26 October SRS-ready baseline covers all planned features with honest statuses. Midterm requires a connected account/profile/project workflow and SRS/ERD/use cases/presentation, not 40% or trained AI. FYP-I final requires at least 40% against an approved completion basis plus SRS/SDS/tests/results/diagrams/evaluation.

Material decisions: immutable whole-revision JSONB avoids divergent room/wall exports; composite relational keys protect ownership scope; a single revision writer prevents modules from fighting over head updates; typed provider adapters allow retrieval first without changing the frontend; synchronous bounded operations avoid job infrastructure; authenticated server sessions avoid browser token persistence and support logout revocation. Additional SQLAlchemy/Alembic/psycopg, Vite and password-hashing/test libraries are implementation utilities, not substitutions for the proposal stack. Pin versions after a compatibility check rather than invent a tested combination.

Preserve proposal research limits: permissions before use, source-family split separation, raw/repaired result separation, measured compute feasibility, no assumed benefit over retrieval, one primary learning route after pilot, optional larger Qwen/HouseDiffusion only after evidence. Training is offline. Optional rendering/furniture/automatic sketch interpretation never displaces committed integration work.

## 2. System architecture

```mermaid
flowchart TB
 U[Residential designer] --> WEB[React TypeScript application]
 WEB --> SVG[SVG editor and local draft]
 WEB --> THREE[Three.js revision renderer]
 WEB -->|same origin JSON and session cookie| API[FastAPI API v1]
 subgraph MONO[One modular monolith]
 API --> ID[Identity and projects]
 API --> REQ[Requirements and revisions]
 API --> GEN[Retrieval and model adapters]
 API --> GEO[Geometry validation and measurements]
 API --> REP[Bounded repair adapter]
 API --> OUT[IFC quantities and rule reports]
 GEN --> GEO
 REP --> GEO
 OUT --> GEO
 REQ --> GEO
 end
 ID --> DB[(PostgreSQL)]
 REQ --> DB
 GEN --> DB
 REP --> DB
 OUT --> DB
 OUT --> FILES[Private local artifacts]
 GEN --> MODEL[Optional local Qwen inference subprocess]
 REP --> SOLVER[OR-Tools bounded subprocess]
 FILES --> IFC[External IFC viewer]
 DATA[Permissioned dataset and rate rule manifests] --> GEN
 DATA --> OUT
```

Frontend owns interaction, local draft/undo, view transforms and camera. Backend owns trusted validation, authorization, persistence, canonical measurements, provider execution and export/report derivation. PostgreSQL owns structured records and immutable snapshots; files contain only private input/export bytes. Pure geometry functions import no HTTP, database, UI or model framework.

Module boundaries and typed interfaces are enumerated in C5. Router → service → repository is the direction of calls. Revisions service is the sole writer of saved plan geometry/head. Generation and repair return candidates; they do not save over the current plan. Geometry checks are shared by retrieval, generation, repair, export and research metrics. No internal HTTP calls are required.

## 3. Development environment and repository structure

```text
buildgen/
  web/                         React TypeScript Vite application
    src/app/                   routes providers API client error boundary
    src/features/              auth profile projects requirements editor candidates
                               validation repair measurements visualization exports quantities
    src/contracts/             generated or checked DTO types from OpenAPI
    src/geometry/              pure view transforms and draft helpers
    tests/                     component and browser integration tests
  api/
    app/main.py                app composition only
    app/core/                  settings DB session errors logging limits auth dependencies
    app/modules/               identity projects requirements revisions generation validation
                               repair measurements visualization ifc quantities compliance
                               alternatives artifacts
      <module>/router.py       HTTP boundary
      <module>/schemas.py      Pydantic DTOs
      <module>/service.py      domain behavior transaction orchestration
      <module>/repository.py   owned persistence queries where needed
    app/geometry/              schema invariants topology measurement wall void utilities
    migrations/                Alembic versions
    tests/unit/                pure checks and provider fixtures
    tests/integration/         real PostgreSQL and filesystem lifecycle
  contracts/                   OpenAPI JSON Schema example payloads version manifests
  fixtures/authored/           labelled synthetic geometry no restricted datasets
  research/                    rights audit split manifests configs metrics no API training
  docs/srs/ docs/sds/ docs/tests/ docs/demo/
  var/                         ignored private artifacts trace data and logs
  .env.example                 names and safe placeholders only
  README.md                    setup migration seed demo test commands
```


Setup order for the future implementer:

1. Inventory Windows/WSL choice, Python/Node/PostgreSQL versions, RAM/storage and GPU driver. Use native local CPU application first. Choose one supported Python minor compatible with Shapely/OR-Tools/IfcOpenShell wheels; Python 3.11 is the initial compatibility candidate, not an asserted validated lock. Use an available supported Node LTS, verify Vite/TypeScript, and pin exact resolved versions in lockfiles. Keep optional ML dependencies in a separate environment to prevent midterm dependency conflicts.
2. Create Git repository and the directory skeleton, .gitignore and .env.example. Install core FastAPI/Pydantic/Uvicorn, SQLAlchemy/psycopg/Alembic, pwdlib Argon2 and testing libraries. Install React/TypeScript/Vite/router/testing dependencies. Defer Three.js, Shapely/solver/IFC and ML imports to their feature gates.
3. Create PostgreSQL `buildgen_dev` and isolated `buildgen_test`; use a migration role for DDL and a runtime role restricted to application data. DATABASE_URL comes from environment; do not log it or commit secrets. Test engine/session lifecycle and readiness with real SELECT 1. Pool size 5, max overflow 0 is a design starting limit for one worker; record actual settings.
4. Run M001 with Alembic and confirm account uniqueness/profile/ownership invariants. Document exact `alembic upgrade head` command and migration revision. Create a safe authored demo seed routine when implementing T07; seed must be repeatable and test/demo only.
5. Start backend with `python -m uvicorn app.main:app --host 127.0.0.1 --port 8000` from api. Start web with the locked package manager’s dev command on localhost:5173. Vite proxies `/api` to 8000; use one browser host consistently (`localhost`, not a mix with 127.0.0.1 cookies). For loopback development Secure=false only; production/non-loopback requires HTTPS.
6. Verify browser→API→PostgreSQL before optional geometry. Build web with TypeScript check; run backend unit/integration and browser flows. Export generated OpenAPI and compare with contract before integrating new tickets. Add a feature module only after its fixtures and tests are ready.

Configuration contract: APP_ENV=development/test, DATABASE_URL, TEST_DATABASE_URL, DATA_DIR, ALLOWED_ORIGIN=http://localhost:5173, SESSION_TTL_SECONDS=28800, CSRF_SECRET and REQUEST_HASH_SECRET (independent random values per environment, stable across restarts), COOKIE_SECURE=false for loopback only, LOG_LEVEL=INFO. Never provide a real secret in the example file. MODEL_ENABLED=false, REPAIR_ENABLED=false and IFC_ENABLED=false until compatible feature dependencies exist; UI displays honest availability. DB readiness failures must be visible. There is no requirement to install PostgreSQL/Docker/ML or modify the local application while producing this planning package.

## 4. Canonical geometry schema

Use C2 and `geometry.schema.json` verbatim. Integer millimetres on a 10 mm grid; one plot polygon, clear room polygons, wall axes/thickness, openings and constraints; source/provenance and immutable requirements/revision IDs. Dimensions/areas/adjacency are derived or checked, not independently editable competing truth. The representative fixture has a 10 m × 8 m plot and 71.44 m2 clear room finish area. Geometry JSON and DB envelope columns must agree.

An editor save creates a new snapshot. Every downstream request names a revision. Full DB keys, payload IDs and artifact metadata bind to that revision. Cache matching and late-response rejection prevent stale panels. Hashes support content consistency and experiment provenance; hashes do not replace authorization. Export/report preconditions reject unreliable geometry. Invalid drafts remain visible and cannot masquerade as a validated house.

## 5. Database hierarchy and ERD

```mermaid
erDiagram
 ACCOUNTS ||--|| PROFILES : has
 ACCOUNTS ||--o{ SESSIONS : authenticates
 ACCOUNTS ||--o{ PROJECTS : owns
 PROJECTS ||--o{ REQUIREMENTS_VERSIONS : confirms
 PROJECTS ||--o{ FLOOR_PLANS : contains
 PROJECTS ||--o{ TRACE_ASSETS : calibrates
 FLOOR_PLANS ||--o{ PLAN_REVISIONS : saves
 REQUIREMENTS_VERSIONS ||--o{ PLAN_REVISIONS : binds
 PLAN_REVISIONS o|--o{ PLAN_REVISIONS : parent
 FLOOR_PLANS o|--o| PLAN_REVISIONS : current_head
 FLOOR_PLANS ||--o{ CANDIDATES : proposes
 PLAN_REVISIONS ||--o{ VALIDATION_REPORTS : checked
 PLAN_REVISIONS ||--o{ REPAIR_RUNS : repaired
 CANDIDATES o|--o{ REPAIR_RUNS : proposed_result
 PLAN_REVISIONS ||--o{ ARTIFACTS : exports
 PLAN_REVISIONS ||--o{ QUANTITY_REPORTS : measures
 RATE_SETS o|--o{ QUANTITY_REPORTS : prices
 PLAN_REVISIONS ||--o{ COMPLIANCE_REPORTS : checks
 RULE_PACKS ||--o{ COMPLIANCE_REPORTS : applies
 FLOOR_PLANS ||--o{ ALTERNATIVE_SETS : compares
 ALTERNATIVE_SETS ||--o{ ALTERNATIVE_MEMBERS : groups
 CANDIDATES ||--o{ ALTERNATIVE_MEMBERS : includes
 ACCOUNTS ||--o{ REQUEST_RECEIPTS : deduplicates
```

The complete final schema is C3 and `database.schema.sql`; migrate it incrementally rather than provisioning unused future tables in W7. Required fields, types, checks, PK/FK/unique/index behavior are literal in the SQL specification. accounts→profiles/sessions/projects; projects→requirements_versions/floor_plans/trace_assets; plans→revisions/candidates/alternatives; revisions→validation/repair/artifacts/quantity/compliance. System-curated rule/rate versions are immutable and reports retain their references/snapshots. No separate table of mutable room coordinates is introduced alongside revision JSON.

Composite keys enforce plan/project membership, including current head, parent revision and candidate/report references. App authorization additionally checks authenticated owner and refuses foreign nested IDs. Ordinary users cannot edit source rate/rule packs. Project deletion removes its metadata aggregate; private file orphan sweeps handle bytes. Backup/restore includes database and matching artifact manifest. Migration and runtime privilege decisions are explicit in C3.

## 6. API contracts and frontend consumption

Document C contains each operation’s method/path, DTO, request/response example, statuses, auth, DB effects, consumer, dependencies and implementation week. `openapi.planned.json` is a machine-readable planned contract, not evidence of running endpoints. DTO schemas reject additional fields; revision/head checks are mandatory. Standard errors, limits, retries and idempotency follow C1.

| User action → React consumer | API → module → database → response → UI update |
| --- | --- |
| Register/login → RegisterForm/LoginForm | E01/E02→identity→accounts/profiles/sessions→User/Session→authenticated navigation after login. |
| Edit profile → ProfileForm | E06→identity→profiles→User→replace saved profile only on success. |
| Create/rename/delete → Dashboard/ProjectSettings | E07/E10/E11→projects→owned projects→Project/204→invalidate owned project list. |
| Confirm brief → RequirementsForm | E43 proposal then E12→requirements→requirements_versions→RequirementsVersion→display confirmed version. |
| Request candidate → GeneratePanel | E21→generation provider+validator→candidates→Candidate→preview method/source/checks. |
| Adopt → CandidatePreview | E24→revisions→revision insert/head CAS→Revision→editor selects new head. |
| Save edit → SaveButton | E18→revisions+schema→plan_revisions/floor_plans→Revision→clear draft, invalidate revision-dependent panels. |
| Validate/repair → ValidationPanel/RepairPanel | E25/E27→validation/repair→reports/candidate→checks/diff→highlight; repair adoption still E24. |
| Inspect → MeasurementPanel/ThreeDViewport | E29/E30→pure revision-derived data→read snapshot→Measurement/Scene→only matching revision updates panel. |
| Export/report → ExportMenu/QuantityPanel | E31/E32→IFC/quantities→artifact/report→metadata/report→authorized download or partial estimate. |
| Rules/alternatives → future panels | E36/E37→compliance/alternatives→versioned reports/candidates→evidence/metrics→explicit user review. |

## 7. Feature implementation specifications

Each feature inherits C1 security/error/revision conventions and the common ticket DoD. AT details are in `Acceptance_Test_Catalogue.md`. A frontend fixture or backend unit test alone does not constitute a connected feature.

### BASE Accounts profiles and projects

| Specification | Required design |
| --- | --- |
| User-visible functionality / class | Accounts profiles and projects; Connected |
| Input and output | Credentials, profile fields, project CRUD DTOs → User/Session/Project |
| Required UI components | Register/Login/Profile/Dashboard/ProjectSettings |
| Backend modules | identity, projects, core |
| Database interaction | accounts, profiles, sessions, projects, request_receipts |
| API contracts | E01–E11/E40; full cards and JSON in C4 |
| Data transformations | Normalize email; password→hash; session token→hash; owner added server-side |
| Libraries and roles | React/TypeScript, FastAPI/Pydantic, PostgreSQL, SQLAlchemy/Alembic, pwdlib |
| Prerequisites | None |
| Incremental steps | T01 environment → T02 migrations → T03 auth → T04 forms/profile; T05 CRUD → T06 dashboard → T07 real integration → T08 demo |
| Failure handling | 401/403/409/503 preserve forms; no fake persistence |
| Acceptance criteria | AT-BASE-01, AT-BASE-02, AT-BASE-03, AT-BASE-04, AT-BASE-05, AT-BASE-06; exact assertions in Acceptance_Test_Catalogue.md |
| University week / status | W7–9; Planned |

### F1 Natural Language Floor Plan Generation

| Specification | Required design |
| --- | --- |
| User-visible functionality / class | Natural Language Floor Plan Generation; Connected with offline research |
| Input and output | Brief + confirmed RequirementsVersion + mode/seed → proposed requirements and Candidate |
| Required UI components | BriefPanel, GeneratePanel, CandidatePreview |
| Backend modules | generation adapters, requirements, validation, revisions |
| Database interaction | requirements_versions, candidates, plan_revisions |
| API contracts | E43/E12/E21–E24; full cards and JSON in C4 |
| Data transformations | Brief→editable proposed fields→confirmed DTO→provider JSON→schema+geometry checks→candidate→approved revision |
| Libraries and roles | PyTorch/Transformers/Qwen2.5 for real prompted inference; PEFT later; retrieval over canonical records |
| Prerequisites | F2, REV, F3; F5 for preview/adoption workflow |
| Incremental steps | T18 authored retrieval/form-assist → T19 adoption → T26 prompted pilot → T38/39 adaptation → T40/41 evaluation |
| Failure handling | Unavailable provider/timeout/invalid JSON never advances head; explicit retrieval fallback |
| Acceptance criteria | AT-F1-01, AT-F1-02, AT-F1-03, AT-F1-04, AT-F1-05; exact assertions in Acceptance_Test_Catalogue.md |
| University week / status | retrieval W12; model W13 gate / FYP-II; Planned |

### F2 Custom Design Requirements

| Specification | Required design |
| --- | --- |
| User-visible functionality / class | Custom Design Requirements; Connected; structured canvas plus later traced input |
| Input and output | Plot/rooms/bounds/adjacency/brief or calibrated trace → immutable requirements and geometry |
| Required UI components | RequirementsForm, RoomRequirementRows, AdjacencyEditor; TraceImportDialog later |
| Backend modules | requirements, geometry, artifacts, revisions |
| Database interaction | requirements_versions; trace_assets only for image reference |
| API contracts | E12–E14/E43/E41/E42/E18; full cards and JSON in C4 |
| Data transformations | Width/depth form→plot ring; requested count→room instances; confirmed trace scale→mm grid with preview |
| Libraries and roles | Pydantic for DTOs, SVG for structured canvas; image decode only for safe background |
| Prerequisites | BASE; REV/F5 needed for visual geometry |
| Incremental steps | T10 form/versioning → T14 explicit geometry input → T44 calibrated manual trace |
| Failure handling | Reject inconsistent bounds/references; never infer scale or promise automatic image recognition |
| Acceptance criteria | AT-F2-01, AT-F2-02, AT-F2-03, AT-F2-04; exact assertions in Acceptance_Test_Catalogue.md |
| University week / status | W10 structured; W12 canvas; FYP-II trace; Planned |

### F3 Automatic Floor Plan Validation

| Specification | Required design |
| --- | --- |
| User-visible functionality / class | Automatic Floor Plan Validation; Backend checks plus connected feedback |
| Input and output | Geometry + referenced requirements → typed per-check report |
| Required UI components | ValidationPanel, element highlight overlay |
| Backend modules | geometry, validation |
| Database interaction | read revisions/requirements; insert validation_reports |
| API contracts | E25/E26; full cards and JSON in C4 |
| Data transformations | Ring topology→containment/intersection; openings→door graph; requirements→count/bounds/adjacency checks |
| Libraries and roles | Shapely on same mm coordinates; Pydantic schema; pure graph traversal |
| Prerequisites | F2, REV; F5 improves usability but validator fixture work independent |
| Incremental steps | T15 schema/topology → spatial checks → connectivity → persisted report/highlights |
| Failure handling | Unknown evidence stays unknown; geometric fails are reports; unprocessable DTO rejected |
| Acceptance criteria | AT-F3-01, AT-F3-02, AT-F3-03, AT-F3-04; exact assertions in Acceptance_Test_Catalogue.md |
| University week / status | W11; Planned |

### F4 Automatic Floor Plan Repair

| Specification | Required design |
| --- | --- |
| User-visible functionality / class | Automatic Floor Plan Repair; Backend solver plus connected proposal/approval |
| Input and output | Supported revision + locks/displacement/deadline → Repair + optional candidate |
| Required UI components | RepairPanel, diff overlay, Adopt control |
| Backend modules | repair, geometry/validation, revisions |
| Database interaction | repair_runs and candidates; new revision only after E24 |
| API contracts | E27/E28/E24; full cards and JSON in C4 |
| Data transformations | Room coordinates/10→integer variables; fixed sizes; plot bounds/nonoverlap/locks; minimize total Manhattan displacement; solution×10→candidate |
| Libraries and roles | OR-Tools CP-SAT, Shapely revalidation |
| Prerequisites | REV, F3, E24; full fabric repair needs explicit wall/opening remapping design in FYP-II |
| Incremental steps | T24 translation-only rectangular wall-free pilot → T47 exact two-room wall/door-aware partition solver → T48 approval/downstream integration; C7 defines every transformation |
| Failure handling | INFEASIBLE applies to bounded encoded model only; UNKNOWN timeout; nonrectangular/wall network/door hard requirements unsupported in pilot; no silent relaxation |
| Acceptance criteria | AT-F4-01, AT-F4-02, AT-F4-03, AT-F4-04; exact assertions in Acceptance_Test_Catalogue.md |
| University week / status | bounded pilot W13; remainder FYP-II; Planned |

### F5 Interactive 2D Floor Plan Editor

| Specification | Required design |
| --- | --- |
| User-visible functionality / class | Interactive 2D Floor Plan Editor; Frontend interactions plus connected persistence |
| Input and output | Saved Geometry / GeometryInput draft → new revision |
| Required UI components | EditorShell, CanvasRenderer, Inspector, SaveButton, RevisionHistory |
| Backend modules | revisions, geometry |
| Database interaction | floor_plans/plan_revisions; referenced requirements immutable |
| API contracts | E15–E20; full cards and JSON in C4 |
| Data transformations | SVG y inversion/view zoom→world mm; snap preview; local edits→validated payload; Save→new server envelope |
| Libraries and roles | React/TypeScript/SVG; no competing geometry library authority |
| Prerequisites | BASE, F2, REV |
| Incremental steps | T12 viewer → T13 room edit/history/undo → T14 walls/openings → T20 integrated stale-response guard |
| Failure handling | Invalid fabric remains marked; rooms do not magically regenerate walls; stale save keeps draft |
| Acceptance criteria | AT-F5-01, AT-F5-02, AT-F5-03, AT-F5-04, AT-F5-05; exact assertions in Acceptance_Test_Catalogue.md |
| University week / status | W10–12; Planned |

### F6 Real Time 3D Visualization

| Specification | Required design |
| --- | --- |
| User-visible functionality / class | Real Time 3D Visualization; Frontend rendering with backend scene contract |
| Input and output | Revision-bound Scene/Geometry → basic Three.js mesh |
| Required UI components | ThreeDViewport, camera toolbar, revision/draft label |
| Backend modules | visualization adapter |
| Database interaction | read plan_revisions only; no second 3D model table |
| API contracts | E30; full cards and JSON in C4 |
| Data transformations | mm→m once; wall footprint union extrusion minus opening voids; slab footprint from outer building wall envelope; clear-room labels/floors |
| Libraries and roles | Three.js; deterministic scene adapter; WebGL |
| Prerequisites | F5 walls/openings, F3 renderability, REV |
| Incremental steps | T23 simple walls/slab/space surfaces → opening cuts → camera → saved revision sync; T45 enhancements |
| Failure handling | Missing WebGL/unsupported geometry shows error; previous view must retain old revision label |
| Acceptance criteria | AT-F6-01, AT-F6-02, AT-F6-03; exact assertions in Acceptance_Test_Catalogue.md |
| University week / status | basic W13; enhancements FYP-II; Planned |

### F7 Architectural Measurements and Information

| Specification | Required design |
| --- | --- |
| User-visible functionality / class | Architectural Measurements and Information; Shared backend calculation plus provisional frontend display |
| Input and output | Geometry → Measurement |
| Required UI components | MeasurementPanel, dimension overlays, RoomInspector |
| Backend modules | geometry/measurements |
| Database interaction | read revision; calculate no persistence needed |
| API contracts | E29; full cards and JSON in C4 |
| Data transformations | Shoelace area/perimeter on clear rings; rectangle widths; mm2→m2; no rounding before checks |
| Libraries and roles | Pure integer arithmetic/Shapely; TypeScript preview verified with same fixtures |
| Prerequisites | REV; editor integration F5 |
| Incremental steps | T16 authoritative functions → panel → provisional helper → T20 sync |
| Failure handling | Invalid rings block values; L-shaped dimensions null; old response discarded |
| Acceptance criteria | AT-F7-01, AT-F7-02, AT-F7-03; exact assertions in Acceptance_Test_Catalogue.md |
| University week / status | W11–12; Planned |

### F8 Building Rule Compliance Checking

| Specification | Required design |
| --- | --- |
| User-visible functionality / class | Building Rule Compliance Checking; Planned connected FYP-II |
| Input and output | Geometry + Requirements + verified applicable RulePack → Compliance |
| Required UI components | CompliancePanel, source/evidence viewer |
| Backend modules | compliance, geometry |
| Database interaction | rule_packs/compliance_reports |
| API contracts | E35/E36; full cards and JSON in C4 |
| Data transformations | Applicability filter→supported predicates→pass/fail/unknown/not-applicable; preserve source clause |
| Libraries and roles | Pydantic/rule DTOs; deterministic Shapely predicates where applicable |
| Prerequisites | F3, REV; real jurisdiction/category/reviewer evidence |
| Incremental steps | T33 pack/tests → T34 engine/report → T35 UI; no hardcoded invented Karachi rules |
| Failure handling | Draft/missing evidence produces unknown; mismatch rejected; concept-only result |
| Acceptance criteria | AT-F8-01, AT-F8-02, AT-F8-03; exact assertions in Acceptance_Test_Catalogue.md |
| University week / status | FYP-II; Planned |

### F9 IFC BIM Export

| Specification | Required design |
| --- | --- |
| User-visible functionality / class | IFC BIM Export; Backend artifact plus connected download |
| Input and output | Supported Geometry + IFC4 request → verified IFC artifact |
| Required UI components | ExportMenu, export limitations/download state |
| Backend modules | ifc, geometry, artifacts |
| Database interaction | read revision; insert artifacts, private file |
| API contracts | E31/E34; full cards and JSON in C4 |
| Data transformations | mm→m; project/site/building/storey; clear polygons→IfcSpace; wall union/pieces→IfcWall; slab→IfcSlab; cuts→IfcOpeningElement/IfcRelVoidsElement; revision properties |
| Libraries and roles | IfcOpenShell creation/re-import; no geometry via screenshots |
| Prerequisites | F5 walls/openings, F3, REV |
| Incremental steps | T25 minimal mapping → units/placements → holes/relations → re-import assertions → authorized file; T42 enhancements |
| Failure handling | No orphan success artifacts; unsupported geometry blocked; missing bytes 503 |
| Acceptance criteria | AT-F9-01, AT-F9-02, AT-F9-03, AT-F9-04; exact assertions in Acceptance_Test_Catalogue.md |
| University week / status | basic gated W13; enhancements FYP-II; Planned |

### F10 AI Assisted Design Alternatives

| Specification | Required design |
| --- | --- |
| User-visible functionality / class | AI Assisted Design Alternatives; Planned connected FYP-II |
| Input and output | Requirements/base + count/modes/seed → AlternativeSet/Candidates/metrics |
| Required UI components | AlternativesPanel, compare view, Adopt |
| Backend modules | alternatives, generation, validation, revisions |
| Database interaction | alternative_sets/alternative_members/candidates |
| API contracts | E37/E38/E24; full cards and JSON in C4 |
| Data transformations | Reuse providers; canonical shape hash ignoring provenance/IDs detects identical layouts; common validator computes comparable metrics; disclosed rank |
| Libraries and roles | Existing Qwen/retrieval adapters; no extra AI framework |
| Prerequisites | F1 provider seam, F3, REV/adoption |
| Incremental steps | T36 bounded distinct candidates → T37 metrics/UI/adoption |
| Failure handling | Partial failures visible; unknown area targets stay null; no fabricated diversity/rank benefit |
| Acceptance criteria | AT-F10-01, AT-F10-02, AT-F10-03; exact assertions in Acceptance_Test_Catalogue.md |
| University week / status | FYP-II; Planned |

### QTY Preliminary Quantity and Cost Reporting

| Specification | Required design |
| --- | --- |
| User-visible functionality / class | Preliminary Quantity and Cost Reporting; Backend calculations plus connected partial report |
| Input and output | Geometry + optional reviewed RateSet → immutable QuantityReport |
| Required UI components | QuantityPanel, rate selector, assumption/unpriced rows |
| Backend modules | quantities, geometry |
| Database interaction | quantity_reports/rate_sets; geometry read only |
| API contracts | E32/E33/E39; full cards and JSON in C4 |
| Data transformations | Floor finish=sum clear room areas; wall material=union wall prisms minus union opening voids; opening count/size; exact Decimal pricing→partial total |
| Libraries and roles | Shapely for footprint union, decimal arithmetic; no LLM quantity math |
| Prerequisites | F7, F3 material consistency, REV; rates/reviewer for priced scope |
| Incremental steps | T21 hand-checked unpriced quantities/history → T43 verified specification/rates and partial pricing |
| Failure handling | Unpriced stays null; mismatched units blocked; quantities do not imply construction-ready BOQ |
| Acceptance criteria | AT-QTY-01, AT-QTY-02, AT-QTY-03, AT-QTY-04; exact assertions in Acceptance_Test_Catalogue.md |
| University week / status | quantities W12–13; priced coverage FYP-II; Planned |

### REV Revision Tracking and Consistency

| Specification | Required design |
| --- | --- |
| User-visible functionality / class | Revision Tracking and Consistency; Cross-cutting connected foundation |
| Input and output | Expected head + GeometryInput → immutable Revision and exact downstream references |
| Required UI components | EditorStore, SaveButton, RevisionHistory, revision badges |
| Backend modules | revisions as sole writer; shared DTO/core |
| Database interaction | plan_revisions/floor_plans/requirements_versions; report FKs |
| API contracts | E18–E20/E24; all revision-specific endpoints; full cards and JSON in C4 |
| Data transformations | Normalized deterministic serialization/hash; CAS head transaction; copied history saves with current head as parent |
| Libraries and roles | Pydantic, PostgreSQL row lock/composite FKs, SHA-256; typed client cache |
| Prerequisites | BASE, F2 for first populated revision |
| Incremental steps | T11 save/load/hash/history → T19 adoption → T20 current-panel consistency |
| Failure handling | 409 prevents stale write; user sees unsaved draft; generated/repair outputs never auto-adopt |
| Acceptance criteria | AT-REV-01, AT-REV-02, AT-REV-03, AT-REV-04; exact assertions in Acceptance_Test_Catalogue.md |
| University week / status | W10–12; Planned |

## 8. Feature dependency graph

```mermaid
flowchart LR
 BASE[Foundation auth projects DB] --> F2[F2 confirmed requirements]
 F2 --> REV[Canonical geometry revisions]
 REV --> F5[F5 editor]
 REV --> F3[F3 validator]
 REV --> F7[F7 measurements]
 F2 --> F1[F1 retrieval then real generation]
 F3 --> F1
 F1 --> ADOPT[Explicit candidate adoption]
 ADOPT --> F5
 F3 --> F4[F4 bounded repair]
 ADOPT --> F4
 F5 --> F6[F6 basic 3D]
 F3 --> F9[F9 IFC]
 F5 --> F9
 F3 --> QTY[Quantities then reviewed pricing]
 F7 --> QTY
 RULES[Verified rule applicability] --> F8[F8 local rules FYP II]
 F3 --> F8
 F1 --> F10[F10 alternatives FYP II]
 F3 --> F10
```

Parallel work is safe only across stable DTO/pure-function boundaries. Examples: T04 profile/auth UI alongside T05 project API after T03; T15 validator and T16 measurements after T11 while T13 editor proceeds; T17 SDS drafting uses frozen contracts. Frontend mock handlers may proceed before real endpoints, but each ticket's completion requires its stated real integration tests. No task ownership assignments are made.

## 9. Week by week implementation roadmap

Capacity assumption: two contributors, six calendar workdays per academic week; plan at most 8 focused development days combined after academic/documentation overhead, leaving roughly 4 for uncertainty, reviews and integration. A focused day is effort, not a deadline guarantee. W7 uses 6.5 engineering days plus 1 SRS day and 0.5 preparation day, leaving a substantial contingency within the 12-day theoretical total. Actual capacity must be checked; reduce optional gates first, never delete mandatory midterm/SRS work. Week 13 deliberately admits at most two 2-day optional slices alongside integration, not every advanced module at once.

| Week / official dates | University task and required evidence | Planned scope and tickets | Exit gate / status |
| --- | --- | --- | --- |
| W1 14–19 Sep; W2 21–26 Sep; W3 28 Sep–3 Oct | Proposal/orientation/gathering/defence and logs | Historical only; source proposal exists, submissions/defence approval unverified | No retroactive completion claim. |
| W4 literal “26–10 Oct 2026” | SRS preparation/start UI; soft copy and supervisor review | T00 catch-up audit/baseline; requirements/feature/UI flow | Date conflict SRC-01; actual submission/review pending evidence. |
| W5 12–17 Oct | Wireframes/screens/layouts/navigation and SRS corrections | T00 includes required screen/navigation specification and correction register | Submit missing evidence if required; no invented prior prototype. |
| W6 19–24 Oct | ERD/use cases/database schema; supervisor-reviewed artifacts | T00 plus A/C and diagrams | Review status pending. |
| Additional 26 Oct | SRS-ready full planned-system specification | T00; Document A, use cases, scope/TBD review | Suitable review candidate; human academic sign-off pending. |
| W7 26–31 Oct | API/backend/database/core development; schema, connection/progress screenshots | T01–T07; stable auth/profile/project CRUD/dashboard | Browser→API→PostgreSQL path passes, reload/restart persistence and foreign-account denial. Optional stored fixture only after this gate. |
| W8–9 2–14 Nov | Midterm working UI/auth/profile/CRUD/DB, SRS/ERD/use cases, presentation/evaluation | T08; baseline freeze; targeted fixes only | Demonstrate exact sequence in B10; record feedback. 40% not a midterm threshold. |
| W10 16–21 Nov | Test cases/results/validation/requirement feedback; revised SRS/diagrams | T09–T12: formal tests, requirements, revisions, read-only geometry | Saved fixture + requirements/version and measured BASE results; avoid simultaneous advanced work. |
| W11 23–28 Nov | SDS draft architecture/modules/database/specifications | T13–T17: editor, walls/openings, validator, measurements, SDS draft | Integrated save/check/measure slice; if capacity tight, T14 carries into W12 reserve before any new gate. |
| W12 30 Nov–5 Dec | Complete SDS; continue development; updated screenshots/log | T18–T22: retrieval/form assist, adoption, revision sync, quantities, SDS | Core requirements→retrieval→edit→validate→measure→quantities passes; SDS submitted/review status documented. |
| W13 7–12 Dec | Module integration and functional testing/progress updates | Required core integration/retests; T26 small prompted pilot (<=1.5 days); admit T23 3D first, then T25 IFC only if prerequisites and capacity pass. T24 repair is reserve/next priority, not assumed simultaneous. | At most two advanced 2-day slices admitted; leave unfinished contracts planned and transfer tickets intact to FYP-II. |
| W14 14–19 Dec | Detailed tests/results/bug report/updated software | T27–T29: test, defects, protocol; no new advanced modules | Stable scope; no critical/high defect in demo path; real observed results. |
| W15 21–26 Dec | Validate >=40%, final build/presentation/SRS/SDS/diagrams/tests/results/log | T30–T31: weighted audit, backup restore, freeze/rehearsal | Evidence-backed completion ratio; actual approval status stated; no mock credit. |
| W16 28 Dec–2 Jan | Final FYP-I evaluation and required submissions | T32; final demo, presentation, results, signed artifacts only when obtained | Submit actual scope/limitations/results and FYP-II continuation. |

W11 effort is 7.5 focused days; W12 is 6; W13 core/pilot plus two optional slices totals <=7.5 before contingency. If editor/validator overruns, defer prompted/3D/IFC/repair gates and retain integrated core plus quantities. Proposal commitments are not cancelled by a missed gate: disclose the shortfall and carry it explicitly. No “completed F1” claim for retrieval alone. Optional slices never consume W14 defect/testing reserve.

## 10. Midterm prototype specification

Required build: login/register/logout, basic own profile, dashboard and owned project create/read/update/delete, a real database, usable errors and initial API integration. Required documents: SRS, ERD, use-case diagram/descriptions, progress screenshots, presentation and available log/feedback evidence. Requirements/geometry are optional extensions only; no training, CP-SAT, 3D or IFC dependency exists.

Required data: two demo accounts with known demonstration-only credentials created through registration/seed; at least one existing project, one new project created live, project selected for deletion, empty-account state, latest migration ID, tested database backup. Use authored data only. Optional fixture FX-01 is labelled stored example rather than generated output. Do not use real personal/client data in presentation.

| Step | Live action | Required success evidence |
| --- | --- | --- |
| 1 | Start PostgreSQL, API, web; open readiness and login page | Readiness confirms actual DB connection. |
| 2 | Register new account; then log in | User/profile inserted; protected dashboard opens after login. |
| 3 | Edit profile and reload | New name persists from PostgreSQL. |
| 4 | Create project, open it, rename and reload | Same project ID and persisted values in API/database. |
| 5 | Create disposable project and delete after confirmation | List/direct read/database confirm removal. |
| 6 | Log out; try protected route; log in again | 401/redirect after logout; owned data restored after login. |
| 7 | Use second account and request first project ID | 404 and no data leakage. |
| 8 | Show ERD/use cases/SRS and brief API/database evidence | Artifacts and screenshots match working foundation. |
| 9 optional | Load stored authored example in a basic viewer | Only if core gate passes; display provenance and avoid AI claim. |

Demonstration is accepted only if steps 1–8 work against real PostgreSQL and observed tests are recorded. Rehearse before W8, freeze backup/build and keep offline dependencies available. If optional viewer/requirements fails, hide that feature and continue mandatory sequence. If API/database fails, show clear failure and attempt documented local restart/restore; a recording can evidence prior progress but is explicitly a recording and does not satisfy the live functional-connectivity requirement. No mocked success fallback is permitted.

## 11. Engineering ticket backlog

Every ticket is sized 0.5–2 focused days. Estimates are starting planning values; split a ticket before work if new findings exceed two days. Common Definition of Done: stated output exists in the application/doc location, exact DTO/schema compatibility preserved, relevant ownership/validation/error paths verified, migrations applied on test DB where applicable, listed acceptance tests have observed results/evidence, no placeholder shown as finished, documentation/trace links updated and integration branch remains runnable. Documentation tickets require cross-reference consistency and actual submission/review status, not application tests. This common DoD plus each ticket’s output/tests is the full ticket DoD. A failed feasibility pilot may close its investigation ticket with evidence while its product feature remains incomplete and earns no functionality credit.

### T00 Verify historical submission status

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | 26 Oct; W4–6 catch-up / BASE / 1 focused days |
| Prerequisites | None |
| Frontend/backend modules | docs/SRS, UI flows, analysis models |
| Exact objective | Verify historical submission status; baseline full-system SRS and review open assumptions; package required UI/use-case/ERD evidence without marking it previously submitted. |
| APIs / DB / contracts | A + Source_Audit; FR-* |
| Expected output | SRS-ready review candidate and unresolved academic submission register |
| Acceptance tests | Document hierarchy/FR/UC trace audit; no invented signatures |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T01 Inventory compatible runtimes, start React/FastAPI with same-origin proxy, configured PostgreSQL and private data paths

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W7 / BASE / 0.5 focused days |
| Prerequisites | None |
| Frontend/backend modules | web shell; api/core; local environment |
| Exact objective | Inventory compatible runtimes, start React/FastAPI with same-origin proxy, configured PostgreSQL and private data paths; implement readiness result. |
| APIs / DB / contracts | E40; DB SELECT 1 |
| Expected output | Locked setup record and real readiness screen/log |
| Acceptance tests | E40 200 connected; stop DB and E40 503 |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T02 Add SQLAlchemy session/transaction boundary and Alembic M001 tables/roles/indexes

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W7 / BASE / 1 focused days |
| Prerequisites | T01 |
| Frontend/backend modules | api/core/db; identity/models; projects/models |
| Exact objective | Add SQLAlchemy session/transaction boundary and Alembic M001 tables/roles/indexes; isolate migration and runtime privileges. |
| APIs / DB / contracts | accounts/profiles/sessions/projects/request_receipts |
| Expected output | Clean migration and repeatable rollback/restore instructions |
| Acceptance tests | Empty PostgreSQL migrate; uniqueness and ownership FK tests |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T03 Implement register/login/session/logout with Argon2id, opaque session hashes, expiry, CSRF/Origin and login limiter

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W7 / BASE / 1 focused days |
| Prerequisites | T02 |
| Frontend/backend modules | identity router/service/repository |
| Exact objective | Implement register/login/session/logout with Argon2id, opaque session hashes, expiry, CSRF/Origin and login limiter; standard error mapper. |
| APIs / DB / contracts | E01–E04; accounts/profiles/sessions/receipts |
| Expected output | Usable authenticated API and negative security fixtures |
| Acceptance tests | AT-BASE-01/02; NFR-SEC-02/03 |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T04 Connect auth forms and profile get/update with labelled errors, cookie session restoration and reload persistence.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W7 / BASE / 1 focused days |
| Prerequisites | T03 |
| Frontend/backend modules | AuthProvider; Register/Login/Profile; identity/profile |
| Exact objective | Connect auth forms and profile get/update with labelled errors, cookie session restoration and reload persistence. |
| APIs / DB / contracts | E01–E06; profiles |
| Expected output | Working sign-up→login→profile UI |
| Acceptance tests | AT-BASE-01/02/03; keyboard form test |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T05 Implement owner-scoped project create/list/open/patch/delete, version checking and aggregate deletion.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W7 / BASE / 1 focused days |
| Prerequisites | T03 |
| Frontend/backend modules | projects router/service/repository |
| Exact objective | Implement owner-scoped project create/list/open/patch/delete, version checking and aggregate deletion. |
| APIs / DB / contracts | E07–E11; projects |
| Expected output | Real CRUD API with no foreign-account access |
| Acceptance tests | AT-BASE-04/05; stale project version |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T06 Connect dashboard CRUD forms, empty/busy/error states and delete confirmation

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W7 / BASE / 1 focused days |
| Prerequisites | T05 |
| Frontend/backend modules | Dashboard; ProjectPage; ProjectSettings |
| Exact objective | Connect dashboard CRUD forms, empty/busy/error states and delete confirmation; reload from API. |
| APIs / DB / contracts | E07–E11; Project DTO |
| Expected output | Usable persisted dashboard |
| Acceptance tests | AT-BASE-04/06; cancel delete; DB-down UI |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T07 Run real browser→API→PostgreSQL auth/profile/CRUD flow, second-account denial and restart persistence

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W7 / BASE / 1 focused days |
| Prerequisites | T04, T06 |
| Frontend/backend modules | tests/e2e; api integration; demo guide |
| Exact objective | Run real browser→API→PostgreSQL auth/profile/CRUD flow, second-account denial and restart persistence; fix critical integration defects within scope. |
| APIs / DB / contracts | E01–E11/E40; M001 |
| Expected output | Tagged stable baseline and observed evidence |
| Acceptance tests | AT-BASE-01–06; CSRF and logout tests |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T08 Rehearse exact midterm sequence

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W8–9 / BASE / 0.5 focused days |
| Prerequisites | T00, T07 |
| Frontend/backend modules | docs/midterm; demo fixtures |
| Exact objective | Rehearse exact midterm sequence; prepare presentation, SRS/ERD/use cases/screenshots and request supervisor feedback. |
| APIs / DB / contracts | Baseline APIs/DB; A/B/C |
| Expected output | Midterm evidence package; no fabricated approvals |
| Acceptance tests | Run demo checklist twice from documented clean state |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T09 Create university test-case/results register

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W10 / BASE / 0.5 focused days |
| Prerequisites | T08 |
| Frontend/backend modules | docs/tests; requirement feedback |
| Exact objective | Create university test-case/results register; triage feedback and revise requirements/diagrams using explicit change IDs. |
| APIs / DB / contracts | AT catalogue; A revision history |
| Expected output | Actual result rows with defects and decisions |
| Acceptance tests | Every implemented BASE FR has observed pass/fail evidence |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T10 Add immutable confirmed requirements versions, plot rectangle-to-ring conversion, room instances/bounds and adjacency validation.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W10 / F2 / 1.5 focused days |
| Prerequisites | T07 |
| Frontend/backend modules | RequirementsForm; requirements service; M002 |
| Exact objective | Add immutable confirmed requirements versions, plot rectangle-to-ring conversion, room instances/bounds and adjacency validation. |
| APIs / DB / contracts | E12–E14; requirements_versions; RequirementsPayload |
| Expected output | Saved requirements form/history with exact version |
| Acceptance tests | AT-F2-01/02/03; stale expected_previous_id |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T11 Implement plans/revision save/load/history with server metadata, canonical serialization/hash and transactional head CAS

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W10 / REV / 2 focused days |
| Prerequisites | T10 |
| Frontend/backend modules | revisions service; EditorStore; M002 |
| Exact objective | Implement plans/revision save/load/history with server metadata, canonical serialization/hash and transactional head CAS; no geometry UI required yet. |
| APIs / DB / contracts | E15–E20; floor_plans/plan_revisions |
| Expected output | Stored canonical fixture and immutable history |
| Acceptance tests | AT-REV-01/03; FX-04; cross-plan composite FK rejection |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T12 Render canonical plot/rooms/walls/openings/labels with selection/pan/zoom and unit transform, using real saved fixture.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W10 / F5 / 1 focused days |
| Prerequisites | T11 |
| Frontend/backend modules | CanvasRenderer; EditorShell |
| Exact objective | Render canonical plot/rooms/walls/openings/labels with selection/pan/zoom and unit transform, using real saved fixture. |
| APIs / DB / contracts | E17/E20; Geometry/GeometryInput |
| Expected output | Scaled SVG read-only viewer |
| Acceptance tests | AT-F5-01; coordinate round-trip and no geometry mutation |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T13 Implement rectangle move/resize, labels, local undo/redo and save/reload with draft status/conflict recovery.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W11 / F5 / 2 focused days |
| Prerequisites | T12 |
| Frontend/backend modules | EditorStore; RoomInspector; SaveButton |
| Exact objective | Implement rectangle move/resize, labels, local undo/redo and save/reload with draft status/conflict recovery. |
| APIs / DB / contracts | E18/E20; GeometryInput |
| Expected output | Connected rectangle editor |
| Acceptance tests | AT-F5-02/03/04/05; FX-04 |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T14 Add explicit wall/opening edits and validators

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W11 / F5 / 1.5 focused days |
| Prerequisites | T13 |
| Frontend/backend modules | WallInspector; OpeningInspector; geometry |
| Exact objective | Add explicit wall/opening edits and validators; preserve source/IDs; reject silent regeneration of building fabric on room edits. |
| APIs / DB / contracts | E18; walls/openings/source fields |
| Expected output | Wall/opening editing slice; inconsistent room-wall edits visibly flagged |
| Acceptance tests | AT-F5-02; opening offset/height/connects negative cases |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T15 Implement topology/count/bounds/overlap/containment and door-connectivity checks

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W11 / F3 / 2 focused days |
| Prerequisites | T11 |
| Frontend/backend modules | geometry/validation; ValidationPanel; M003 |
| Exact objective | Implement topology/count/bounds/overlap/containment and door-connectivity checks; store revision-bound reports with statuses/evidence. |
| APIs / DB / contracts | E25/E26; validation_reports; Check DTO |
| Expected output | Deterministic validator with highlighted failed IDs |
| Acceptance tests | AT-F3-01–04; FX-01/02/03/05 |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T16 Implement clear-area/perimeter/rectangle measurements and provisional UI helper with shared fixtures

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W11 / F7 / 1 focused days |
| Prerequisites | T11 |
| Frontend/backend modules | geometry/measurements; MeasurementPanel |
| Exact objective | Implement clear-area/perimeter/rectangle measurements and provisional UI helper with shared fixtures; saved results authoritative. |
| APIs / DB / contracts | E29; Measurement DTO |
| Expected output | Correct measurement panel and hand-calculation evidence |
| Acceptance tests | AT-F7-01/02/03 |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T17 Draft SDS architecture/module/DB/interface sections from C

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W11 / REV / 1 focused days |
| Prerequisites | T09, T10, T11 |
| Frontend/backend modules | docs/SDS |
| Exact objective | Draft SDS architecture/module/DB/interface sections from C; record decisions, diagrams, unresolved risks and required supervisor review. |
| APIs / DB / contracts | SDS outline B15; source contracts |
| Expected output | SDS draft review artifact; review request status only |
| Acceptance tests | All current module/table/API names agree with A/C |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T18 Implement compatible-plan retrieval over authored/permissioned canonical fixtures and deterministic form assist

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W12 / F1 / 1.5 focused days |
| Prerequisites | T10, T15 |
| Frontend/backend modules | generation/provider; BriefPanel; M003 |
| Exact objective | Implement compatible-plan retrieval over authored/permissioned canonical fixtures and deterministic form assist; define provider seam; label all fixture sources. |
| APIs / DB / contracts | E21–E23/E43; candidates |
| Expected output | Real retrieval baseline API and preview; no AI claim |
| Acceptance tests | AT-F1-01/02/03/05 for retrieval; FX-08 |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T19 Implement explicit candidate adoption with failed-check acknowledgement, schema gate and head CAS.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W12 / F1 / 1 focused days |
| Prerequisites | T18, T11 |
| Frontend/backend modules | CandidatePreview; revisions adoption |
| Exact objective | Implement explicit candidate adoption with failed-check acknowledgement, schema gate and head CAS. |
| APIs / DB / contracts | E24; candidates/plan_revisions |
| Expected output | Candidate→saved editor workflow |
| Acceptance tests | AT-F1-04; AT-REV-04; repeated key creates one revision |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T20 Bind every panel response to selected revision/hash

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W12 / REV / 1 focused days |
| Prerequisites | T13, T15, T16, T19 |
| Frontend/backend modules | RevisionService; cache; panels |
| Exact objective | Bind every panel response to selected revision/hash; integrate draft→save→measure→validate and historical view behavior. |
| APIs / DB / contracts | E18/E20/E25/E29; revision convention |
| Expected output | Connected requirements/retrieval/editor/check workflow |
| Acceptance tests | AT-REV-02/03; delayed stale response; AT-F7-02 |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T21 Implement selected deterministic quantity formulas and unpriced report, rate-set DTO/read-only import contract and immutable report history.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W12 / QTY / 1.5 focused days |
| Prerequisites | T15, T16 |
| Frontend/backend modules | quantities; QuantityPanel; M004 |
| Exact objective | Implement selected deterministic quantity formulas and unpriced report, rate-set DTO/read-only import contract and immutable report history. |
| APIs / DB / contracts | E32/E33/E39; rate_sets/quantity_reports |
| Expected output | Hand-checked wall/floor/opening quantities; null prices by default |
| Acceptance tests | AT-QTY-01/03/04; isolated wall joint/void union test |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T22 Complete SDS draft for submission, sequence/component diagrams and interface snapshots

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W12 / REV / 1 focused days |
| Prerequisites | T17, T20, T21 |
| Frontend/backend modules | docs/SDS; contract tests |
| Exact objective | Complete SDS draft for submission, sequence/component diagrams and interface snapshots; incorporate available review feedback, collect signed log only if actually supplied. |
| APIs / DB / contracts | SDS B15; A/C; M001–M004 |
| Expected output | Completed SDS review/submission package |
| Acceptance tests | Schema/API/FR consistency audit; record submission/review evidence |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T23 Implement basic extrusion/floor/opening cuts and revision selection synchronization

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W13 gate / F6 / 2 focused days |
| Prerequisites | T20, T14 |
| Frontend/backend modules | visualization; ThreeDViewport |
| Exact objective | Implement basic extrusion/floor/opening cuts and revision selection synchronization; camera-only controls. |
| APIs / DB / contracts | E30; Scene/Geometry |
| Expected output | Integrated saved-revision 3D slice |
| Acceptance tests | AT-F6-01/02/03; GPU/WebGL fallback |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T24 Implement bounded translation-only rectangular wall-free draft solver, fixed dimensions/locks, no hard-requirement relaxation, explicit outcomes/diff and E24 adoption.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W13 gate / F4 / 2 focused days |
| Prerequisites | T15, T19 |
| Frontend/backend modules | repair CP-SAT adapter; RepairPanel; M004 |
| Exact objective | Implement bounded translation-only rectangular wall-free draft solver, fixed dimensions/locks, no hard-requirement relaxation, explicit outcomes/diff and E24 adoption. |
| APIs / DB / contracts | E27/E28/E24; repair_runs/candidates |
| Expected output | Honest geometry-only repair slice; complete house/fabric repair remains planned |
| Acceptance tests | AT-F4-01–04 on FX-09; FX-07 unsupported |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T25 Map supported rectilinear geometry to IFC4 spaces/walls/slab/openings/void relations, store artifact and re-import dimensional tests.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W13 gate / F9 / 2 focused days |
| Prerequisites | T14, T15, T20 |
| Frontend/backend modules | ifc adapter; ExportMenu; artifacts M004 |
| Exact objective | Map supported rectilinear geometry to IFC4 spaces/walls/slab/openings/void relations, store artifact and re-import dimensional tests. |
| APIs / DB / contracts | E31/E34; artifacts |
| Expected output | Verified limited IFC exporter; unsupported cases blocked |
| Acceptance tests | AT-F9-01–04; second-account artifact access |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T26 Run Qwen 1.5B prompted-only compatibility/resource pilot within fixed budget

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W13 / F1 / 1.5 focused days |
| Prerequisites | T20, T21 |
| Frontend/backend modules | generation/model adapter; integration tests |
| Exact objective | Run Qwen 1.5B prompted-only compatibility/resource pilot within fixed budget; integrate only if valid DTO generation/timeout isolation works. Otherwise close with failed pilot evidence and leave prompted feature incomplete. |
| APIs / DB / contracts | E21/E43 provider seam; candidates; experiment manifest |
| Expected output | Measured prompted pilot or explicit unavailable result; integrated core regression |
| Acceptance tests | AT-F1-02/03/05 for real prompted outputs only; retrieval regression |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T27 Run complete implemented flow with real PostgreSQL, cross-account checks, conflict/timeout and export/report consistency for any admitted gates.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W14 / REV / 2 focused days |
| Prerequisites | T22, T20, T21 |
| Frontend/backend modules | tests/e2e/integration; test results |
| Exact objective | Run complete implemented flow with real PostgreSQL, cross-account checks, conflict/timeout and export/report consistency for any admitted gates. |
| APIs / DB / contracts | All implemented APIs; AT catalogue |
| Expected output | Observed test report, defects by severity, stable demo scope |
| Acceptance tests | No required core AT omitted; gated tests only pass with real execution |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T28 Fix top blocking defects from T27 without adding features

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W14 / REV / 2 focused days |
| Prerequisites | T27 |
| Frontend/backend modules | affected modules only |
| Exact objective | Fix top blocking defects from T27 without adding features; rerun only affected tests plus core regression. |
| APIs / DB / contracts | Defect-specific contracts |
| Expected output | No unresolved critical/high defects in demonstrated scope |
| Acceptance tests | Reproduce defect before fix; prove corrected result after |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T29 Freeze held-out evaluation protocol, permitted data/source-family splits and metrics

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W14 / F1 / 1 focused days |
| Prerequisites | T26 |
| Frontend/backend modules | research/evaluation manifests; docs |
| Exact objective | Freeze held-out evaluation protocol, permitted data/source-family splits and metrics; execute small labelled smoke sample only where rights/compute exist. |
| APIs / DB / contracts | Provider contract; NFR-OTH-01–03 |
| Expected output | Protocol and actual counts/failure/resource logs |
| Acceptance tests | No training/test leakage; no fixture-as-research-result claim |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T30 Audit approved scope against weighted demonstrable acceptance bundles, reconcile incomplete work and prepare 40% evidence summary for review.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W15 / REV / 1 focused days |
| Prerequisites | T28, T29 |
| Frontend/backend modules | completion ledger; docs |
| Exact objective | Audit approved scope against weighted demonstrable acceptance bundles, reconcile incomplete work and prepare 40% evidence summary for review. |
| APIs / DB / contracts | Completion rubric B12; traceability |
| Expected output | Signed-off status if obtained, otherwise explicit pending approval |
| Acceptance tests | All credited points link to observed tests and build evidence |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T31 Freeze final FYP-I build, restore backup, rehearse presentation and generate final SRS/SDS/diagram/test/result package.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W15 / BASE / 1.5 focused days |
| Prerequisites | T30 |
| Frontend/backend modules | release/demo/backup; documentation |
| Exact objective | Freeze final FYP-I build, restore backup, rehearse presentation and generate final SRS/SDS/diagram/test/result package. |
| APIs / DB / contracts | Implemented API snapshot and migration version |
| Expected output | Reproducible final demonstration build and evidence archive |
| Acceptance tests | Restore test; exact demo run; no unlabelled mocks |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T32 Present actual completed scope/results/limits, submit required artifacts and obtain evaluation/log signatures through human process.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | W16 / BASE / 1 focused days |
| Prerequisites | T31 |
| Frontend/backend modules | presentation; academic submissions |
| Exact objective | Present actual completed scope/results/limits, submit required artifacts and obtain evaluation/log signatures through human process. |
| APIs / DB / contracts | Academic W16 checklist |
| Expected output | Final evaluation submission evidence and FYP-II handoff |
| Acceptance tests | Check submission receipts/signatures only if present; archive demonstrated commit |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T33 Select one jurisdiction/category with qualified applicability review

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F8 / 2 focused days |
| Prerequisites | T29 |
| Frontend/backend modules | compliance/rule packs; M005 |
| Exact objective | Select one jurisdiction/category with qualified applicability review; encode a small versioned pack with source clauses, exceptions and test fixtures. |
| APIs / DB / contracts | E35; rule_packs |
| Expected output | Verified pack only when actual review evidence exists |
| Acceptance tests | AT-F8-01; draft pack remains inactive |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T34 Implement explicit applicability and per-rule evaluation with unknown/not-applicable semantics and report persistence.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F8 / 2 focused days |
| Prerequisites | T33, T15 |
| Frontend/backend modules | compliance engine; report service |
| Exact objective | Implement explicit applicability and per-rule evaluation with unknown/not-applicable semantics and report persistence. |
| APIs / DB / contracts | E36; compliance_reports |
| Expected output | Revision-bound rule report API |
| Acceptance tests | AT-F8-02/03; mismatch and missing-evidence tests |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T35 Connect pack selection and per-rule highlights/evidence

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F8 / 1 focused days |
| Prerequisites | T34 |
| Frontend/backend modules | CompliancePanel |
| Exact objective | Connect pack selection and per-rule highlights/evidence; show concept-only disclaimer. |
| APIs / DB / contracts | E35/E36 |
| Expected output | Usable local-rule workflow |
| Acceptance tests | AT-F8-01–03 browser→API→database |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T36 Create bounded alternative sets using available providers and distinct-layout hashes

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F10 / 2 focused days |
| Prerequisites | T19, T26 |
| Frontend/backend modules | alternatives orchestration; M005 |
| Exact objective | Create bounded alternative sets using available providers and distinct-layout hashes; enforce shared requirements and total deadline. |
| APIs / DB / contracts | E37/E38; alternative_sets/members/candidates |
| Expected output | 2–3-layout orchestration with partial failures |
| Acceptance tests | AT-F10-01; duplicates cannot count as distinct alternatives |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T37 Implement disclosed same-validator comparison/ranking and existing E24 adoption without parallel geometry format.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F10 / 1.5 focused days |
| Prerequisites | T36, T15 |
| Frontend/backend modules | AlternativesPanel; metric functions |
| Exact objective | Implement disclosed same-validator comparison/ranking and existing E24 adoption without parallel geometry format. |
| APIs / DB / contracts | E37/E38/E24 |
| Expected output | Reviewable alternative comparison UI |
| Acceptance tests | AT-F10-02/03 |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T38 Run one permissioned QLoRA pilot on Qwen2.5 1.5B with rank 8 or 16, batch 1/short sequence

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F1 / 2 focused days |
| Prerequisites | T29 |
| Frontend/backend modules | research/model training environment |
| Exact objective | Run one permissioned QLoRA pilot on Qwen2.5 1.5B with rank 8 or 16, batch 1/short sequence; record memory/config/seed and stop if resource gate fails. |
| APIs / DB / contracts | Offline manifests; PEFT provider artifact metadata |
| Expected output | One reproducible pilot result or recorded blocked feasibility |
| Acceptance tests | Peak VRAM/resource log; split audit; adapter/base revision IDs |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T39 Load one accepted adapter into existing provider seam with bounded inference and provenance

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F1 / 2 focused days |
| Prerequisites | T38 |
| Frontend/backend modules | generation/adapted provider |
| Exact objective | Load one accepted adapter into existing provider seam with bounded inference and provenance; no retraining inside API. |
| APIs / DB / contracts | E21 mode=adapted; candidates |
| Expected output | Adapted route only if pilot/artifact valid |
| Acceptance tests | AT-F1-02/03/05 with actual adapter; disabled state otherwise |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T40 Evaluate one fixed paired batch across retrieval/prompted/adapted and raw/repaired outputs

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F1 / 2 focused days |
| Prerequisites | T39, T29 |
| Frontend/backend modules | research/evaluation runner and records |
| Exact objective | Evaluate one fixed paired batch across retrieval/prompted/adapted and raw/repaired outputs; report failures/time/VRAM and actual sample count. Repeat as separately estimated tickets for larger batches. |
| APIs / DB / contracts | Held-out manifest; NFR-OTH-02/03 |
| Expected output | Auditable comparative batch results |
| Acceptance tests | Same briefs/splits/protocol across methods; no assumed 100-case completion |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T41 Conduct one scheduled reviewer batch with fixed correction-time protocol and consent/access evidence

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F1 / 2 focused days |
| Prerequisites | T40 |
| Frontend/backend modules | review protocol; documentation |
| Exact objective | Conduct one scheduled reviewer batch with fixed correction-time protocol and consent/access evidence; report uncertainty and actual count. |
| APIs / DB / contracts | Reviewer forms; evaluation manifest |
| Expected output | Reviewer evidence if access exists; pending dependency otherwise |
| Acceptance tests | No invented assessments or time-saving result |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T42 Add one prioritized missing semantic/property relationship or supported geometry case, preserving IFC4/revision contracts.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F9 / 2 focused days |
| Prerequisites | T25 |
| Frontend/backend modules | ifc adapter/verification |
| Exact objective | Add one prioritized missing semantic/property relationship or supported geometry case, preserving IFC4/revision contracts. |
| APIs / DB / contracts | E31/E34; artifacts |
| Expected output | One verified IFC enhancement |
| Acceptance tests | AT-F9-01–04 plus new targeted re-import fixture |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T43 Verify one small local rate set, encode exact specification/units/date/source, apply decimal pricing and expose unpriced exclusions.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / QTY / 2 focused days |
| Prerequisites | T21 |
| Frontend/backend modules | rate curation; quantity pricing; UI |
| Exact objective | Verify one small local rate set, encode exact specification/units/date/source, apply decimal pricing and expose unpriced exclusions. |
| APIs / DB / contracts | E39/E32/E33; rate_sets/quantity_reports |
| Expected output | Traceable limited real pricing |
| Acceptance tests | AT-QTY-02/03/04; incompatible units rejected |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T44 Implement private PNG/JPEG reference upload, calibration preview and manual trace-to-grid

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F2 / 2 focused days |
| Prerequisites | T14, T11 |
| Frontend/backend modules | TraceImportDialog/TraceCanvas; artifacts M005 |
| Exact objective | Implement private PNG/JPEG reference upload, calibration preview and manual trace-to-grid; no automatic image interpretation. |
| APIs / DB / contracts | E41/E42/E18; trace_assets |
| Expected output | Calibrated structured visual-input workflow |
| Acceptance tests | AT-F2-04; file/scale/path/ownership negative tests |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T45 Add one measured visualization usability improvement after correctness gate

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F6 / 2 focused days |
| Prerequisites | T23 |
| Frontend/backend modules | ThreeDViewport |
| Exact objective | Add one measured visualization usability improvement after correctness gate; preserve shared geometry and camera separation. |
| APIs / DB / contracts | E30; Scene |
| Expected output | Verified incremental 3D enhancement |
| Acceptance tests | AT-F6-01–03; record update latency on tested hardware |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T46 Integrate admitted advanced slices and rerun complete revision→outputs consistency

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / REV / 2 focused days |
| Prerequisites | T35, T37, T40, T42, T43, T44, T48 |
| Frontend/backend modules | integration; final thesis evidence |
| Exact objective | Integrate admitted advanced slices and rerun complete revision→outputs consistency; document remaining committed gaps and optional extensions. |
| APIs / DB / contracts | All implemented contracts; final migration set |
| Expected output | FYP-II integration/research handoff and evidence |
| Acceptance tests | Full end-to-end, restore, provenance and scope audit |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T47 Implement exactly the C7 two-room single-partition repair model: exterior fixed, movable full-span partition with its openings, adjacent clear room faces recomputed, all original hard constraints revalidated.

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F4 / 2 focused days |
| Prerequisites | T24, T14, T15, T19 |
| Frontend/backend modules | repair/partition adapter; geometry fixtures |
| Exact objective | Implement exactly the C7 two-room single-partition repair model: exterior fixed, movable full-span partition with its openings, adjacent clear room faces recomputed, all original hard constraints revalidated. |
| APIs / DB / contracts | E27/E28/E24; Repair.changes before/after snapshots; repair_runs/candidates |
| Expected output | Bounded house-fabric repair candidate retaining valid wall/door relationships |
| Acceptance tests | Valid vertical/horizontal split fixtures; locks/max displacement/door crossing/infeasible cases; AT-F4-01–04 |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

### T48 Display before/after room resizing and wall/opening updates

| Field | Ticket contract |
| --- | --- |
| Target / feature / effort | FYP-II / F4 / 1 focused days |
| Prerequisites | T47, T16, T21, T25 |
| Frontend/backend modules | RepairPanel; regression/IFC/quantity fixtures |
| Exact objective | Display before/after room resizing and wall/opening updates; integrate partition repair adoption and verify revision measurements/IFC/quantities follow changed geometry. |
| APIs / DB / contracts | E27/E24/E29/E31/E32; canonical revision |
| Expected output | Real house repair integrated with downstream views/reports |
| Acceptance tests | No head change before approval; stale repair cannot adopt; room areas/wall voids/IFC match accepted repaired revision |
| Definition of Done | Common DoD above + expected output + observed listed acceptance assertions; status Planned. |

The full ticket dependency graph is supplied as `ticket-dependencies.mmd`. Main development chain:

```mermaid
flowchart LR
 T01 --> T02 --> T03
 T03 --> T04
 T03 --> T05 --> T06
 T04 --> T07
 T06 --> T07 --> T08 --> T09
 T07 --> T10 --> T11 --> T12 --> T13 --> T14
 T11 --> T15
 T11 --> T16
 T15 --> T18 --> T19 --> T20
 T13 --> T20
 T16 --> T20
 T15 --> T21
 T16 --> T21
 T20 --> T22
 T21 --> T22
 T20 --> T23
 T19 --> T24
 T14 --> T25
 T20 --> T26
 T22 --> T27 --> T28 --> T30 --> T31 --> T32
```

Safe parallel sets: {T04,T05}; {T13,T15,T16}; {T17,nonblocking editor work}; {T18,T21} after their individual prerequisites. At W13, select admitted gates from {T23,T24,T25}; do not treat graph independence as extra capacity. Use fixtures/interfaces in C6 and avoid changing shared geometry/DTO fields without a contract version review. T00 is an academic baseline prerequisite for T08, not a reason to delay independent T01 setup.

## 12. FYP I completion strategy

Proposed evidence-weighted rubric below covers the whole committed application plus research/evaluation and supporting foundation, not ten equal feature checkboxes. Present it to the supervisor at midterm and freeze an approved denominator before W10; approval is **pending**. Until accepted, percentages are internal planning estimates only. Keep changed scope/weights as versioned decisions; never adjust the denominator merely to cross 40%.

Each bundle earns points only for its listed tested acceptance slice. Fractional points must correspond to explicit independent subcriteria approved in the rubric, not subjective “80% coded”. Requirements/design documents alone earn no functional points. Docs/tests/diagrams are also mandatory final deliverables irrespective of points. A screenshot, UI-only mock, unavailable provider or investigation ticket earns zero corresponding functionality points. The ledger must link accepted criteria→test result→build→demo evidence.

| Bundle across approved project scope | Weight / 100 | Proposed auditable subcriteria | Conservative FYP-I target |
| --- | --- | --- | --- |
| Foundation access and projects | 8 | auth/session/security 4; profile+persistent project CRUD 4 | 8 |
| F2 requirements | 8 | structured validated versions 5; calibrated structured visual-input integration 3 | 5 |
| REV shared geometry/history | 10 | canonical save/load/history/CAS 7; all admitted outputs revision-bound 3 | 10 |
| F5 editor | 12 | viewer/selection/pan/zoom 3; rooms/undo/save 5; explicit walls/openings/history 4 | 12 |
| F3 validation | 10 | topology/overlap/containment 4; counts/bounds 3; door adjacency/connectivity/report evidence 3 | 10 |
| F7 measurements | 6 | area/perimeter/dimensions 4; edited/saved update correctness 2 | 6 |
| F1 generation and retrieval | 14 | truthful compatible retrieval/adoption 4; real prompted generation 4; adapted provider 3; comparative evaluation 3 | 4; prompted gated +4 |
| F4 repair | 7 | bounded geometry-only solver/diff/approval 2; coherent fabric/connectivity repair 3; evaluated robust scope 2 | 0; gated +2 |
| F6 visualization | 5 | revision-synced basic walls/slab/openings 3; advanced usability/robustness 2 | 0; gated +3 |
| F9 IFC | 7 | verified basic entities/units/openings/revision 4; enhanced semantics/robustness 3 | 0; gated +4 |
| QTY preliminary quantities/costs | 7 | deterministic hand-verified quantities/history/unpriced scope 3; reviewed rates/partial prices/provenance 4 | 3 |
| F8 verified rule checks | 3 | applicable reviewed pack 1; tested engine/report/UI 2 | 0 |
| F10 alternatives | 3 | distinct bounded alternatives 1; comparable metrics/adoption 2 | 0 |
| Total | 100 | All weights proposed; no earned points at planning baseline | Core target 58; gated work can add only actual accepted evidence |

This is a margin above the university’s 40% minimum, not an achieved score or guarantee. Stress case: if foundation points are ruled non-creditable, denominator becomes 92 and conservative functional target becomes 50/92=54.35% under a revised approved rubric. If the rubric changes more broadly, recompute and secure review early. The core target still depends on real editor/wall/check integration; do not count 58 automatically because tickets exist. At W12, audit actual accepted points. If evidence is below the approved 40% trajectory, prioritize missing core tests/functionality; ask the supervisor to resolve scope interpretation rather than reweighting opportunistically. Proposal FYP-I chart includes broad F1–F7/F9 work: deferred slices must be disclosed even if the aggregate threshold is met.

## 13. FYP II continuation strategy

Keep the same schema/API/module boundaries. First complete any missed committed FYP-I slices with their existing tickets. Then T33–T35 verified local rules; T36–T37 alternatives; T38–T41 one measured learning route/comparative evaluation/reviewer batches; T42 IFC semantics; T43 reviewed preliminary prices; T44 calibrated tracing; T45 visualization; T47–T48 coherent bounded house repair, then T46 integration. No FYP-II dates are invented. Larger Qwen2.5 7B requires confirmed university resources; QLoRA ranks/batches are pilot settings only. HouseDiffusion is conditional on reproduction/data feasibility and never a mandatory parallel model programme.

Research records: exact source release/license decision and anonymization; source-family grouped split and duplicate scan before augmentation; synthetic pair origin; base model/revision/adapter/tokenizer/config/seed; raw JSON/schema outcome; geometric checks and repaired output separately; correction effort under fixed protocol; latency and peak GPU memory. Proposal targets of 100 held-out briefs and 10–20 reviewed cases remain provisional. Disclose actual count, failed cases, paired comparisons and uncertainty. No accuracy, useful-layout or time-saving result is presumed.

Remaining full-feature work includes robust nonrectangular editor operations where supported, coherent wall/opening-aware repair, real model adaptation where feasible, rule exceptions/applicability, broader IFC robustness and remaining quantity/rate specification coverage. Optional photorealistic rendering/furniture/automatic sketch understanding remain outside the committed core until evaluation capacity exists.

## 14. Integration and testing plan

Test layers: pure unit fixtures for geometry/serialization/measurements/solver outcomes; DTO/OpenAPI contract tests for every implemented request/response/error; real PostgreSQL integration for FKs/transactions/ownership/head conflicts/idempotency; filesystem artifact staging/missing/corruption/GC tests; browser end-to-end for actual connected workflows; IFC re-import and hand-calculated quantity checks. Do not use SQLite as PostgreSQL integrity evidence. FastAPI test dependency overrides may use an isolated PostgreSQL transaction or dedicated test DB, never production/demo data.

Integration gates: G0 clean core setup/readiness; G1 T07 mandatory midterm path; G2 T20 saved revision→checks/measurements; G3 T21 quantities and T22 SDS; G4 W13 admitted features all pass their own end-to-end tests; G5 W14 regression/defect closure; G6 W15 restore and accepted completion evidence. Run relevant tests per ticket; broaden to whole core at integration gates and after material shared-contract changes. No test result in this package is labelled passed.

Defect record fields: defect ID, linked FR/AT, build/migration/fixture, reproduction, expected/observed, severity, status, fix commit, retest result and evidence. Critical = data loss/auth breach/unstartable baseline; High = mandatory flow or revision/export correctness blocked; Medium = limited feature defect with documented safe unavailable state; Low = cosmetic/documentation issue. Final demonstration scope has zero unresolved critical/high defects. Deferred optional feature defects disable that slice explicitly and earn no credit.

Backup/restore, session/CSRF/foreign-ID, stale-write and stale-response cases are release gates. Logging/error behavior follows C1; no secrets/prompt content in logs. W10 and W14 university test documents include actual results, not the planned AT catalogue. SDS/API snapshot/test evidence reference one Git commit and migration revision so reviewers can reproduce the claim.

## 15. SRS SDS traceability

SRS states behavior and priorities. SDS explains how the accepted contracts implement it. SDS draft is due W11 and completed for W12, with later controlled revisions when integrated code diverges. Required SDS sections and prerequisites:

| SDS section | Content | Prerequisite |
| --- | --- | --- |
| 1 Design overview and constraints | Scope, assumptions, approved decisions, supported geometry | A1–3, source audit, T00 |
| 2 Architecture | Context/container/module diagrams, runtime/deployment boundaries | B2–3, T01–T07 evidence |
| 3 Module specifications | Responsibilities, DTOs, allowed dependencies, algorithms | C5, T10–T16 |
| 4 Database design | ERD, full columns/keys/indexes, immutability/deletion/migrations | C3 and migration evidence |
| 5 Interfaces | OpenAPI, errors/auth/limits/revision and artifact contracts | C1/C4 and actual API diff |
| 6 Data flow and detailed design | Canonical transformations, class/components, sequences | B diagrams, C2, T20 |
| 7 Technical decisions | Session choice, shared geometry, monolith, provider isolation, deferrals | Decision log with rationale/impacts |
| 8 Integration and failure handling | Transactions/CAS/timeouts/retries/rollback/filesystem lifecycle | C1/C3, integration tests |
| 9 Testing and reproducibility | Unit/contract/DB/browser/IFC/quantity strategy, fixtures, versions | AT catalogue and T09/T27 results |
| 10 Limitations and continuation | Actual supported slices, unresolved permissions/compute/rules/rates | Completion ledger and FYP-II tickets |

Component diagram:

```mermaid
classDiagram
 class EditorStore {
   selected_revision_id
   saved_geometry
   draft_geometry
   undo_stack
 }
 class ApiClient {
   request()
 }
 class RevisionService {
   save(expected_head, geometry)
   adopt(candidate, expected_head)
 }
 class GeometryValidator {
   check(geometry, requirements)
 }
 class LayoutProvider {
   produce(requirements, base, seed, deadline)
 }
 class RevisionRepository {
   lock_plan()
   insert_snapshot()
   move_head()
 }
 EditorStore --> ApiClient
 ApiClient --> RevisionService
 RevisionService --> GeometryValidator
 RevisionService --> RevisionRepository
 LayoutProvider --> GeometryValidator
```

Sequence for saved editing and downstream results:

```mermaid
sequenceDiagram
 actor Designer
 participant UI as EditorStore
 participant API as Revision router
 participant S as Revision service
 participant DB as PostgreSQL
 Designer->>UI: edit local draft and Save
 UI->>API: E18 expected head + GeometryInput
 API->>S: authenticated owner + validated DTO
 S->>DB: BEGIN lock plan and compare head
 alt head mismatch
 DB-->>S: current head differs
 S-->>UI: 409 current_revision_id
 UI-->>Designer: retain draft and offer reload
 else head matches
 S->>DB: insert immutable revision and update head + receipt
 DB-->>S: COMMIT
 S-->>UI: new Revision and hash
 UI->>API: E25/E29/E30 for new revision
 API-->>UI: revision-bound checks measurements scene
 UI-->>Designer: update matching panels only
 end
```

Sequence for candidate/repair approval:

```mermaid
sequenceDiagram
 actor Designer
 participant UI as Candidate or Repair panel
 participant P as Provider/solver
 participant V as Shared validator
 participant DB as PostgreSQL
 Designer->>UI: request candidate or repair
 UI->>P: requirements/base/seed or bounds/deadline
 P->>V: proposed canonical geometry
 V-->>P: schema and geometric check results
 P->>DB: store candidate and optional repair report
 P-->>UI: proposal checks and diff, head unchanged
 Designer->>UI: explicit Adopt
 UI->>DB: E24 via revisions service, CAS and new snapshot
 DB-->>UI: new revision or 409, old revision retained
```

Authentication/project sequence: browser E02→identity hash check→sessions insert→protected cookie; E07→owner dependency→projects insert→Project; E10 compares version then returns updated Project; E04 deletes session. Export/report sequence: select revision→authorize→load exact snapshot→check module preconditions→derive artifact/report→persist immutable metadata→return revision-bound result→owner-only download. These flows use the same service boundary and error contract in C.

Detailed per-requirement traceability is supplied in `Traceability_Matrix.md` and CSV. Each row identifies university week/deliverable, requirement/feature, ticket, API/table and acceptance test. Nonfunctional rows additionally bind security/reproducibility/research requirements to their gate. Trace rows describe planned relationships, not completed evidence.

## 16. Architecture review results

See `Validation_Log.md` for the Codex review, independent Backend Architect execution status, actionable issues and resolutions. “Final” is used only after those review passes have actually executed or an unavailable review is explicitly recorded with a handoff. Neither review substitutes for supervisor approval, runtime tests, source permissions or professional architectural review.

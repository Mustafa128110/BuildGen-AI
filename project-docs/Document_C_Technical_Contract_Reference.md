# Document C Technical Contract Reference

Version 1.0 review candidate, 25 October 2026. All API operations, migrations and modules below are **planned**. JSON examples are authored contract fixtures, not observed server responses. The machine-readable companions are `openapi.planned.json`, `contract-dtos.json`, `geometry.schema.json`, `geometry.example.json`, `requirements.example.json`, `api.examples.json` and `database.schema.sql`. SQL is a design artifact; it has not been applied.

## C1 Shared transport and revision conventions

Base path `/api/v1`. JSON uses UTF-8, snake_case and explicit null where a required nullable field is unknown. Identifiers are UUIDv4 strings. Times are UTC RFC3339; display dates use Asia/Karachi. Dates without a time are ISO dates. No client-provided owner, creator or timestamp is trusted. Extra request fields are rejected. Strings are trimmed except passwords and original briefs. Email is trimmed/lowercased; password whitespace is preserved. IDs in examples are placeholders with valid UUID syntax; geometry hashes and artifact sizes/checksums in API examples are illustrative. Actual servers compute hashes.

All paths with a project require owner resolution first, then a single query/service assertion that each nested plan, revision, candidate/report or asset belongs to that project. Return 404 for missing or foreign records. Public operations are E01, E02 and E40; every other endpoint requires a valid session. All authenticated POST/PATCH/DELETE operations also require `X-CSRF-Token` and exact allowed Origin. Requests with a Cookie from another origin are rejected. Registration/login enforce allowed Origin and JSON content type; they do not require a pre-login CSRF token. Login rotates sessions. The cookie is `buildgen_session`, HttpOnly, SameSite=Lax, Path=/api; Secure outside loopback development. No token is stored in browser localStorage.

Session token: 32 random bytes, base64url encoded; store SHA-256 only. Session lifetime: 8 hours, absolute, no automatic extension. CSRF token is derived as HMAC(server CSRF secret, raw session token) and verified against the stored hash; E03 can therefore reproduce it after reload without storing plaintext. On logout delete the session and clear the cookie with matching attributes. Passwords use Argon2id via pwdlib; never reversible encryption. Password policy is 12–128 characters; no forced symbol recipe or confirmation email workflow is introduced. Login returns the same 401 for nonexistent email and wrong password; registration may return EMAIL_EXISTS. A single-process limiter permits 5 failed logins per email/IP in 5 minutes and 20 registrations/IP/hour; these are design abuse limits, not measured throughput. Expired limiter entries are purged. No public hosting is part of the midterm requirement.

All POST resource-creation operations except login/logout require an `Idempotency-Key: <UUID>`; registration scopes deduplication by normalized email plus key until account creation, then writes its receipt under the new account. Reusing a key for a different canonical request body returns 409 IDEMPOTENCY_CONFLICT. Compute request_hash with keyed HMAC-SHA256 using a dedicated REQUEST_HASH_SECRET, including method, normalized resource path and canonical body; never store an unkeyed fast password/body digest. This protects registration bodies containing passwords from offline guessing via receipts. Successful receipts are retained for 24 hours. Under a transaction advisory lock keyed by operation/resource/user/key, re-check ownership, replay an existing matching receipt before any head/version comparison, otherwise create records and receipt atomically, then commit. Expensive pure computation happens outside the transaction, followed by a fresh ownership/head check; a duplicate calculation may be discarded, but cannot create a second record. GET is safe to retry once; POST/PATCH/DELETE never auto-retry. If a response is lost, retry the same POST with the same key. PATCH uses the same value until success and reloads on conflict; DELETE after confirmed success can return 404. Clients must never automatically switch to a new idempotency key to escape an uncertain result. Receipts are internal and never provide access after project deletion; authorization runs before receipt replay. Registration replay must verify the supplied password against the created account before returning its public user record.

Pagination on all list DTOs: `limit=20` default, 1–50; `cursor` is opaque base64url of the last `(created_at,id)` pair, validated and owner-scoped. Stable order descending timestamp then UUID; revisions use descending `(sequence,id)` with cursor encoding that pair. Requirements use descending `(version,id)`. These two specialized lists override the generic timestamp ordering. Rule/rate lists use `(created_at,id)` internally. Bad cursor returns 400 INVALID_CURSOR. Lists return `{items:[],next_cursor:null}`; no totals scan.

Revision save is a transaction: authorize → lock/check successful idempotency receipt and replay if matching → lock floor_plans row → compare `expected_current_revision_id` (null only for an empty plan) → verify referenced immutable requirements → validate DTO/reference integrity → assign server IDs/time/parent/next sequence → hash → insert revision → move plan head → write receipt → commit. A comparison mismatch is 409 REVISION_CONFLICT with current_revision_id. Never merge edits automatically. A client may reload current geometry and reapply its draft, or save an explicit reviewed copy using the new head as parent. Requirements changes similarly lock the project and compare `expected_previous_id` against its latest version. Old revisions retain old requirements. A new geometry revision can reference newer requirements only after explicit confirmation. Geometry.plot must equal the referenced RequirementsPayload.plot exactly after canonical ring normalization; constraints.required_adjacencies must equal its adjacencies. Candidate geometry.requirements_version_id must equal its relational requirements_version_id. Before E24 repair adoption, candidate.base_revision_id must equal the locked current head independently of the client expected head; a client cannot bypass stale-repair protection by submitting a newer expected ID. Non-repair candidate adoption may occur against a newer head only through an explicit reviewed copy with current expected head, using its original confirmed requirements version; source/base provenance remains intact. Undo/redo is local until Save.

Canonical hash: SHA-256 of UTF-8 JSON with sorted object keys, no insignificant whitespace, integers unchanged; omit revision_id, parent_revision_id, created_at, created_by and plan_id, but include requirements_version_id, source and schema_version. Arrays keep their documented order. Normalize ring winding/start and sort element arrays by ID before hashing. Python and TypeScript must agree on the same fixture hashes. No NaN, Infinity or floating-point coordinates. Head-dependent UI caches use `(project_id,plan_id,revision_id,geometry_hash,producer_version,rate_set_id/rule_pack_id)`; a response may populate history but may replace the current panel only if its revision matches the selected saved revision. Abort obsolete requests on navigation. Unsaved edits use a separate local draft key and an “unsaved” banner.

Resource limits chosen for prototype feasibility: 1 MiB JSON body; 30 rooms, 120 walls/openings each; 64 distinct vertices per ring; 100 m coordinate bound; one storey. These are engineering design limits, not an approved Karachi plot category. FastAPI runs one worker for the demo. CRUD DB statement timeout 3 seconds, connection timeout 3 seconds, request budget 10 seconds; validation/measurement 5 seconds; repair solver maximum 5 seconds plus 2 seconds overhead; generation maximum 60 seconds; IFC/quantity maximum 15 seconds; alternatives maximum 60 seconds total. Browser timeout is server budget plus 5 seconds. CPU/GPU long operations run in a bounded child process, terminated at deadline; cancellation must not leave a writer running. One heavy operation at a time per process; busy returns 409 PROVIDER_BUSY. This is local concurrency isolation, not a queue. No task is acknowledged as background-completed. No external model service call is required. Optional remote compute is an offline experiment with separate recorded consent/configuration, not an implicit public API dependency.

Error response example:

```json
{"error":{"code":"REVISION_CONFLICT","message":"The saved plan changed. Reload before saving.","details":[],"request_id":"00000000-0000-4000-8000-000000000099","retryable":false,"current_revision_id":"00000000-0000-4000-8000-000000000002"}}
```

| HTTP | Stable meaning | Client behavior |
| --- | --- | --- |
| 400 | Malformed JSON/cursor or missing required conditional header | Correct request. |
| 401 | Missing/expired session or invalid credentials | Clear auth state; show login; preserve unsaved local draft with warning. |
| 403 | CSRF/Origin failure | Stop mutation; restore session once; no repeated retry. |
| 404 | Missing or foreign resource | Leave current route; do not expose another owner’s data. |
| 409 | Head/version/idempotency conflict or heavy provider busy | Show conflict; reload or explicitly retry later. |
| 413 / 415 | Body/file too large or unsupported media | Show allowed size/type. |
| 422 | DTO/reference/domain invalid or unsupported requested conversion | Highlight field/element; retain draft. Geometric validation failures are check results, not 422, when structurally processable. |
| 429 | Rate limit | Respect Retry-After seconds. |
| 500 | Unexpected internal error | Show request ID; no stack trace or SQL in response. |
| 503 | Database/model/exporter/file dependency unavailable | Show unavailable state; preserve data. |
| 504 | Enforced compute deadline exceeded | Show timeout as unknown, not infeasible; no head mutation. |

Pydantic validation errors are mapped to the same error envelope with JSON-pointer `details.path`, e.g. `/geometry/rooms/0/ring`. Every response includes `X-Request-ID`; use a server-generated UUID and never log unvalidated inbound headers. Structured logs include operation_id, status, duration_ms, user ID where authenticated and revision ID. Exclude passwords, cookies, CSRF tokens, briefs, uploaded content, full geometry and database URLs. Log controlled error codes and exception type server-side. No distributed tracing or monitoring service is required.

## C2 Canonical geometry and requirements

The authoritative record is `plan_revisions.geometry`. Candidates contain the same `GeometryInput` payload, without server revision envelope fields. The JSON Schema companion defines exact property names/types/required fields/ranges; the invariants below are equally normative and require service tests because JSON Schema cannot enforce geometric or cross-record relations.

| Field group | Contract |
| --- | --- |
| Envelope | schema_version="1.0"; UUID revision_id/plan_id/requirements_version_id; nullable parent_revision_id; server creator/time. Geometry JSON and relational columns must agree. |
| Coordinates | Integer millimetres; 10 mm grid, all lengths and coordinates divisible by 10. Cartesian x east/y north; southwest plot origin. SVG alone inverts y with a view transform. No pixel coordinates become lengths. |
| Plot/room rings | Closed simple axis-aligned polygons with no holes; at least four distinct corners. Counterclockwise; lexicographically smallest point starts ring, then repeat first at end. No zero-length/diagonal edges, self-intersections or duplicate adjacent points. Collinear redundant vertices are removed only during an explicit previewed normalization, never by changing a saved revision. |
| Rooms | Stable string IDs 1–40 chars, unique within element namespace; type vocabulary in schema; label 1–80 chars; requirement_room_id references one requested room instance. Ring denotes finished clear interior, excluding walls. Missing/extra room instances are validation failures, not silently invented rooms. |
| Dimensions | Width/depth are derived from the clear rectangle and are not redundantly stored. Nonrectangular rectilinear polygons have area/perimeter but width/depth null; bounding-box dimensions may be a separate labelled UI aid. Room dimensions satisfy either orientation if the requirement does not constrain orientation. |
| Walls | Authoritative axis start/end, positive thickness, storey height inherited. Axis must be horizontal/vertical and nonzero. Footprint is square-capped buffer: extend half-thickness at both ends and each side. Individual footprints may overlap only at valid joints; union once for material volumes. All wall material must remain inside plot. Walls must bound represented room faces; gaps are failures/unknowns, not imaginary walls. |
| Openings | Stable ID; wall_id; door/window; offset measured from that wall’s start along its axis, width, sill and height. 0<=offset; offset+width<=axis length; sill+height<=storey height. Door sill=0. connects has two distinct IDs from room IDs plus exterior. Window connects a room to exterior; doors may connect two rooms or room/exterior. Cut spans full wall thickness. Overlapping openings on a wall are invalid. Shared/corner voids are unioned before subtraction. |
| Adjacency | `constraints.required_adjacencies` copies the referenced requirements adjacency array exactly. Each room_a/room_b refers to requirement room IDs. relation wall means opposite room faces share a wall segment of positive length; relation door means a valid connecting door. Room-polygon boundary contact alone is not accessibility. Derived connectivity graph comes from verified door cuts and connects metadata, which must agree geometrically. |
| Source | kind/reference always present; dataset_release/model_id/model_version/seed/calibration nullable. Trace source requires asset ID, two distinct pixel points, known distance and user confirmation. Plot scale cannot be inferred from an uncalibrated image. Generation source is server-assigned, never trusted from editor metadata. |
| Constraints | Hard/soft adjacency plus locked element IDs; dimension/area/count bounds are in immutable RequirementsPayload referenced by UUID. Saved copies cannot contradict the referenced version. Soft preferences never silently replace hard requirements. |

Structural schema validity is distinct from geometric usability. A revision can preserve an overlapping draft so that the validator/repair can diagnose it; it cannot contain unknown IDs, non-grid values, invalid type fields or spoofed envelope metadata. The save pipeline records known geometry defects and shows the revision as “needs validation/correction”. Measurements, 3D, IFC and quantity modules refuse geometry for which their own preconditions fail. Self-intersecting rings may be retained only as a structurally valid draft revision; no area or export is produced until fixed. No call to Shapely make_valid/set_precision is allowed to silently replace the user's geometry.

Deterministic geometry tests use exact integer topology where possible; Shapely uses the same millimetre coordinates. A positive intersection area is overlap; boundary touch is allowed. Because input is on a 10 mm grid, no area-based tolerance may excuse an overlap. IFC re-import comparison tolerance is <=1 mm on selected dimensions and <=0.01 m2 on selected areas; these are proposed acceptance tolerances, not observed results. Editor snap is 10 mm. Report decimal m2/m3 to six places internally; display m2 to two places without using display rounding for validation.

Representative complete revision:

```json
{
  "schema_version": "1.0",
  "revision_id": "00000000-0000-4000-8000-000000000002",
  "plan_id": "00000000-0000-4000-8000-000000000004",
  "parent_revision_id": null,
  "requirements_version_id": "00000000-0000-4000-8000-000000000003",
  "units": "mm",
  "grid_mm": 10,
  "coordinate_system": {
    "origin": "plot_south_west",
    "x": "east",
    "y": "north"
  },
  "storey": {
    "index": 0,
    "elevation_mm": 0,
    "height_mm": 3000,
    "slab_thickness_mm": 150
  },
  "plot": {
    "ring": [
      [
        0,
        0
      ],
      [
        10000,
        0
      ],
      [
        10000,
        8000
      ],
      [
        0,
        8000
      ],
      [
        0,
        0
      ]
    ]
  },
  "rooms": [
    {
      "id": "r1",
      "requirement_room_id": "need1",
      "type": "living",
      "label": "Living",
      "ring": [
        [
          200,
          200
        ],
        [
          4800,
          200
        ],
        [
          4800,
          7800
        ],
        [
          200,
          7800
        ],
        [
          200,
          200
        ]
      ]
    },
    {
      "id": "r2",
      "requirement_room_id": "need2",
      "type": "bedroom",
      "label": "Bedroom",
      "ring": [
        [
          5000,
          200
        ],
        [
          9800,
          200
        ],
        [
          9800,
          7800
        ],
        [
          5000,
          7800
        ],
        [
          5000,
          200
        ]
      ]
    }
  ],
  "walls": [
    {
      "id": "w1",
      "start": [
        100,
        100
      ],
      "end": [
        9900,
        100
      ],
      "thickness_mm": 200
    },
    {
      "id": "w2",
      "start": [
        9900,
        100
      ],
      "end": [
        9900,
        7900
      ],
      "thickness_mm": 200
    },
    {
      "id": "w3",
      "start": [
        9900,
        7900
      ],
      "end": [
        100,
        7900
      ],
      "thickness_mm": 200
    },
    {
      "id": "w4",
      "start": [
        100,
        7900
      ],
      "end": [
        100,
        100
      ],
      "thickness_mm": 200
    },
    {
      "id": "w5",
      "start": [
        4900,
        100
      ],
      "end": [
        4900,
        7900
      ],
      "thickness_mm": 200
    }
  ],
  "openings": [
    {
      "id": "o1",
      "wall_id": "w1",
      "kind": "door",
      "offset_mm": 1000,
      "width_mm": 900,
      "sill_mm": 0,
      "height_mm": 2100,
      "connects": [
        "exterior",
        "r1"
      ]
    },
    {
      "id": "o2",
      "wall_id": "w5",
      "kind": "door",
      "offset_mm": 2000,
      "width_mm": 900,
      "sill_mm": 0,
      "height_mm": 2100,
      "connects": [
        "r1",
        "r2"
      ]
    }
  ],
  "constraints": {
    "required_adjacencies": [
      {
        "room_a": "need1",
        "room_b": "need2",
        "relation": "door",
        "strength": "hard"
      }
    ],
    "locked_element_ids": []
  },
  "source": {
    "kind": "authored_fixture",
    "reference": "fixture-two-room-v1",
    "dataset_release": null,
    "model_id": null,
    "model_version": null,
    "seed": null,
    "calibration": null
  },
  "created_at": "2026-10-25T18:00:00Z",
  "created_by": "00000000-0000-4000-8000-000000000011"
}
```

Representative confirmed requirements are in `requirements.example.json`. Input form rectangle width/depth is converted once to a plot ring; the polygon is stored, not competing width/depth fields. Requirement room instances have unique IDs and nullable bounds; min_width<=max_width, min_depth<=max_depth and min_area<=max_area when both bounds are set; at least one explicit geometric bound per room is required before generation. Count is the number of room instances, not a second independent count field. Prompt extraction yields a proposed RequirementsPayload for user confirmation; it never saves requirements without review. Confirmed requirements create E12; F1 uses E21 with that exact version. Unmet hard constraints stay visible.

Pipeline: confirmed RequirementsPayload → provider GeometryInput → structural validation → geometric check results → candidate preview → user adoption → immutable Geometry revision. Repair consumes one immutable revision and returns a candidate; editor consumes/saves GeometryInput; 3D converts mm to m once at its boundary; IFC converts mm to m once and records units; quantities derive from the same wall/opening/room geometry. Every saved edit restarts this revision-specific chain. There is no second editable 3D model or editable IFC authority.

## C3 PostgreSQL table hierarchy and integrity

All column definitions, nullability, primary/foreign keys, defaults, checks, unique constraints and indexes are specified in `database.schema.sql`. A column without NOT NULL is optional; all IDs are server-assigned UUIDs. Tables are ordinary PostgreSQL tables; JSONB stores complete versioned domain documents, not uploaded files. No PostGIS, Redis or object-store dependency is needed.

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

| Parent | Children and cardinality | Ownership/deletion |
| --- | --- | --- |
| accounts | exactly one profile; zero or more sessions/projects/receipts | Profile created in registration transaction; creator references remain in owned scope. Account purge first deletes owned projects, then account. No self-service account-deletion API in baseline. |
| projects | zero or more requirements versions, plans and trace assets | Owner is the account; project DELETE removes all children after UI confirmation/version check. No cross-project sharing. |
| floor_plans | zero or more immutable revisions and candidates; zero or one current head | Composite current-head FK prevents pointing to another plan/project. Parent/requirements references retain history. |
| plan_revisions | zero or more validation/repair/export/quantity/compliance records | Composite foreign keys force exact same project and plan. Never delete individual revisions; project purge removes the aggregate. |
| repair_runs | zero or one proposed candidate | Feasible/optimal requires a candidate; unsupported/unknown/infeasible produces no candidate. Adoption uses E24. |
| alternative_sets | zero to three members, each one candidate | Unique ordinal and candidate membership; candidate must match set plan/project and, in service, requirements/base version. |
| rate_sets/rule_packs | zero or more reports referencing immutable versions | System-curated append-only records. Referenced records cannot be deleted; review evidence required for reviewed/verified status. User APIs are read-only. |

Application invariants beyond DDL: maintain exactly one profile per account; match JSON revision IDs to columns; parent must equal the locked old head and sequence=old sequence+1; creator must be owner; candidate requirements/base must match requested project/plan; candidate DTO/records must state provider_version and validator_version explicitly; `schema_valid` requires DTO-valid geometry; report revision must match URL; rule/rate item JSON must satisfy versioned DTOs and unique codes. Run these assertions inside the owning service. No database CHECK may query another table. Cross-project FKs are database-enforced even if authorization has a defect. JSON schema/ring checks remain application-enforced and covered by negative tests.

Migration sequence: M001 accounts/profiles/sessions/projects/request_receipts (W7); M002 requirements/plans/revisions and deferred head FK (W10); M003 candidates/validation (W11–12); M004 repair/artifacts/rates/quantities (W12–13); M005 rule packs/compliance/alternatives/trace (FYP-II). Create tables only when consumed; the reference schema describes the final compatible structure. Apply with Alembic from an empty database in tests; back up before each later migration. Add nullable columns first, backfill/check, then add NOT NULL. Rollback local code only when the prior schema is compatible; otherwise restore a verified database backup. Do not drop historical geometry to satisfy a new schema; implement an explicit version converter and preserve original payload/hash.

Index policy: unique/PK indexes are automatic; supplied indexes cover owner lists and report lookups. The SQL specification includes dedicated indexes for referencing lookups not already covered by leading keys: requirements creator, revision requirements/parent, candidate requirements/base, repair candidate, quantity rate, compliance pack and alternative requirements/base. W7-scale absence of unused future tables is intentional. No speculative GIN index on full geometry JSONB. Table comments/migration docs should name the domain schema version. Timestamps come from the database/server, never the browser.

File storage: private `var/artifacts/<opaque UUID>` and `var/trace/<opaque UUID>` under a configured absolute data directory outside the web root. Store storage_key, MIME, bytes, checksum and ownership references in PostgreSQL; never accept a caller path or serve a static directory. Write file to a same-filesystem temporary path → checksum/re-open and verify → atomic rename → transaction insert metadata. On DB failure, remove unreferenced staged file; on crash, maintenance sweep deletes files with no metadata after 24 hours. Project deletion cascades metadata; sweep removes orphan bytes. Missing file returns 503 ARTIFACT_MISSING and is logged. Demo backup includes pg_dump plus the matching artifact directory and manifest/checksums; restore to a separate test database and verify a known revision and artifact before acceptance. No permissioned datasets or model weights are embedded in ordinary project exports.

## C4 Endpoint register and complete operation cards

All endpoints inherit C1 input validation, ownership, transport, timeouts, error envelope and applicable common errors. POST creation returns 201 and Location; successful reads/patch/login return 200; logout/delete return 204 with no body. E40 returns 503 if the database is unavailable. E01/E02 responses set/omit cookie as specified: register does not log in; login sets cookie. E03 returns the CSRF token; E04 clears cookie. The generic OpenAPI error list is a shared envelope superset; operation-specific errors below identify domain failures.

Each operation's request/response schema is exact in the machine-readable DTO/OpenAPI files. `{project_id}`, `{plan_id}`, `{revision_id}` and all other path IDs are required UUIDs. All examples below substitute the IDs shown in C2 where applicable. No request body means no JSON object is required; 204 means no response body. Every item is PLANNED, including the Week 7 baseline.
### E01 POST /api/v1/auth/register

Create account. **Planned: W7**. Frontend: `RegisterForm`. Dependency: T03. Backend: `identity`.

Public; exact allowed Origin required for browser mutations. DB effect: insert accounts + profiles atomically. Success: 201. Specific errors: 409 EMAIL_EXISTS. Request DTO: Register. Response DTO: User.

Request example:

```json
{
  "email": "designer@example.test",
  "password": "DemonstrationOnly42",
  "display_name": "Demo Designer"
}
```

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000011",
  "email": "designer@example.test",
  "display_name": "Demo Designer",
  "professional_label": null,
  "created_at": "2026-10-25T18:00:00Z"
}
```


### E02 POST /api/v1/auth/login

Start opaque session. **Planned: W7**. Frontend: `LoginForm`. Dependency: T03. Backend: `identity`.

Public; exact allowed Origin required for browser mutations. DB effect: insert session; rotate any supplied session. Success: 200. Specific errors: 401 INVALID_CREDENTIALS; 429 RATE_LIMITED. Request DTO: Login. Response DTO: Session.

Request example:

```json
{
  "email": "designer@example.test",
  "password": "DemonstrationOnly42"
}
```

Response example:

```json
{
  "user": {
    "id": "00000000-0000-4000-8000-000000000011",
    "email": "designer@example.test",
    "display_name": "Demo Designer",
    "professional_label": null,
    "created_at": "2026-10-25T18:00:00Z"
  },
  "csrf_token": "example-token-not-a-real-secret-000000",
  "expires_at": "2026-10-26T02:00:00Z"
}
```


### E03 GET /api/v1/auth/session

Restore session and CSRF token. **Planned: W7**. Frontend: `AuthProvider`. Dependency: T03. Backend: `identity`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read valid session/profile. Success: 200. Specific errors: 401 SESSION_EXPIRED. Request DTO: none. Response DTO: Session.

Request example:

No body.

Response example:

```json
{
  "user": {
    "id": "00000000-0000-4000-8000-000000000011",
    "email": "designer@example.test",
    "display_name": "Demo Designer",
    "professional_label": null,
    "created_at": "2026-10-25T18:00:00Z"
  },
  "csrf_token": "example-token-not-a-real-secret-000000",
  "expires_at": "2026-10-26T02:00:00Z"
}
```


### E04 POST /api/v1/auth/logout

Revoke session. **Planned: W7**. Frontend: `AccountMenu`. Dependency: T03. Backend: `identity`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: delete current session; expire cookie. Success: 204. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: none.

Request example:

No body.

Response example:

No body.


### E05 GET /api/v1/users/me

Read own profile. **Planned: W7**. Frontend: `ProfilePage`. Dependency: T03. Backend: `identity`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read accounts/profiles. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: User.

Request example:

No body.

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000011",
  "email": "designer@example.test",
  "display_name": "Demo Designer",
  "professional_label": null,
  "created_at": "2026-10-25T18:00:00Z"
}
```


### E06 PATCH /api/v1/users/me

Edit profile. **Planned: W7**. Frontend: `ProfileForm`. Dependency: T04. Backend: `identity`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: update profiles. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: ProfilePatch. Response DTO: User.

Request example:

```json
{
  "display_name": "Updated Designer",
  "professional_label": "Student"
}
```

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000011",
  "email": "designer@example.test",
  "display_name": "Updated Designer",
  "professional_label": "Student",
  "created_at": "2026-10-25T18:00:00Z"
}
```


### E07 POST /api/v1/projects

Create owned project. **Planned: W7**. Frontend: `NewProjectDialog`. Dependency: T05. Backend: `projects`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: insert projects owner=session user. Success: 201. Specific errors: none beyond applicable common errors. Request DTO: ProjectCreate. Response DTO: Project.

Request example:

```json
{
  "name": "Karachi Concept",
  "description": "Academic demonstration"
}
```

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000001",
  "name": "Karachi Concept",
  "description": "Academic demonstration",
  "version": 1,
  "created_at": "2026-10-25T18:00:00Z",
  "updated_at": "2026-10-25T18:00:00Z"
}
```


### E08 GET /api/v1/projects

List own projects. **Planned: W7**. Frontend: `Dashboard`. Dependency: T05. Backend: `projects`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read projects by owner. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: ProjectPage.

Request example:

No body.

Response example:

```json
{
  "items": [
    {
      "id": "00000000-0000-4000-8000-000000000001",
      "name": "Karachi Concept",
      "description": "Academic demonstration",
      "version": 1,
      "created_at": "2026-10-25T18:00:00Z",
      "updated_at": "2026-10-25T18:00:00Z"
    }
  ],
  "next_cursor": null
}
```


### E09 GET /api/v1/projects/{project_id}

Open project. **Planned: W7**. Frontend: `ProjectPage`. Dependency: T05. Backend: `projects`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read owned project. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: Project.

Request example:

No body.

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000001",
  "name": "Karachi Concept",
  "description": "Academic demonstration",
  "version": 1,
  "created_at": "2026-10-25T18:00:00Z",
  "updated_at": "2026-10-25T18:00:00Z"
}
```


### E10 PATCH /api/v1/projects/{project_id}

Rename or edit project. **Planned: W7**. Frontend: `ProjectSettings`. Dependency: T05. Backend: `projects`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: CAS update projects.version. Success: 200. Specific errors: 409 VERSION_CONFLICT. Request DTO: ProjectPatch. Response DTO: Project.

Request example:

```json
{
  "expected_version": 1,
  "name": "Revised concept"
}
```

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000001",
  "name": "Revised concept",
  "description": "Academic demonstration",
  "version": 2,
  "created_at": "2026-10-25T18:00:00Z",
  "updated_at": "2026-10-25T18:00:00Z"
}
```


### E11 DELETE /api/v1/projects/{project_id}

Delete owned project and children. **Planned: W7**. Frontend: `ProjectSettings`. Dependency: T05. Backend: `projects`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: delete project cascade; artifacts become GC candidates. Success: 204. Specific errors: 409 VERSION_CONFLICT; requires If-Match project version. Request DTO: none. Response DTO: none.

Request example:

No body.

Response example:

No body.


### E12 POST /api/v1/projects/{project_id}/requirements

Create immutable confirmed requirements. **Planned: W10**. Frontend: `RequirementsForm`. Dependency: T10. Backend: `requirements`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: lock project; insert next requirements version. Success: 201. Specific errors: 409 REQUIREMENTS_CONFLICT. Request DTO: RequirementsCreate. Response DTO: RequirementsVersion.

Request example:

```json
{
  "expected_previous_id": null,
  "payload": {
    "schema_version": "1.0",
    "brief": "A one-bedroom concept with living room and a connecting door.",
    "plot": {
      "ring": [
        [
          0,
          0
        ],
        [
          10000,
          0
        ],
        [
          10000,
          8000
        ],
        [
          0,
          8000
        ],
        [
          0,
          0
        ]
      ]
    },
    "rooms": [
      {
        "id": "need1",
        "type": "living",
        "min_width_mm": 4000,
        "min_depth_mm": 4000,
        "max_width_mm": null,
        "max_depth_mm": null,
        "min_area_mm2": 16000000,
        "max_area_mm2": null
      },
      {
        "id": "need2",
        "type": "bedroom",
        "min_width_mm": 3000,
        "min_depth_mm": 3000,
        "max_width_mm": null,
        "max_depth_mm": null,
        "min_area_mm2": 9000000,
        "max_area_mm2": null
      }
    ],
    "adjacencies": [
      {
        "room_a": "need1",
        "room_b": "need2",
        "relation": "door",
        "strength": "hard"
      }
    ],
    "preferences": {
      "orientation_note": "No additional preference"
    },
    "storeys": 1,
    "jurisdiction": null,
    "plot_category": null
  }
}
```

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000003",
  "project_id": "00000000-0000-4000-8000-000000000001",
  "version": 1,
  "payload": {
    "schema_version": "1.0",
    "brief": "A one-bedroom concept with living room and a connecting door.",
    "plot": {
      "ring": [
        [
          0,
          0
        ],
        [
          10000,
          0
        ],
        [
          10000,
          8000
        ],
        [
          0,
          8000
        ],
        [
          0,
          0
        ]
      ]
    },
    "rooms": [
      {
        "id": "need1",
        "type": "living",
        "min_width_mm": 4000,
        "min_depth_mm": 4000,
        "max_width_mm": null,
        "max_depth_mm": null,
        "min_area_mm2": 16000000,
        "max_area_mm2": null
      },
      {
        "id": "need2",
        "type": "bedroom",
        "min_width_mm": 3000,
        "min_depth_mm": 3000,
        "max_width_mm": null,
        "max_depth_mm": null,
        "min_area_mm2": 9000000,
        "max_area_mm2": null
      }
    ],
    "adjacencies": [
      {
        "room_a": "need1",
        "room_b": "need2",
        "relation": "door",
        "strength": "hard"
      }
    ],
    "preferences": {
      "orientation_note": "No additional preference"
    },
    "storeys": 1,
    "jurisdiction": null,
    "plot_category": null
  },
  "created_at": "2026-10-25T18:00:00Z"
}
```


### E13 GET /api/v1/projects/{project_id}/requirements

List requirement versions. **Planned: W10**. Frontend: `RequirementsHistory`. Dependency: T10. Backend: `requirements`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read requirements_versions. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: RequirementsVersionPage.

Request example:

No body.

Response example:

```json
{
  "items": [
    {
      "id": "00000000-0000-4000-8000-000000000003",
      "project_id": "00000000-0000-4000-8000-000000000001",
      "version": 1,
      "payload": {
        "schema_version": "1.0",
        "brief": "A one-bedroom concept with living room and a connecting door.",
        "plot": {
          "ring": [
            [
              0,
              0
            ],
            [
              10000,
              0
            ],
            [
              10000,
              8000
            ],
            [
              0,
              8000
            ],
            [
              0,
              0
            ]
          ]
        },
        "rooms": [
          {
            "id": "need1",
            "type": "living",
            "min_width_mm": 4000,
            "min_depth_mm": 4000,
            "max_width_mm": null,
            "max_depth_mm": null,
            "min_area_mm2": 16000000,
            "max_area_mm2": null
          },
          {
            "id": "need2",
            "type": "bedroom",
            "min_width_mm": 3000,
            "min_depth_mm": 3000,
            "max_width_mm": null,
            "max_depth_mm": null,
            "min_area_mm2": 9000000,
            "max_area_mm2": null
          }
        ],
        "adjacencies": [
          {
            "room_a": "need1",
            "room_b": "need2",
            "relation": "door",
            "strength": "hard"
          }
        ],
        "preferences": {
          "orientation_note": "No additional preference"
        },
        "storeys": 1,
        "jurisdiction": null,
        "plot_category": null
      },
      "created_at": "2026-10-25T18:00:00Z"
    }
  ],
  "next_cursor": null
}
```


### E14 GET /api/v1/projects/{project_id}/requirements/{requirements_id}

Read exact requirements version. **Planned: W10**. Frontend: `RequirementsForm`. Dependency: T10. Backend: `requirements`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read requirements_versions. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: RequirementsVersion.

Request example:

No body.

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000003",
  "project_id": "00000000-0000-4000-8000-000000000001",
  "version": 1,
  "payload": {
    "schema_version": "1.0",
    "brief": "A one-bedroom concept with living room and a connecting door.",
    "plot": {
      "ring": [
        [
          0,
          0
        ],
        [
          10000,
          0
        ],
        [
          10000,
          8000
        ],
        [
          0,
          8000
        ],
        [
          0,
          0
        ]
      ]
    },
    "rooms": [
      {
        "id": "need1",
        "type": "living",
        "min_width_mm": 4000,
        "min_depth_mm": 4000,
        "max_width_mm": null,
        "max_depth_mm": null,
        "min_area_mm2": 16000000,
        "max_area_mm2": null
      },
      {
        "id": "need2",
        "type": "bedroom",
        "min_width_mm": 3000,
        "min_depth_mm": 3000,
        "max_width_mm": null,
        "max_depth_mm": null,
        "min_area_mm2": 9000000,
        "max_area_mm2": null
      }
    ],
    "adjacencies": [
      {
        "room_a": "need1",
        "room_b": "need2",
        "relation": "door",
        "strength": "hard"
      }
    ],
    "preferences": {
      "orientation_note": "No additional preference"
    },
    "storeys": 1,
    "jurisdiction": null,
    "plot_category": null
  },
  "created_at": "2026-10-25T18:00:00Z"
}
```


### E15 POST /api/v1/projects/{project_id}/plans

Create empty plan. **Planned: W10**. Frontend: `ProjectPage`. Dependency: T11. Backend: `revisions`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: insert floor_plans with null head. Success: 201. Specific errors: none beyond applicable common errors. Request DTO: PlanCreate. Response DTO: Plan.

Request example:

```json
{
  "name": "Ground floor"
}
```

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000004",
  "project_id": "00000000-0000-4000-8000-000000000001",
  "name": "Ground floor",
  "current_revision_id": null,
  "created_at": "2026-10-25T18:00:00Z"
}
```


### E16 GET /api/v1/projects/{project_id}/plans

List plans. **Planned: W10**. Frontend: `ProjectPage`. Dependency: T11. Backend: `revisions`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read floor_plans. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: PlanPage.

Request example:

No body.

Response example:

```json
{
  "items": [
    {
      "id": "00000000-0000-4000-8000-000000000004",
      "project_id": "00000000-0000-4000-8000-000000000001",
      "name": "Ground floor",
      "current_revision_id": null,
      "created_at": "2026-10-25T18:00:00Z"
    }
  ],
  "next_cursor": null
}
```


### E17 GET /api/v1/projects/{project_id}/plans/{plan_id}

Read plan head pointer. **Planned: W10**. Frontend: `EditorShell`. Dependency: T11. Backend: `revisions`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read floor_plans. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: Plan.

Request example:

No body.

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000004",
  "project_id": "00000000-0000-4000-8000-000000000001",
  "name": "Ground floor",
  "current_revision_id": "00000000-0000-4000-8000-000000000002",
  "created_at": "2026-10-25T18:00:00Z"
}
```


### E18 POST /api/v1/projects/{project_id}/plans/{plan_id}/revisions

Save authored or edited revision. **Planned: W10**. Frontend: `SaveButton`. Dependency: T11. Backend: `revisions`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: lock plan; insert plan_revisions; update head; immutable content. Success: 201. Specific errors: 409 REVISION_CONFLICT; 422 SCHEMA_INVALID. Request DTO: RevisionCreate. Response DTO: Revision.

Request example:

Complete request JSON is the E18 record in `api.examples.json`: expected_current_revision_id=null, geometry=the complete C2 payload without server envelope fields, note="Initial authored concept".

Response example:

Complete `Revision` response JSON is the E18 record in `api.examples.json`; geometry fields exactly match C2 (GeometryInput omits server envelope). This is a normative full example, not an unspecified payload.


### E19 GET /api/v1/projects/{project_id}/plans/{plan_id}/revisions

List revision summaries. **Planned: W10**. Frontend: `RevisionHistory`. Dependency: T11. Backend: `revisions`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read plan_revisions. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: RevisionSummaryPage.

Request example:

No body.

Response example:

```json
{
  "items": [
    {
      "id": "00000000-0000-4000-8000-000000000002",
      "plan_id": "00000000-0000-4000-8000-000000000004",
      "sequence": 1,
      "parent_revision_id": null,
      "requirements_version_id": "00000000-0000-4000-8000-000000000003",
      "geometry_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "created_at": "2026-10-25T18:00:00Z",
      "note": "Initial authored concept"
    }
  ],
  "next_cursor": null
}
```


### E20 GET /api/v1/projects/{project_id}/plans/{plan_id}/revisions/{revision_id}

Load exact revision. **Planned: W10**. Frontend: `EditorShell`. Dependency: T11. Backend: `revisions`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read immutable plan_revisions. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: Revision.

Request example:

No body.

Response example:

Complete `Revision` response JSON is the E20 record in `api.examples.json`; geometry fields exactly match C2 (GeometryInput omits server envelope). This is a normative full example, not an unspecified payload.


### E21 POST /api/v1/projects/{project_id}/plans/{plan_id}/candidates

Retrieve or generate one candidate. **Planned: retrieval W12; prompted W13 gate; adapted FYP-II**. Frontend: `GeneratePanel`. Dependency: T18. Backend: `generation`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: insert candidate on structurally valid output including check snapshot; 422 invalid output makes no domain write; head unchanged. Success: 201. Specific errors: 409 PROVIDER_BUSY; 422 MODEL_OUTPUT_INVALID; 503 MODEL_UNAVAILABLE; 504 GENERATION_TIMEOUT. Request DTO: CandidateCreate. Response DTO: Candidate.

Request example:

```json
{
  "requirements_version_id": "00000000-0000-4000-8000-000000000003",
  "base_revision_id": null,
  "mode": "retrieval",
  "seed": 1
}
```

Response example:

Complete `Candidate` response JSON is the E21 record in `api.examples.json`; geometry fields exactly match C2 (GeometryInput omits server envelope). This is a normative full example, not an unspecified payload.


### E22 GET /api/v1/projects/{project_id}/plans/{plan_id}/candidates

List candidates. **Planned: W12**. Frontend: `CandidatePanel`. Dependency: T18. Backend: `generation`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read candidates. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: CandidatePage.

Request example:

No body.

Response example:

Complete `CandidatePage` response JSON is the E22 record in `api.examples.json`; geometry fields exactly match C2 (GeometryInput omits server envelope). This is a normative full example, not an unspecified payload.


### E23 GET /api/v1/projects/{project_id}/plans/{plan_id}/candidates/{candidate_id}

Read one candidate. **Planned: W12**. Frontend: `CandidatePreview`. Dependency: T18. Backend: `generation`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read candidate. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: Candidate.

Request example:

No body.

Response example:

Complete `Candidate` response JSON is the E23 record in `api.examples.json`; geometry fields exactly match C2 (GeometryInput omits server envelope). This is a normative full example, not an unspecified payload.


### E24 POST /api/v1/projects/{project_id}/plans/{plan_id}/candidates/{candidate_id}/adopt

Approve candidate as new revision. **Planned: W12**. Frontend: `CandidatePreview`. Dependency: T19. Backend: `revisions`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: lock plan; insert revision; move head; retain candidate. Success: 201. Specific errors: 409 REVISION_CONFLICT; 422 CANDIDATE_UNUSABLE. Request DTO: Adopt. Response DTO: Revision.

Request example:

```json
{
  "expected_current_revision_id": null,
  "acknowledge_failed_checks": false,
  "note": "Adopt retrieved concept"
}
```

Response example:

Complete `Revision` response JSON is the E24 record in `api.examples.json`; geometry fields exactly match C2 (GeometryInput omits server envelope). This is a normative full example, not an unspecified payload.


### E25 POST /api/v1/projects/{project_id}/plans/{plan_id}/revisions/{revision_id}/validations

Validate saved geometry. **Planned: W11**. Frontend: `ValidationPanel`. Dependency: T15. Backend: `validation`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: insert validation_reports. Success: 201. Specific errors: 422 INVALID_GEOMETRY_INPUT. Request DTO: ValidateRequest. Response DTO: Validation.

Request example:

```json
{
  "validator_version": "geom-v1"
}
```

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000006",
  "revision_id": "00000000-0000-4000-8000-000000000002",
  "validator_version": "geom-v1",
  "overall": "pass",
  "checks": [
    {
      "code": "schema_valid",
      "status": "pass",
      "element_ids": [],
      "message": "Schema and reference integrity match.",
      "evidence": {
        "schema_version": "1.0"
      }
    },
    {
      "code": "polygon_valid",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Plot and room rings are simple.",
      "evidence": {}
    },
    {
      "code": "rectilinear",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "All ring edges are axis-aligned.",
      "evidence": {}
    },
    {
      "code": "plot_containment",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Rooms and wall material lie in plot.",
      "evidence": {
        "outside_area_mm2": 0
      }
    },
    {
      "code": "room_overlap",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Room interiors do not overlap.",
      "evidence": {
        "overlap_area_mm2": 0
      }
    },
    {
      "code": "room_requirements",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Count and room types match.",
      "evidence": {
        "matched_count": 2
      }
    },
    {
      "code": "dimension_bounds",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Confirmed clear bounds are met.",
      "evidence": {
        "area_mm2": [
          34960000,
          36480000
        ]
      }
    },
    {
      "code": "wall_consistency",
      "status": "pass",
      "element_ids": [
        "w1",
        "w2",
        "w3",
        "w4",
        "w5"
      ],
      "message": "Room clear faces align with wall faces.",
      "evidence": {}
    },
    {
      "code": "opening_valid",
      "status": "pass",
      "element_ids": [
        "o1",
        "o2"
      ],
      "message": "Door cuts and connects agree with geometry.",
      "evidence": {}
    },
    {
      "code": "required_adjacency",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Required door relation is represented.",
      "evidence": {}
    },
    {
      "code": "connectivity",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Both rooms reachable from exterior.",
      "evidence": {
        "reachable_room_ids": [
          "r1",
          "r2"
        ]
      }
    }
  ],
  "created_at": "2026-10-25T18:00:00Z"
}
```


### E26 GET /api/v1/projects/{project_id}/plans/{plan_id}/revisions/{revision_id}/validations/{validation_id}

Read stored validation report. **Planned: W11**. Frontend: `ValidationPanel`. Dependency: T15. Backend: `validation`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read validation_reports. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: Validation.

Request example:

No body.

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000006",
  "revision_id": "00000000-0000-4000-8000-000000000002",
  "validator_version": "geom-v1",
  "overall": "pass",
  "checks": [
    {
      "code": "schema_valid",
      "status": "pass",
      "element_ids": [],
      "message": "Schema and reference integrity match.",
      "evidence": {
        "schema_version": "1.0"
      }
    },
    {
      "code": "polygon_valid",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Plot and room rings are simple.",
      "evidence": {}
    },
    {
      "code": "rectilinear",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "All ring edges are axis-aligned.",
      "evidence": {}
    },
    {
      "code": "plot_containment",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Rooms and wall material lie in plot.",
      "evidence": {
        "outside_area_mm2": 0
      }
    },
    {
      "code": "room_overlap",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Room interiors do not overlap.",
      "evidence": {
        "overlap_area_mm2": 0
      }
    },
    {
      "code": "room_requirements",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Count and room types match.",
      "evidence": {
        "matched_count": 2
      }
    },
    {
      "code": "dimension_bounds",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Confirmed clear bounds are met.",
      "evidence": {
        "area_mm2": [
          34960000,
          36480000
        ]
      }
    },
    {
      "code": "wall_consistency",
      "status": "pass",
      "element_ids": [
        "w1",
        "w2",
        "w3",
        "w4",
        "w5"
      ],
      "message": "Room clear faces align with wall faces.",
      "evidence": {}
    },
    {
      "code": "opening_valid",
      "status": "pass",
      "element_ids": [
        "o1",
        "o2"
      ],
      "message": "Door cuts and connects agree with geometry.",
      "evidence": {}
    },
    {
      "code": "required_adjacency",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Required door relation is represented.",
      "evidence": {}
    },
    {
      "code": "connectivity",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Both rooms reachable from exterior.",
      "evidence": {
        "reachable_room_ids": [
          "r1",
          "r2"
        ]
      }
    }
  ],
  "created_at": "2026-10-25T18:00:00Z"
}
```


### E27 POST /api/v1/projects/{project_id}/plans/{plan_id}/revisions/{revision_id}/repairs

Propose bounded repair. **Planned: W13 gate**. Frontend: `RepairPanel`. Dependency: T24. Backend: `repair`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: insert repair_runs; insert candidate only on usable solution. Success: 201. Specific errors: 409 PROVIDER_BUSY; 503 SOLVER_UNAVAILABLE. Request DTO: RepairRequest. Response DTO: Repair.

Request example:

```json
{
  "locked_element_ids": [],
  "max_displacement_mm": 500,
  "time_limit_ms": 3000
}
```

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000007",
  "revision_id": "00000000-0000-4000-8000-000000000002",
  "candidate_id": null,
  "outcome": "unsupported",
  "solver_version": "repair-v1",
  "grid_mm": 10,
  "changes": [],
  "checks_before": [
    {
      "code": "schema_valid",
      "status": "pass",
      "element_ids": [],
      "message": "Schema and reference integrity match.",
      "evidence": {
        "schema_version": "1.0"
      }
    },
    {
      "code": "polygon_valid",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Plot and room rings are simple.",
      "evidence": {}
    },
    {
      "code": "rectilinear",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "All ring edges are axis-aligned.",
      "evidence": {}
    },
    {
      "code": "plot_containment",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Rooms and wall material lie in plot.",
      "evidence": {
        "outside_area_mm2": 0
      }
    },
    {
      "code": "room_overlap",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Room interiors do not overlap.",
      "evidence": {
        "overlap_area_mm2": 0
      }
    },
    {
      "code": "room_requirements",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Count and room types match.",
      "evidence": {
        "matched_count": 2
      }
    },
    {
      "code": "dimension_bounds",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Confirmed clear bounds are met.",
      "evidence": {
        "area_mm2": [
          34960000,
          36480000
        ]
      }
    },
    {
      "code": "wall_consistency",
      "status": "pass",
      "element_ids": [
        "w1",
        "w2",
        "w3",
        "w4",
        "w5"
      ],
      "message": "Room clear faces align with wall faces.",
      "evidence": {}
    },
    {
      "code": "opening_valid",
      "status": "pass",
      "element_ids": [
        "o1",
        "o2"
      ],
      "message": "Door cuts and connects agree with geometry.",
      "evidence": {}
    },
    {
      "code": "required_adjacency",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Required door relation is represented.",
      "evidence": {}
    },
    {
      "code": "connectivity",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Both rooms reachable from exterior.",
      "evidence": {
        "reachable_room_ids": [
          "r1",
          "r2"
        ]
      }
    }
  ],
  "checks_after": [],
  "elapsed_ms": 1
}
```


### E28 GET /api/v1/projects/{project_id}/plans/{plan_id}/revisions/{revision_id}/repairs/{repair_id}

Read repair result. **Planned: W13 gate**. Frontend: `RepairPanel`. Dependency: T24. Backend: `repair`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read repair_runs. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: Repair.

Request example:

No body.

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000007",
  "revision_id": "00000000-0000-4000-8000-000000000002",
  "candidate_id": null,
  "outcome": "unsupported",
  "solver_version": "repair-v1",
  "grid_mm": 10,
  "changes": [],
  "checks_before": [
    {
      "code": "schema_valid",
      "status": "pass",
      "element_ids": [],
      "message": "Schema and reference integrity match.",
      "evidence": {
        "schema_version": "1.0"
      }
    },
    {
      "code": "polygon_valid",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Plot and room rings are simple.",
      "evidence": {}
    },
    {
      "code": "rectilinear",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "All ring edges are axis-aligned.",
      "evidence": {}
    },
    {
      "code": "plot_containment",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Rooms and wall material lie in plot.",
      "evidence": {
        "outside_area_mm2": 0
      }
    },
    {
      "code": "room_overlap",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Room interiors do not overlap.",
      "evidence": {
        "overlap_area_mm2": 0
      }
    },
    {
      "code": "room_requirements",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Count and room types match.",
      "evidence": {
        "matched_count": 2
      }
    },
    {
      "code": "dimension_bounds",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Confirmed clear bounds are met.",
      "evidence": {
        "area_mm2": [
          34960000,
          36480000
        ]
      }
    },
    {
      "code": "wall_consistency",
      "status": "pass",
      "element_ids": [
        "w1",
        "w2",
        "w3",
        "w4",
        "w5"
      ],
      "message": "Room clear faces align with wall faces.",
      "evidence": {}
    },
    {
      "code": "opening_valid",
      "status": "pass",
      "element_ids": [
        "o1",
        "o2"
      ],
      "message": "Door cuts and connects agree with geometry.",
      "evidence": {}
    },
    {
      "code": "required_adjacency",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Required door relation is represented.",
      "evidence": {}
    },
    {
      "code": "connectivity",
      "status": "pass",
      "element_ids": [
        "r1",
        "r2"
      ],
      "message": "Both rooms reachable from exterior.",
      "evidence": {
        "reachable_room_ids": [
          "r1",
          "r2"
        ]
      }
    }
  ],
  "checks_after": [],
  "elapsed_ms": 1
}
```


### E29 GET /api/v1/projects/{project_id}/plans/{plan_id}/revisions/{revision_id}/measurements

Get authoritative clear measurements. **Planned: W11**. Frontend: `MeasurementPanel`. Dependency: T16. Backend: `measurements`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read revision; compute no DB write. Success: 200. Specific errors: 422 GEOMETRY_NOT_MEASURABLE. Request DTO: none. Response DTO: Measurement.

Request example:

No body.

Response example:

```json
{
  "revision_id": "00000000-0000-4000-8000-000000000002",
  "geometry_hash": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  "method_version": "measure-v1",
  "plot_area_m2": 80,
  "rooms": [
    {
      "room_id": "r1",
      "area_m2": 34.96,
      "perimeter_m": 24.4,
      "width_mm": 4600,
      "depth_mm": 7600,
      "dimension_kind": "rectangle_clear"
    },
    {
      "room_id": "r2",
      "area_m2": 36.48,
      "perimeter_m": 24.8,
      "width_mm": 4800,
      "depth_mm": 7600,
      "dimension_kind": "rectangle_clear"
    }
  ]
}
```


### E30 GET /api/v1/projects/{project_id}/plans/{plan_id}/revisions/{revision_id}/scene

Get revision-bound scene source. **Planned: W13 gate**. Frontend: `ThreeDViewport`. Dependency: T23. Backend: `visualization`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read revision; compute no DB write. Success: 200. Specific errors: 422 GEOMETRY_NOT_RENDERABLE. Request DTO: none. Response DTO: Scene.

Request example:

No body.

Response example:

Complete `Scene` response JSON is the E30 record in `api.examples.json`; geometry fields exactly match C2 (GeometryInput omits server envelope). This is a normative full example, not an unspecified payload.


### E31 POST /api/v1/projects/{project_id}/plans/{plan_id}/revisions/{revision_id}/exports/ifc

Create bounded IFC artifact. **Planned: W13 gate**. Frontend: `ExportMenu`. Dependency: T25. Backend: `ifc`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: write staged artifact; insert artifacts after verification. Success: 201. Specific errors: 422 IFC_UNSUPPORTED; 503 EXPORTER_UNAVAILABLE; 504 EXPORT_TIMEOUT. Request DTO: IfcRequest. Response DTO: Artifact.

Request example:

```json
{
  "format": "IFC4",
  "exporter_version": "ifc-v1"
}
```

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000008",
  "revision_id": "00000000-0000-4000-8000-000000000002",
  "kind": "ifc",
  "media_type": "application/x-step",
  "byte_size": 2048,
  "sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
  "download_path": "/api/v1/artifacts/00000000-0000-4000-8000-000000000008/content",
  "producer_version": "ifc-v1"
}
```


### E32 POST /api/v1/projects/{project_id}/plans/{plan_id}/revisions/{revision_id}/quantity-reports

Create preliminary quantities and optional priced report. **Planned: W12–13**. Frontend: `QuantityPanel`. Dependency: T21. Backend: `quantities`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: insert quantity_reports snapshot; selected immutable rate set. Success: 201. Specific errors: 422 RATE_UNIT_MISMATCH; 422 GEOMETRY_NOT_MEASURABLE. Request DTO: QuantityRequest. Response DTO: QuantityReport.

Request example:

```json
{
  "rate_set_id": null,
  "method_version": "qty-v1"
}
```

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000012",
  "revision_id": "00000000-0000-4000-8000-000000000002",
  "rate_set_id": null,
  "method_version": "qty-v1",
  "currency": "PKR",
  "items": [
    {
      "code": "floor_finish",
      "quantity": "71.440000",
      "unit": "m2",
      "rate": null,
      "amount": null,
      "assumptions": [
        "Sum of room clear areas; no waste allowance; finish specification unknown."
      ]
    },
    {
      "code": "wall_volume_200mm",
      "quantity": "24.924000",
      "unit": "m3",
      "rate": null,
      "amount": null,
      "assumptions": [
        "Union wall volume 25.68 m3 minus two disjoint door voids totalling 0.756 m3; masonry specification unknown."
      ]
    },
    {
      "code": "door_900x2100",
      "quantity": "2.000000",
      "unit": "each",
      "rate": null,
      "amount": null,
      "assumptions": [
        "Two 900x2100 mm door openings; door material/specification unknown."
      ]
    }
  ],
  "partial_total": "0.00",
  "unpriced_codes": [
    "floor_finish",
    "wall_volume_200mm",
    "door_900x2100"
  ],
  "excluded_work": [
    "MEP",
    "structure design",
    "labour unless rate explicitly includes it"
  ],
  "created_at": "2026-10-25T18:00:00Z"
}
```


### E33 GET /api/v1/projects/{project_id}/plans/{plan_id}/revisions/{revision_id}/quantity-reports/{report_id}

Read historical quantity report. **Planned: W12–13**. Frontend: `QuantityHistory`. Dependency: T21. Backend: `quantities`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read quantity_reports. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: QuantityReport.

Request example:

No body.

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000012",
  "revision_id": "00000000-0000-4000-8000-000000000002",
  "rate_set_id": null,
  "method_version": "qty-v1",
  "currency": "PKR",
  "items": [
    {
      "code": "floor_finish",
      "quantity": "71.440000",
      "unit": "m2",
      "rate": null,
      "amount": null,
      "assumptions": [
        "Sum of room clear areas; no waste allowance; finish specification unknown."
      ]
    },
    {
      "code": "wall_volume_200mm",
      "quantity": "24.924000",
      "unit": "m3",
      "rate": null,
      "amount": null,
      "assumptions": [
        "Union wall volume 25.68 m3 minus two disjoint door voids totalling 0.756 m3; masonry specification unknown."
      ]
    },
    {
      "code": "door_900x2100",
      "quantity": "2.000000",
      "unit": "each",
      "rate": null,
      "amount": null,
      "assumptions": [
        "Two 900x2100 mm door openings; door material/specification unknown."
      ]
    }
  ],
  "partial_total": "0.00",
  "unpriced_codes": [
    "floor_finish",
    "wall_volume_200mm",
    "door_900x2100"
  ],
  "excluded_work": [
    "MEP",
    "structure design",
    "labour unless rate explicitly includes it"
  ],
  "created_at": "2026-10-25T18:00:00Z"
}
```


### E34 GET /api/v1/artifacts/{artifact_id}/content

Download authorized artifact bytes. **Planned: W13 gate**. Frontend: `ExportMenu`. Dependency: T25. Backend: `artifacts`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: join artifact to project owner; read private file. Success: 200. Specific errors: 404 ARTIFACT_NOT_FOUND; 503 ARTIFACT_MISSING. Request DTO: none. Response DTO: Binary.

Request example:

No body.

Response example:

Binary response; `Content-Disposition: attachment` for IFC, inline private image for trace; `X-Content-Type-Options: nosniff`. No JSON success envelope.


### E35 GET /api/v1/rule-packs

List rule pack applicability metadata. **Planned: FYP-II**. Frontend: `CompliancePanel`. Dependency: T33. Backend: `compliance`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read rule_packs metadata; no activation by end user. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: RulePackPage.

Request example:

No body.

Response example:

```json
{
  "items": [
    {
      "id": "00000000-0000-4000-8000-000000000009",
      "name": "Unverified example pack",
      "version": "draft-1",
      "jurisdiction": "TBD Karachi jurisdiction",
      "plot_category": "TBD",
      "regulation_version": "TBD",
      "status": "draft",
      "sources": [
        "Source applicability unresolved"
      ],
      "review_reference": null,
      "rules": []
    }
  ],
  "next_cursor": null
}
```


### E36 POST /api/v1/projects/{project_id}/plans/{plan_id}/revisions/{revision_id}/compliance-reports

Run applicable building-rule pack. **Planned: FYP-II**. Frontend: `CompliancePanel`. Dependency: T34. Backend: `compliance`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: insert compliance_reports snapshot even if applicability unknown. Success: 201. Specific errors: 422 RULE_PACK_MISMATCH. Request DTO: ComplianceRequest. Response DTO: Compliance.

Request example:

```json
{
  "rule_pack_id": "00000000-0000-4000-8000-000000000009"
}
```

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000013",
  "revision_id": "00000000-0000-4000-8000-000000000002",
  "rule_pack_id": "00000000-0000-4000-8000-000000000009",
  "overall": "unknown",
  "checks": [
    {
      "code": "pack_applicability",
      "status": "unknown",
      "element_ids": [],
      "message": "Pack is unverified; legal checks not executed.",
      "evidence": {}
    }
  ],
  "disclaimer": "Concept-design check only; no permit approval."
}
```


### E37 POST /api/v1/projects/{project_id}/plans/{plan_id}/alternatives

Generate and compare bounded alternatives. **Planned: FYP-II**. Frontend: `AlternativesPanel`. Dependency: T36. Backend: `alternatives`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: insert alternative_sets, candidates, alternative_members. Success: 201. Specific errors: 503 PROVIDER_UNAVAILABLE; 504 GENERATION_TIMEOUT. Request DTO: AlternativeRequest. Response DTO: AlternativeSet.

Request example:

```json
{
  "requirements_version_id": "00000000-0000-4000-8000-000000000003",
  "base_revision_id": null,
  "modes": [
    "retrieval"
  ],
  "count": 2,
  "seed": 1
}
```

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000014",
  "plan_id": "00000000-0000-4000-8000-000000000004",
  "requirements_version_id": "00000000-0000-4000-8000-000000000003",
  "candidate_ids": [
    "00000000-0000-4000-8000-000000000005"
  ],
  "metrics": [
    {
      "candidate_id": "00000000-0000-4000-8000-000000000005",
      "hard_pass_rate": 1,
      "mean_area_error": null,
      "adjacency_satisfaction": 1
    }
  ],
  "failures": [
    "Second distinct compatible candidate unavailable."
  ],
  "ranking_method": "hard validity first; soft preference score disclosed"
}
```


### E38 GET /api/v1/projects/{project_id}/plans/{plan_id}/alternatives/{alternative_id}

Read comparison and candidate references. **Planned: FYP-II**. Frontend: `AlternativesPanel`. Dependency: T36. Backend: `alternatives`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read alternative_sets/members/candidates. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: AlternativeSet.

Request example:

No body.

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000014",
  "plan_id": "00000000-0000-4000-8000-000000000004",
  "requirements_version_id": "00000000-0000-4000-8000-000000000003",
  "candidate_ids": [
    "00000000-0000-4000-8000-000000000005"
  ],
  "metrics": [
    {
      "candidate_id": "00000000-0000-4000-8000-000000000005",
      "hard_pass_rate": 1,
      "mean_area_error": null,
      "adjacency_satisfaction": 1
    }
  ],
  "failures": [
    "Second distinct compatible candidate unavailable."
  ],
  "ranking_method": "hard validity first; soft preference score disclosed"
}
```


### E39 GET /api/v1/rate-sets

List rate-set metadata and items. **Planned: W12 contract; FYP-II reviewed rates**. Frontend: `QuantityPanel`. Dependency: T21. Backend: `quantities`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read immutable rate_sets. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: RateSetPage.

Request example:

No body.

Response example:

```json
{
  "items": [
    {
      "id": "00000000-0000-4000-8000-000000000010",
      "name": "Illustrative rates only",
      "version": 1,
      "currency": "PKR",
      "location": "Karachi example only",
      "effective_date": "2026-10-25",
      "status": "draft",
      "items": []
    }
  ],
  "next_cursor": null
}
```


### E40 GET /api/v1/health/ready

Report API and database readiness. **Planned: W7**. Frontend: `Demo readiness script`. Dependency: T01. Backend: `core`.

Public minimal readiness; no credentials/configuration disclosure. DB effect: SELECT 1 only. Success: 200. Specific errors: 503 DATABASE_UNAVAILABLE. Request DTO: none. Response DTO: Health.

Request example:

No body.

Response example:

```json
{
  "status": "ok",
  "database": "connected"
}
```


### E41 POST /api/v1/projects/{project_id}/trace-assets

Store calibrated sketch reference. **Planned: FYP-II; manual canvas W12**. Frontend: `TraceImportDialog`. Dependency: T44. Backend: `artifacts`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: store private trace file; insert trace_assets. Success: 201. Specific errors: 413 FILE_TOO_LARGE; 415 UNSUPPORTED_MEDIA. Request DTO: TraceUpload. Response DTO: TraceAsset.

Request example:

Multipart file field, PNG/JPEG only; <=5,000,000 bytes; decode dimensions <=10,000 by 10,000 and <=25 million pixels; reject malformed files, strip EXIF and use a generated filename.

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000015",
  "project_id": "00000000-0000-4000-8000-000000000001",
  "media_type": "image/png",
  "byte_size": 4096,
  "sha256": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
  "created_at": "2026-10-25T18:00:00Z"
}
```


### E42 GET /api/v1/projects/{project_id}/trace-assets/{asset_id}/content

Load private trace background. **Planned: FYP-II**. Frontend: `TraceCanvas`. Dependency: T44. Backend: `artifacts`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read authorized trace file. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: Binary.

Request example:

No body.

Response example:

Binary response; `Content-Disposition: attachment` for IFC, inline private image for trace; `X-Content-Type-Options: nosniff`. No JSON success envelope.


### E43 POST /api/v1/projects/{project_id}/requirements/interpret

Suggest requirements for confirmation. **Planned: W12 form assist; prompted W13 gate**. Frontend: `BriefPanel`. Dependency: T18. Backend: `generation`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: no domain write; success receipt only; E12 confirms. Success: 200. Specific errors: 503 MODEL_UNAVAILABLE; 504 GENERATION_TIMEOUT. Request DTO: InterpretRequest. Response DTO: RequirementsDraft.

Request example:

```json
{
  "brief": "A one-bedroom concept with living room and a connecting door.",
  "plot": {
    "ring": [
      [
        0,
        0
      ],
      [
        10000,
        0
      ],
      [
        10000,
        8000
      ],
      [
        0,
        8000
      ],
      [
        0,
        0
      ]
    ]
  }
}
```

Response example:

```json
{
  "payload": {
    "schema_version": "1.0",
    "brief": "A one-bedroom concept with living room and a connecting door.",
    "plot": {
      "ring": [
        [
          0,
          0
        ],
        [
          10000,
          0
        ],
        [
          10000,
          8000
        ],
        [
          0,
          8000
        ],
        [
          0,
          0
        ]
      ]
    },
    "rooms": [
      {
        "id": "need1",
        "type": "living",
        "min_width_mm": null,
        "min_depth_mm": null,
        "max_width_mm": null,
        "max_depth_mm": null,
        "min_area_mm2": null,
        "max_area_mm2": null
      },
      {
        "id": "need2",
        "type": "bedroom",
        "min_width_mm": null,
        "min_depth_mm": null,
        "max_width_mm": null,
        "max_depth_mm": null,
        "min_area_mm2": null,
        "max_area_mm2": null
      }
    ],
    "adjacencies": [
      {
        "room_a": "need1",
        "room_b": "need2",
        "relation": "door",
        "strength": "hard"
      }
    ],
    "preferences": {
      "orientation_note": "No additional preference"
    },
    "storeys": 1,
    "jurisdiction": null,
    "plot_category": null
  },
  "unresolved_fields": [
    "rooms/need1/geometric_bounds",
    "rooms/need2/geometric_bounds"
  ],
  "method": "deterministic_form_assist",
  "source_brief": "A one-bedroom concept with living room and a connecting door."
}
```


### E44 GET /api/v1/projects/{project_id}/plans/{plan_id}/revisions/{revision_id}/results

Discover stored results; required query kind=validation|repair|quantity|compliance|artifact. **Planned: W11 reports; other kinds as their modules land**. Frontend: `RevisionHistory/ResultHistory`. Dependency: T15. Backend: `revisions`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read authorized revision results by kind, stable pagination; absent future table returns empty list. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: RevisionResultPage.

Request example:

No body.

Response example:

```json
{
  "items": [
    {
      "id": "00000000-0000-4000-8000-000000000006",
      "revision_id": "00000000-0000-4000-8000-000000000002",
      "result_type": "validation",
      "created_at": "2026-10-25T18:00:00Z",
      "producer_version": "geom-v1",
      "detail_path": "/api/v1/projects/00000000-0000-4000-8000-000000000001/plans/00000000-0000-4000-8000-000000000004/revisions/00000000-0000-4000-8000-000000000002/validations/00000000-0000-4000-8000-000000000006",
      "artifact_metadata": null
    }
  ],
  "next_cursor": null
}
```


### E45 GET /api/v1/projects/{project_id}/plans/{plan_id}/revisions/{revision_id}/compliance-reports/{report_id}

Read historical compliance report. **Planned: FYP-II**. Frontend: `ComplianceHistory`. Dependency: T34. Backend: `compliance`.

Session required; owner-only for project data; authenticated mutations require CSRF/Origin. DB effect: read compliance_reports and exact rule pack. Success: 200. Specific errors: none beyond applicable common errors. Request DTO: none. Response DTO: Compliance.

Request example:

No body.

Response example:

```json
{
  "id": "00000000-0000-4000-8000-000000000013",
  "revision_id": "00000000-0000-4000-8000-000000000002",
  "rule_pack_id": "00000000-0000-4000-8000-000000000009",
  "overall": "unknown",
  "checks": [
    {
      "code": "pack_applicability",
      "status": "unknown",
      "element_ids": [],
      "message": "Pack is unverified; legal checks not executed.",
      "evidence": {}
    }
  ],
  "disclaimer": "Concept-design check only; no permit approval."
}
```
## C5 Component and module interfaces

| Module | Input → output | Allowed dependencies and responsibility |
| --- | --- | --- |
| core | settings/request context → validated settings/error envelope | No feature imports; DB engine, logging, limits and errors only. |
| identity | credentials/session → User/Session | accounts/profiles/sessions; never exposes hashes. |
| projects | owner + CRUD DTO → Project | owner filtering and aggregate deletion. |
| requirements | owner + RequirementsCreate → RequirementsVersion | validates vocabulary/references; owns confirmed-version creation. |
| geometry | GeometryInput + RequirementsPayload → normalized copy/checks/measurements | Pure functions; no database, filesystem, FastAPI, model or UI imports. Normalization returns preview/diff; cannot mutate saved geometry. |
| revisions | owner + expected head + GeometryInput → Revision | sole revision writer; calls pure schema checks; owns head CAS transaction. |
| generation | requirements + base geometry? + mode/seed → CandidateDraft | provider interface `produce(requirements,base,seed,deadline)->{geometry_input?,source,checks,failure_code?}`; retrieval/prompted/adapted implementations; no head writes. |
| validation | Geometry + RequirementsPayload + version → checks/overall | pure checks, then validation service persists report; no legal claims. |
| repair | Geometry + RequirementsPayload + locks/bounds/deadline → RepairDraft | CP-SAT rectangular subset, invokes same validator; no head write. |
| measurements | Geometry → Measurement | shared pure geometry functions; no duplicate UI business formulas. |
| visualization | Geometry → Scene | scene-v1 carries canonical Geometry and units=mm; render_units=m explicitly names the Three.js output unit. The adapter divides coordinates and lengths exactly once. No second editable geometry. |
| ifc | validated Geometry + exporter version → verified artifact bytes/manifest | IfcOpenShell adapter only; cannot write revisions. |
| quantities | Geometry + optional immutable RateSet → QuantityReport | deterministic measurement rules; decimal arithmetic, explicit missing rates. |
| compliance | Geometry + RequirementsPayload + RulePack → Compliance | applicability first; unverified/missing pack produces unknown; no geometry changes. |
| alternatives | requirements/base + modes/count → CandidateDraft[]/metrics | composes existing providers/validator; no separate geometry format. |
| artifacts | owner + artifact ID → metadata/stream | generated keys, ownership, staged writes, integrity and GC. |

Modules communicate by Python typed DTOs and explicit service calls inside one FastAPI process. HTTP is the frontend boundary, not an internal service mesh. Routers call services; services control transactions; repositories only read/write their own tables through an injected SQLAlchemy Session. Other modules never update floor_plans.current_revision_id. Providers receive data, not unrestricted tool permissions. Uploaded text/JSON and model output are untrusted content and cannot select SQL, file paths, shell commands or tools.

Frontend stable interfaces: `ApiClient.request<T>(method,path,body?,context)` maps one envelope to `ApiError`; AuthProvider holds Session state in memory; ProjectPage loads E09/E16; EditorStore holds selected saved Revision plus a separate local GeometryInput draft and undo stack; RevisionService saves E18 then invalidates exact dependent keys. CanvasRenderer consumes GeometryInput only, no API access. ThreeAdapter consumes Scene plus revision selection. Candidate/Repair/Compliance panels consume typed DTOs, never parse ad hoc strings. Form field errors use error.details.path. Unsaved draft navigation prompts before discarding.

## C6 Fixtures and independent module work

| Fixture | Exact purpose and expected facts |
| --- | --- |
| FX-01 `geometry.example.json` + `requirements.example.json` | Authored synthetic two-room 10 m × 8 m plot; living 34.96 m2, bedroom 36.48 m2, total room finish 71.44 m2. Two verified doors provide exterior→living→bedroom connectivity. No dataset permission implied. |
| FX-02 overlap | Copy FX-01, move r2 west by 400 mm; validator fails overlap and wall/room consistency; measurements may show room area but reports requiring material consistency are blocked. |
| FX-03 outside | Copy FX-01, translate r1 north 1000 mm; containment fails and no export. |
| FX-04 stale save | Two clients load R; first saves R2; second E18 with expected R gets 409 and preserves local draft. |
| FX-05 missing door | Delete o2; door adjacency and connectivity fail, not pass from proximity. |
| FX-06 unknown rule/rate | No verified jurisdiction pack, no rates; compliance unknown, quantity items unpriced, no legal pass/complete estimate. |
| FX-07 unsupported repair | Nonrectangular room or connected wall network outside repair pilot; outcome unsupported and no new revision. |
| FX-08 malformed output | Provider returns invalid JSON, unknown room ID or off-grid coordinate; no adoption, no head change. |
| FX-09 repaired rectangle | Isolated axis-aligned nonoverlapping wall-free room placement test; CP-SAT proposes bounded translations, check results visible; user approval still required. This is a solver fixture, not a complete house. |

Test doubles implement the same provider/renderer/export interfaces, return labelled fixture data and never count as completed F1/F4/F6/F9. Frontend may use MSW handlers generated from OpenAPI examples while backend proceeds independently. Backend uses typed fixtures with real PostgreSQL integration tests. Contract tests validate DTO examples, error shapes, ownership and optimistic concurrency; switch to real endpoints before ticket completion. A feature is connected only when its browser action persists/reads the real database and the corresponding acceptance test passes.

## C7 Deterministic retrieval rule and repair contracts

### Retrieval v1

Library records are canonical GeometryInput plus exact source release/permission status and stable library ID. Only authored fixtures or explicitly permissioned releases may be enabled. Hard filters: schema_version=1.0, same single storey/grid/units, exactly equal canonical plot ring and orientation, exact room-type multiset/count and supported coordinate limits. No automatic scaling, rotation, mirroring or wall-thickness change is permitted. Map library rooms to requirement room instances by type then lexicographically sorted stable IDs; if multiple assignments exist, choose the lexicographically smallest assignment that satisfies all hard per-instance bounds and required adjacency. Cap assignment search at 1,000 permutations; exceeding the cap yields no-compatible-match for that source, not a random mapping. Preserve source room IDs as a lineage map in source.reference/manifest; output room IDs may remain source IDs with requirement_room_id updated. Rewrite required_adjacencies from the confirmed requirements, then run the same full validator. Only candidates with all requested hard checks pass and no required unknown are eligible for v1 retrieval. Soft preferences do not change geometry.

Rank eligible candidates by (soft adjacency failures ascending, sum of absolute room-area error divided by target area ascending where a target exists, stable library ID ascending). A target area exists only when min=max; otherwise area error is null and excluded from ranking, not assumed zero quality. All missing soft metrics are shown as unknown; ties fall to library ID. Return one candidate for E21; F10 reuses ranked distinct geometry hashes. Empty library/no eligible candidate returns 422 NO_COMPATIBLE_LAYOUT with no domain write. Retrieval is a tested baseline, not a promise that every brief has a match. Synthetic fixtures and actual research data have separate manifests. T18 must implement these rules rather than redesign compatibility.

### Rule definition v1

`RulePack.rules` is an array of exact `RuleDefinition` DTOs in contract-dtos/OpenAPI. Every record contains id, title, clause_reference, source_reference, applicability (jurisdiction, plot_category, optional min/max plot area), test, required_inputs and explicit manual-review exceptions. Supported discriminated test variants are min_clear_width(room_type,value_mm), min_room_area(room_type,value_mm2), max_coverage(basis=building_outer_envelope,max_basis_points) and min_setback(plot_edge,value_mm). These describe an engine vocabulary, not actual Karachi thresholds. No legal numeric values are invented by this package.

A verified pack must have exact source/version/applicability review evidence; an exception record always requires manual review. If an exception is present and no applicable reviewed resolution is recorded in the pack version, that rule is unknown. A jurisdiction/category/plot-area rule outside applicability is not_applicable with reason; missing required input, unverified pack or unsupported geometry is unknown. Minimum clear width is min(rectangle width,depth) for the selected room type; nonrectangles are unknown in v1. Coverage=building outer-envelope area/plot area, reported in basis points; setbacks are axis distances to rectangle plot edges and are unknown for other plot shapes. Unknown predicate/version fails pack import, not a legal pass. All relevant matching rooms must satisfy a min predicate; no matching required room makes the rule not_applicable unless its reviewed clause explicitly requires existence. No expression eval, Python execution or model-interpreted legal text is allowed. Changing the predicate vocabulary requires a versioned contract extension and tests.

### Wall and opening aware repair v1 continuation

T24 is a geometry-only solver slice and earns no claim of complete house repair. T47/T48 add one precise supported house subset: an axis-aligned rectangular exterior envelope, exactly four exterior walls, exactly two rectangular clear rooms, one full-span straight interior partition, uniform known wall thickness, and existing valid door/window cuts. The partition may be vertical or horizontal, with its two room assignments explicit. All other topologies return unsupported. The plot must be a rectangle containing the fixed exterior envelope. Hard door relationships/count/types remain fixed. Existing invalid openings or ambiguous topology make the case unsupported rather than guessed.

Model: one integer variable is the partition axis coordinate divided by 10. Exterior wall axes and openings remain fixed. Partition start/end retain their exterior-junction coordinates along the span; its perpendicular coordinate moves. Its openings translate with the partition, retaining wall_id, offset, width, sill, height and connects. Adjacent clear room faces are recomputed at partition axis +/- half-thickness; other room faces remain fixed. Enforce each room’s min/max width/depth/area (constant orthogonal span makes area bound linear), nonoverlap/containment, valid opening positions/connectivity, locked elements and requested max displacement for every affected vertex. A locked room/partition/attached opening fixes the relevant coordinate. Exterior openings may not cross a changed room ownership boundary; solver adds separation bounds and revalidates connects. Minimize absolute partition displacement, with smaller coordinate as deterministic tie break. No requirement is relaxed and all original hard checks must pass after reconstruction. Timeout remains unknown; infeasible_model means no solution in this bounded model only.

Repair.changes contains element_id, element_kind, change_type, nullable dx_mm/dy_mm and exact before/after element snapshots. For resize, dx/dy may be null and rings are authoritative; partition/attached openings show their own snapshots even when their local offset values stay unchanged. GeometryInput candidate is the complete proposed geometry, never only a patch. E24 additionally enforces repair base=head, requirements_version=base requirements, original lock set preserved and all hard checks revalidated under the same validator version. A stale repair is recomputed; it cannot be reparented by changing expected head. Source metadata is server-assigned from the provider/repair record. For ordinary E18 edits, only manual/traced source is accepted; developer-authored fixture import is test/demo-only. Edited copies record original revision reference as lineage and are not labelled untouched prompted/adapted/repair output.

Acceptance for T47/T48: vertical and horizontal two-room split fixtures, fixed exterior boundary, shifted partition and door voids consistent, all bounds met, locked partition unchanged, door crossing blocked, timeout distinct, stale repair blocked, old revision hash unchanged, and accepted revision measurements/IFC/quantities derived from changed geometry. General multi-room/fabric remodelling remains a documented future limitation until additional explicit subset tickets are scoped; the bounded committed repair capability is delivered by this supported subset.

### Shared check registry and derived output preconditions

geom-v1 codes: schema_valid, polygon_valid, rectilinear, plot_containment, room_overlap, room_requirements, dimension_bounds, wall_consistency, opening_valid, required_adjacency, connectivity. Evidence lengths/areas are integer mm/mm2; metric report conversions are labelled. Required hard check failure makes overall=fail; otherwise required unknown makes overall=unknown; otherwise overall=pass. Not_applicable is excluded with reason. Soft adjacency results are retained with evidence strength=soft and do not determine hard overall or its denominator. Hard pass rate = passed applicable hard checks / all applicable hard checks including unknown; if no applicable checks, metric=null. Failed or unknown prerequisite topology means dependent checks unknown rather than made-up measurements. Candidate provider output uses the same registry/version. API examples list the complete expected FX-01 check set; these remain expected fixture outputs, not executed results.

3D/IFC/material quantities share one outer-envelope utility. Supported basic output: one connected exterior wall cycle with orthogonal joints, square-capped uniform-height wall union, no courtyard/hole in the enclosing footprint and valid interior wall/opening topology. Derive outer envelope as the exterior boundary polygon enclosed by that cycle using its outer wall faces, not plot area or a convex hull. Verify a single simple polygon containing wall material/room interiors and no unexplained gap; disconnected/open/ambiguous envelope returns 422 GEOMETRY_NOT_RENDERABLE/IFC_UNSUPPORTED/GEOMETRY_NOT_MEASURABLE as applicable. Scene slab footprint and IFC IfcSlab use that same envelope; floor finish still uses clear room areas. Union overlapping wall prisms once; union valid opening voids before subtraction. No silently filled hole/courtyard or missing opening is accepted.

Rate application: quantity codes, units and dimensional category must match exactly; one rate item per code per immutable set. Choosing a reviewed set is explicit user confirmation of its listed specification assumptions, which are displayed before submission and copied into report assumptions. Material/finish specification is never inferred from geometry. If no confirmed compatible specification/rate exists, quantity remains unpriced; unit agreement alone is insufficient. Example fixture produces floor_finish 71.440000 m2, wall_volume_200mm 24.924000 m3 and door_900x2100 2 each. Rates remain null. Wall derivation: 8.56 m2 union footprint ×3 m height =25.68 m3, minus two disjoint 0.9×0.2×2.1 m voids =24.924 m3. Store price arithmetic in Decimal, round each line once to 0.01 PKR using ROUND_HALF_UP, sum rounded lines; retain quantity to six decimals and rate to four. Reject overflow beyond numeric(18,2) with 422 QUANTITY_RANGE. No waste/labour/tax inclusion unless explicit in the chosen specification. A zero partial total with unpriced items is never “free construction”.

E44 query kind enumerates one result family per request; all stored history is accessible through stable cursor pagination. Returned detail_path resolves E26/E28/E33/E45, or E34 download for artifact entries whose artifact_metadata includes full metadata. Unknown kind returns 422; future disabled result kinds return an empty page without querying an uncreated table. This is a private owner-scoped manifest, never a public directory listing. AuthProvider clears per-user caches and local drafts on logout/account switch; only explicitly permitted local recovery while the same user remains signed in is retained. Demo backup freezes writes before pg_dump and artifact manifest copy; resume only after both complete, then restore to isolated test storage and compare checksums.

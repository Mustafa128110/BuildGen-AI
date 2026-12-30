# Independent Backend Architect Review B

Review executed on 25 October 2026. Reviewer: installed **Backend Architect** agent, invoked independently with the Backend Architect role. The installed configuration is `C:/Users/masho/.codex/agents/engineering-backend-architect.toml`; an exact file named `BACKEND-ARCHITECT.toml` was not supplied. Its complete instructions were read. Its enterprise examples and generic performance aspirations were not treated as BuildGen requirements.

This review concerns the initial complete draft produced before incorporation of these findings. The parent agent is revising the shared package concurrently. Findings below therefore require a correction check against the final regenerated contracts; they do not assert the current files still contain every original issue. No application implementation, runtime compatibility test, database migration, university approval, dataset permission or professional architectural certification occurred in this review.

## Material reviewed

- Complete proposal extraction `work/proposal.txt`, all 11 PDF pages, including both schedules and references; complete supplied iteration image inspected visually.
- Complete SRS template extraction and sign-up example extraction; source authority/conflict register.
- Complete semantic content of Documents A, B and C, with bounded reads. Ticket content was also read from the complete `tickets.json` register; repeated ticket cards share that register's fields and common DoD.
- Full PostgreSQL DDL and canonical example. Full geometry schema definitions compared with OpenAPI component definitions.
- All 43 OpenAPI operations, parameters, request/success schemas/examples, security and response status declarations; all 53 DTO definitions inspected. All API examples were parsed and compared with their OpenAPI copies. Repeated geometry/requirements examples were reviewed through their authoritative fixture and equality checks.

## Findings requiring correction before final planning baseline

| ID | Severity | Affected contracts | Issue and required correction |
| --- | --- | --- | --- |
| BA-01 | High | RequirementsPayload; FR-F3-02; T10/T15 | The SRS promises checks of minimum/maximum dimensions, but room requirements expose only min_width_mm and min_depth_mm, plus area min/max. Add nullable max_width_mm/max_depth_mm, exact min<=max/orientation semantics, form behavior and negative fixtures; update all examples and schemas. |
| BA-02 | High | C1 canonical/revision rules; E18/E21/E24 | Explicitly require geometry.plot to equal the referenced immutable requirements plot and geometry.requirements_version_id to equal the record's requirements reference. Otherwise a caller/provider can enlarge its own plot to make containment pass or contradict the candidate's requirement ID. Changing plot requirements must create a new confirmed requirements version. Add rejection tests. |
| BA-03 | High | FR-F4-04; E24; candidates.base_revision_id | Expected-head comparison alone does not protect a repair based on an older plan when the client submits the newer head. At adoption, a repair candidate must additionally have base_revision_id equal to the locked current head; require candidate requirements/locks to match its base. A stale repair must be recomputed, not approved by changing expected_current_revision_id. |
| BA-04 | High | C1 idempotency; E01; request_receipts | An unkeyed SHA-256 request hash of registration JSON containing a password becomes a fast offline password verifier beside the slow password hash. Exclude the password from receipt hashing and verify supplied password with Argon2id on registration replay, or use a separately keyed HMAC. Never persist credential-bearing bodies. Receipt lookup/replay must occur after authorization but before current-head/version checks; otherwise a successful revision POST retried with its original expected head returns conflict rather than replay. |
| BA-05 | High | E26/E28/E33/E34/E36; history UI | Historical reports/artifacts cannot be rediscovered after reload because get-by-ID routes require IDs that no revision-level listing returns. Add one owner-scoped paginated revision-results/manifest endpoint listing stored validations, repairs, quantity/compliance reports and artifact metadata, plus exact get semantics where missing. Persisted history must not depend on browser memory. |
| BA-06 | High | Candidate DTO; C3 candidate provenance | C3 requires candidate check snapshots to identify validator version, but Candidate exposes neither validator_version nor the DB's provider_version. Add these explicit fields to DTO/DDL as appropriate and define source metadata assignment during adoption. E18 must reject forged prompted/adapted/repair provenance; edited copies preserve truthful lineage without impersonating provider output. |
| BA-07 | High | E43 RequirementsDraft example | A brief with no dimensions produces fabricated 4000/3000 mm bounds and area minima while unresolved_fields is empty. Unknown extracted bounds should be null and listed as unresolved. If suggested defaults are supported, label them separately and require explicit confirmation. No example should imply absent requirements were extracted as facts. |
| BA-08 | Medium | Scene DTO; C5; E30 | Scene says units=m but embeds unchanged Geometry with units=mm and mm coordinates. This invites double conversion. Use an explicit units=mm and render_units=m boundary, or expose converted mesh coordinates under a distinct exact schema. Keep one conversion rule across Three.js/IFC tests. |
| BA-09 | Medium | F1 retrieval; T18; provider interface | “Compatible-plan retrieval” needs a deterministic contract. Specify hard filters, room-instance mapping, whether scaling/rotation is permitted, candidate ranking/tie breaks, empty-library/no-match behavior and provenance. A recommended minimal baseline is exact plot size/orientation and room-type counts with no automatic scale changes, shared validation and disclosed deterministic ranking. |
| BA-10 | Medium | rule_packs.rules JSONB; T33/T34 | The future rule engine's actual rule record is unspecified. Provide exact fields for rule ID, source clause/version, applicability, supported predicate vocabulary, parameters/units, required inputs and unknown/not-applicable semantics. This is a contract requirement, not a request to invent local legal rules. |
| BA-11 | Medium | F4 continuation; T24; FYP-II backlog | T24 implements wall-free rectangular translations only. The proposal's house-repair scope remains a vague future extension, with no ticket defining a bounded coherent wall/opening-aware repair slice. Add small dependency-ordered continuation tickets and an exact supported transformation/validation/approval contract, or clearly label that portion's technical design unresolved. Do not represent the solver utility as completed house repair. |
| BA-12 | Medium | FX-03; Point schema; containment acceptance | Translating r1 west by 500 mm makes x=-300, which is rejected by Point.minimum=0 before geometric containment validation. Use an out-of-plot north/east translation still inside global coordinate limits, or deliberately support signed draft coordinates. Match fixture expectations to the chosen contract. |
| BA-13 | Medium | OpenAPI error responses | Idempotent POSTs E07/E15/E25/E31/E32/E36/E37/E41/E43 lack a declared 409 response despite the universal idempotency conflict policy. Declare it for every idempotent route. Also align applicable deadline/busy errors with shared budgets and success response headers such as Location/X-Request-ID. |
| BA-14 | Medium | API→ticket dependencies; A feature target dates | E01 references T02 while auth is implemented in T03; E36 references T33 rather than engine T34; E37/E38 reference T34 rather than T36; E41/E42 reference T35 rather than T44. FR-F2-04 is marked W10 despite calibrated tracing being T44/FYP-II. Regenerate cards/OpenAPI/examples from the final ticket/target mapping to avoid contradictory assignments. |
| BA-15 | Medium | runtime DB permissions; aggregate deletion; C3 | SQL comments imply immutable-record deletions use a maintenance role, while project DELETE is a normal user workflow. State one concrete privilege strategy. Recommended: runtime may delete an authorized projects row, child CASCADE actions remove the aggregate, runtime has no direct UPDATE/DELETE privileges on immutable child tables; migration/account maintenance stays separate. Do not require the API to hold a broad maintenance credential. |

## Refinements for implementation clarity

- Define the validator check-code registry, evidence units and overall aggregation: any relevant hard fail→fail, no fails but required unknown→unknown, otherwise pass. Keep soft preference outcomes out of hard-constraint pass-rate denominators; explain not-applicable treatment. A one-check example labelled overall pass must not be mistaken for a full validator result.
- Make item specification/rate matching exact. Geometry has thickness/size but does not establish masonry material or floor-finish specification. Report missing specification as unpriced/unknown or retain an explicit reviewed quantity/rate assumption; unit match alone is insufficient. Preserve all selected wall/floor/opening quantity items in the representative complete report.
- Final IFC/3D gates should state the accepted exterior envelope/junction/opening subset. The slab footprint should have one deterministic derivation with unsupported/disconnected envelopes rejected, not reconstructed differently by each exporter.
- Adopt a freeze-before-backup procedure for the local demo so pg_dump and private files correspond. Clear authenticated caches/local drafts on logout or account change so an old draft is not revealed to a different account.
- Add a named CPU/small-model data/compute feasibility decision before the W13 integration pilot where possible; the proposed fallback is sound, but deferring the first measured model check to W13 leaves little recovery time. No training is required at midterm.

## Validated design strengths and feasibility conclusion

The modular monolith, single database, explicit owner checks, composite plan/project foreign keys, one revision writer, immutable snapshots, typed provider seam, user approval and bounded process isolation are appropriate. No broker, microservices, Redis, Kubernetes or distributed tracing is justified by the specified local FYP use case.

Week 7 has a genuine browser→API→PostgreSQL mandatory scope independent of AI. Its critical path is approximately 5.5 focused calendar days, with some auth/profile/project work parallel after T03; it is tight but feasible if runtime setup and baseline documents do not consume the reserved contingency. W11–12 remain ambitious for novice geometry developers, so preserving W13 gates and W14 testing reserve is essential. Optional gates must not be counted as assumed completions.

The 40% rubric arithmetic is correct: weights sum to 100; conservative target subcriteria sum to 58; excluding 8 foundation points gives 50/92=54.35%. An initial mental addition error in a preliminary message was withdrawn before this report. The rubric is defensible as a proposal only after institutional acceptance and evidence linkage; it does not establish an approved or achieved completion percentage. Cross-cutting revision criteria must be credited only for their independent acceptance behavior, not merely because each feature also carries a revision ID.

Static checks performed: JSON parsing succeeded for the inspected contract files; all 531 OpenAPI local component references resolved; geometry definitions matched their OpenAPI copies after reference-prefix substitution; API example copies matched the OpenAPI examples. These are document-contract checks only, not JSON Schema semantic validation, OpenAPI validator certification, PostgreSQL execution or application testing.

## Review status

**Review B performed. Corrections required; no blanket approval.** High findings BA-01 through BA-07 should be resolved before marking the planning package final. Medium findings concern contract executability and should be addressed or explicitly recorded as residual limitations. A final correction verification is pending regeneration by the parent agent. Professional reviewer access, approved jurisdiction/category, dataset rights, real rates, package compatibility and the university's completion rubric remain external dependencies.


# Backend Architect correction verification

Independent correction verification executed on 25 October 2026 against regenerated planning outputs. This follows the initial independent review in `work/backend_review.md`. Only this verification report was written by the reviewer; deliverables were not edited by this review.

## Disposition of original findings

| Finding | Verification evidence | Status |
| --- | --- | --- |
| BA-01 Dimension maxima | RequirementsPayload now requires nullable max_width_mm/max_depth_mm. C2 specifies min/max consistency and orientation behavior; examples include fields. | Resolved in specification |
| BA-02 Requirement/plot consistency | C1 requires exact canonical plot equality, adjacency equality and candidate/relational requirements-ID agreement. New plot choices require confirmed requirement versions. | Resolved in specification |
| BA-03 Stale repair | C1/C7 require candidate.base_revision_id to equal locked current head independently of the submitted expected head; repair requirements/locks are preserved. | Resolved in specification |
| BA-04 Credential-safe idempotency | C1 uses keyed HMAC-SHA256 with independent REQUEST_HASH_SECRET and forbids fast unkeyed credential/body hashes. Authorization precedes receipt replay; replay precedes head/version checks. Registration replay additionally verifies password using Argon2id. | Resolved in specification |
| BA-05 History discovery | E44 provides owner-scoped revision result discovery with required kind enum and pagination. E45 supplies exact historical compliance report retrieval. Existing get/download paths complete the result links. | Resolved in API design |
| BA-06 Candidate provenance | Candidate DTO requires provider_version/validator_version; SQL includes validator provenance. C7 restricts ordinary edit provenance and defines truthful candidate/repair assignment/lineage. | Resolved in specification |
| BA-07 Invented extraction | E43 example now returns unknown dimension/area bounds as null and lists unresolved geometric-bound fields; original brief remains intact. | Resolved in example/contract |
| BA-08 Scene units | Scene now has units=mm and render_units=m; C5 explicitly requires one conversion. | Resolved in schema/example/prose |
| BA-09 Retrieval contract | C7 defines exact plot/type filters, bounded room mapping search, shared validation, no scaling/rotation, deterministic ranking, provenance and no-compatible-layout behavior. | Resolved in design |
| BA-10 Rule definitions | RulePack.rules now references exact RuleDefinition DTOs with typed predicate variants, applicability/source/exception fields. C7 defines unknown/not-applicable and import behavior without inventing legal thresholds. | Resolved in design |
| BA-11 House-aware repair | C7 specifies a precise two-room fixed-exterior/movable-partition subset, coherent room/wall/opening updates, bounds/locks/door checks and deterministic objective. T47/T48 deliver it; general multi-room remodelling remains an honest limitation. | Resolved through explicit bounded continuation |
| BA-12 Containment fixture | FX-03 now moves r1 north 1000 mm, outside its plot but inside Point's global nonnegative bounds. | Resolved |
| BA-13 Error declarations | Every idempotent operation now declares 409; shared deadline/response conventions remain explicit. | Resolved in contract |
| BA-14 Ticket/date mapping | E01→T03, E36→T34, E37/E38→T36, E41/E42→T44; FR-F2-04 distinguishes W12 canvas from FYP-II calibrated trace. | Resolved |
| BA-15 Runtime deletion privileges | SQL comments now allow runtime deletion of owned project roots with child cascade while forbidding direct immutable child updates/deletes; maintenance account purge remains separate. | Resolved in privilege design |

One correction-verification finding was raised: T48 tested E29/E31/E32 without transitive prerequisites for measurements, IFC and quantities. The regenerated ticket now explicitly depends on T47, T16, T21 and T25, closing that gap. The optional IFC carryover must therefore be implemented before T48's IFC acceptance.

The additional refinements were incorporated in C7: named validation checks/aggregation, soft-versus-hard denominator semantics, common wall/void/slab derivation, specification-aware partial rate application, Decimal rounding, per-account cache/draft clearing and frozen-write database/artifact backup. These materially improve independent implementation readiness.

## Independently repeated static checks

- Parsed the regenerated OpenAPI, DTO, API-example and ticket JSON files.
- Executed the available OpenAPI validator against the complete OpenAPI 3.1 document: successful.
- Validated all 58 JSON request/response example instances against their referenced DTOs with JSON Schema Draft 2020-12 plus format checking: successful. Binary/multipart payloads were excluded from JSON instance validation as intended.
- Repeated idempotent-operation response check: no required 409 declarations missing.
- Traversed the entire 49-ticket prerequisite graph: acyclic, all prerequisite IDs resolve and every estimate is between 0.5 and 2 focused days.
- Inspected E44/E45 parameter schemas, Candidate/Scene/RuleDefinition/Repair shapes, requirement maxima and the updated SQL provenance/privilege definitions.

The parent reported separate SQL parsing and static traceability checks. This independent verification did not apply PostgreSQL DDL, execute migrations or run application behavior. Schema validation demonstrates contract/example consistency; it does not establish geometric correctness or runtime package compatibility.

## Final review conclusion

**Review B and correction verification performed. No unresolved blocking architecture or contract finding identified in this reviewed planning baseline.** The blueprint is ready to be treated as a reviewed implementation plan, with the explicitly declared bounded feature subsets and unresolved external dependencies preserved.

This is not blanket approval of an application or an institutional acceptance decision. The proposed 40% rubric remains subject to university/supervisor approval; baseline earned functional credit remains zero. Data permissions, jurisdiction/category applicability, qualified reviewer access, actual rates, GPU/runtime compatibility, measured results and actual test outcomes remain future evidence requirements. W11 geometry effort and the W13 advanced gates retain execution risk. Preserve W14 testing/defect capacity and move missed optional slices intact rather than presenting mocks as completed features. An earlier small W12 compute feasibility probe would reduce model risk, but no AI training is needed for the midterm.

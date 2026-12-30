# Validation log

Baseline: 25 October 2026. Reviews evaluate the planning specification, not working application behavior. All proposed application acceptance tests remain Not run. No institutional or professional building-design approval is implied.

## Review A Codex critical review executed

| Issue | Severity | Resolution | Status |
| --- | --- | --- | --- |
| A01 Arbitrary phases would miss midterm UI/auth/profile/CRUD/database | High | W7 T01–T07 forms one real connected baseline; W8–9 demo requires steps 1–8; all AI/geometry extensions gated. | Resolved in plan |
| A02 Broad FYP-I feature chart exceeds realistic W13 parallel capacity | High | Core target prioritized; admit at most two 2-day slices in W13, protect W14 testing; incomplete slices remain planned with FYP-II carryover. | Resolved in plan; execution risk remains |
| A03 Ambiguous ownership/revision pointers could link other projects | High | Composite FKs for heads/parents/candidates/reports plus owner/nested-ID queries; service is sole head writer. | Resolved in schema/design |
| A04 Room/wall/measurement duplication could contradict IFC/costs | High | Clear room polygons, wall axes and opening offsets; derived union material/voids; canonical saved snapshot and module preconditions. | Resolved in contract; implementation tests pending |
| A05 Scene unit field could imply double conversion | High | Scene now explicitly carries units=mm and render_units=m; one Three.js boundary conversion. | Resolved; schema/example alignment checked |
| A06 Successful retries could duplicate revisions/artifacts | Medium | POST idempotency receipts, advisory transaction lock, head CAS and fresh authorization before replay. No automatic unsafe retries. | Resolved in design |
| A07 40% could be asserted from feature counts or mocks | High | Proposed 100-point tested-bundle rubric, conservative 58-point target, baseline earned=0; university approval pending; no mock/retrieval-as-AI credit. | Resolved in plan; approval TBD |
| A08 SRS/use-case example could import unrelated actors/email flow | Medium | BuildGen-only actors and explicit account postconditions; template section hierarchy preserved. | Resolved |
| A09 Model/license/reviewer/results could be falsely assumed | High | Rights/compute/applicability/rates/sample targets tracked as TBD and gated; fixtures authored and labelled. | Resolved in plan |
| A10 SDS/test documents might be omitted behind implementation | High | T09 formal tests, T17 W11 SDS draft, T22 W12 completion and T27 results; traceability includes academic evidence. | Resolved in schedule |

Review A covered schedule, midterm, architecture, schema, endpoint coverage, dependencies, frontend consumption, scope, ticket DoD, completion strategy and SRS/SDS alignment. Static contract audit results are recorded below after execution. Runtime package compatibility, database migration execution and real feature tests are future implementation work.

## Review B Backend Architect

Independent review requested using installed `C:/Users/masho/.codex/agents/engineering-backend-architect.toml` and the Backend Architect role. The exact filename `BACKEND-ARCHITECT.toml` was not found; the installed file’s name and role match the requested specialist. Full sources, architecture, schema, APIs and sequence were supplied by path. Review status: executed and correction verification completed. All BA-01–15 findings and the T48 dependency follow-up were resolved in the specification. No blocking planning-contract finding remained in final verification. This is not runtime or institutional approval.


| Issue | Severity | Correction | Review status |
| --- | --- | --- | --- |
| BA-01 | High | Added nullable maximum width/depth and bound semantics across schemas/examples/SRS. | Verified resolved by independent reviewer |
| BA-02 | High | Enforced geometry plot/requirements equality and immutable confirmed changes. | Verified resolved by independent reviewer |
| BA-03 | High | Repair base=head, same base requirements/locks, independent of client expected head. | Verified resolved by independent reviewer |
| BA-04 | High | Keyed HMAC receipt hashes; replay after authorization before head comparison. | Verified resolved by independent reviewer |
| BA-05 | High | E44 paginated revision result discovery and E45 compliance history read. | Verified resolved by independent reviewer |
| BA-06 | High | Candidate provider/validator versions and truthful server-assigned provenance. | Verified resolved by independent reviewer |
| BA-07 | High | Brief interpretation unknown bounds are null and unresolved. | Verified resolved by independent reviewer |
| BA-08 | Medium | Scene units=mm and render_units=m. | Verified resolved by independent reviewer |
| BA-09 | Medium | C7 exact retrieval filters/mapping/ranking/search cap/no-match semantics. | Verified resolved by independent reviewer |
| BA-10 | Medium | Typed RuleDefinition vocabulary/applicability/exceptions; no legal values invented. | Verified resolved by independent reviewer |
| BA-11 | Medium | C7 bounded house partition repair plus T47/T48 and full before/after diffs. | Verified resolved by independent reviewer |
| BA-12 | Medium | FX-03 moves north within schema bounds to test containment. | Verified resolved by independent reviewer |
| BA-13 | Medium | Universal idempotent POST409; schema/example validation. | Verified resolved by independent reviewer |
| BA-14 | Medium | Final API/ticket/feature target mappings regenerated. | Verified resolved by independent reviewer |
| BA-15 | Medium | Runtime owner-checked project deletion cascades; no maintenance credential in API. | Verified resolved by independent reviewer |
| BA-F01 | Medium | T48 explicitly depends on T16/T21/T25 for downstream acceptance tests. | Verified resolved by independent reviewer |

## Static specification checks executed

- openapi_validation: pass.
- geometry_schema_example: pass.
- dto_examples: pass.
- sql_parse_statements: 43.
- ticket_count: 49.
- ticket_dag: pass.
- functional_requirements: 52.
- trace_coverage: pass.
- operation_count: 45.
- runtime_application_tests: not run; planning only.

The independent reviewer also validated all 58 non-binary JSON request/response examples, OpenAPI, all idempotent POST 409 declarations and the ticket DAG. PostgreSQL parsing is not migration execution. No application code was implemented, no application tests were run and no completed milestone or supervisor approval is claimed.

Residual dependencies: university Week 4 date clarification; W4–6 submission evidence; completion-rubric acceptance; jurisdiction/category/reviewer; exact-release data rights; reviewed rates; GPU/package compatibility; actual tests and signatures. See A Appendix C.

## Release packaging check 26 October 2026

Planning baseline dated 25 October; release packaged on 26 October 2026, Asia/Karachi. The editable SRS was rendered through native Microsoft Word after the packaged renderer reported missing LibreOffice. All 35 final pages were visually inspected; inherited duplicate numbering, table widths, split rows and diagram raster labels were corrected. HTML documents were checked in a local browser for loaded diagrams and horizontal overflow. The complete ticket graph and all document diagrams render as SVG. These are artifact-quality checks only.

# BuildGen planned acceptance tests

All results: Not run. Each test must record build commit, database migration, fixture version, date, observed result and evidence. A written test is not a passed test.

| Test ID | Requirement ID | Expected assertion |
| --- | --- | --- |
| AT-BASE-01 | FR-BASE-01 | Register valid account; duplicate normalized email returns 409; invalid/missing fields return 422; only one account/profile is stored. |
| AT-BASE-02 | FR-BASE-02 | Log in, reload, restore E03, log out, then E03 returns 401; expired and tampered cookies fail. |
| AT-BASE-03 | FR-BASE-03 | Update both profile fields, reload and query database; a second account cannot change the first profile. |
| AT-BASE-04 | FR-BASE-04 | Create two projects, list/open/rename/delete one; refresh verifies persistence and deletion; cancel deletion leaves it intact. |
| AT-BASE-05 | FR-BASE-05 | Use another account’s project/plan/revision/artifact IDs in all owned endpoints; each returns 404 and makes no write. |
| AT-BASE-06 | FR-BASE-06 | Restart API against the same PostgreSQL database; saved values remain; disconnect DB and verify visible error with no success banner. |
| AT-F1-01 | FR-F1-01 | Interpret a brief with an ambiguous dimension; original text remains and unresolved field blocks confirmation until corrected. |
| AT-F1-02 | FR-F1-02 | Request retrieval fixture and, only if provider available, prompted output; each displays truthful distinct mode/source metadata. |
| AT-F1-03 | FR-F1-03 | Feed FX-08; unknown IDs/off-grid fields cannot be adopted; FX-02 shows overlap failure before adoption. |
| AT-F1-04 | FR-F1-04 | Adopt valid candidate with current head; new revision exists and old revision JSON/hash is unchanged. |
| AT-F1-05 | FR-F1-05 | Disable model/force deadline; UI shows unavailable/timeout and offers explicit retrieval action without claiming AI output. |
| AT-F2-01 | FR-F2-01 | Submit two room instances and plot ring; reload exact values; rectangular UI input maps to the one stored polygon. |
| AT-F2-02 | FR-F2-02 | Submit min area greater than max, duplicate IDs, unknown adjacency and storeys=2; all return 422 without new version. |
| AT-F2-03 | FR-F2-03 | Save changed requirements twice; versions 1/2 persist; older candidate still references version 1. |
| AT-F2-04 | FR-F2-04 | Create room geometry through canvas; trace an image using two points and known distance; missing calibration prevents measured import. |
| AT-F3-01 | FR-F3-01 | FX-01 passes core geometry checks; FX-02 overlap, FX-03 containment and bow-tie ring report exact failed elements. |
| AT-F3-02 | FR-F3-02 | FX-05 fails connectivity/door adjacency; changed count/type/bounds produce distinct failed checks. |
| AT-F3-03 | FR-F3-03 | Every check includes status/reason/evidence; missing walls yield unknown wall checks; report revision/version is exact. |
| AT-F3-04 | FR-F3-04 | Without verified local pack, generic geometry report contains no local-law compliance pass. |
| AT-F4-01 | FR-F4-01 | FX-09 yields a 10 mm-grid translation within requested displacement; dimensions and hard containment/nonoverlap remain satisfied. |
| AT-F4-02 | FR-F4-02 | Repair preview lists dx/dy for every moved room and both validation snapshots; cancel makes no head change. |
| AT-F4-03 | FR-F4-03 | Exercise encoded infeasible instance, forced timeout and FX-07; outcomes remain distinct and original JSON unchanged. |
| AT-F4-04 | FR-F4-04 | Create a newer head before repair adoption; E24 returns 409 and retains proposal for inspection. |
| AT-F5-01 | FR-F5-01 | Load FX-01; select each element; pan/zoom without changing coordinates; labels and openings align. |
| AT-F5-02 | FR-F5-02 | Move/resize a rectangle by one grid step; stable IDs retained; edit wall/opening with invalid offset rejected. |
| AT-F5-03 | FR-F5-03 | Move twice, undo twice, redo twice; compare exact draft JSON; unsaved indicator stays until successful save. |
| AT-F5-04 | FR-F5-04 | Save FX-02 as needs-correction revision; stale FX-04 save fails 409 and retains draft; export is blocked. |
| AT-F5-05 | FR-F5-05 | Load revision 1 after revision 2; view stays historical; copy-save creates revision 3 parented to current revision 2. |
| AT-F6-01 | FR-F6-01 | Render FX-01 with two spaces, wall union, slab and cut doors; orbit/zoom changes camera only. |
| AT-F6-02 | FR-F6-02 | Save a moved room/wall fixture; selected saved revision ID/hash changes together in 2D/3D; draft preview is visibly labelled. |
| AT-F6-03 | FR-F6-03 | Render self-intersection fixture; show unsupported error and retain last view labelled with its old revision. |
| AT-F7-01 | FR-F7-01 | FX-01 measures 80 m2 plot, 34.96/36.48 m2 rooms, 24.4/24.8 m perimeters and 4600x7600/4800x7600 mm dimensions. |
| AT-F7-02 | FR-F7-02 | Resize draft then save; provisional value changes immediately and saved E29 matches hand calculation. |
| AT-F7-03 | FR-F7-03 | Use an L-shaped room; area/perimeter appear, width/depth are null with not_rectangular label. |
| AT-F8-01 | FR-F8-01 | Unverified/mismatched pack cannot execute legal rules; verified fixture pack carries source/applicability/review evidence. |
| AT-F8-02 | FR-F8-02 | Run passing/failing/missing-input/not-applicable cases; statuses and evidence match authored pack test cases. |
| AT-F8-03 | FR-F8-03 | Compliance screen/report always includes concept-design/no-permit disclaimer and pack/revision identities. |
| AT-F9-01 | FR-F9-01 | Export FX-01; re-open IFC4 and assert project/site/building/storey, two spaces, walls, slab and openings/void relationships. |
| AT-F9-02 | FR-F9-02 | Re-import known dimensions within 1 mm/areas within 0.01 m2; revision ID/hash appears in custom properties. |
| AT-F9-03 | FR-F9-03 | Owner downloads exact stored checksum; foreign user receives 404; missing bytes returns 503. |
| AT-F9-04 | FR-F9-04 | Unsupported/self-intersecting input returns 422 and no success artifact; limitations accompany valid output. |
| AT-F10-01 | FR-F10-01 | Ask for 2–3 alternatives; returned IDs are unique; failures to produce distinct layouts remain visible. |
| AT-F10-02 | FR-F10-02 | Compare authored candidates; validity/area error/adjacency are calculated by same validator; unavailable metrics remain null. |
| AT-F10-03 | FR-F10-03 | Adopt second candidate with CAS; other candidates/comparison persist and new revision source identifies chosen candidate. |
| AT-QTY-01 | FR-QTY-01 | FX-01 floor finish=71.44 m2; wall volume uses union footprint minus union opening voids; compare a hand-calculated isolated wall case. |
| AT-QTY-02 | FR-QTY-02 | Apply reviewed fixture rate set with explicit source/date/unit/specification; report snapshots exact version/rate, rejecting unit mismatch. |
| AT-QTY-03 | FR-QTY-03 | Use no rates: all selected quantities remain visible, amounts null, unpriced list present and partial total=0.00 PKR. |
| AT-QTY-04 | FR-QTY-04 | Save revised geometry and create new report; old report quantities/rates remain byte-for-byte unchanged. |
| AT-REV-01 | FR-REV-01 | Save two revisions; UUIDs differ, parent/version/source/creator/time resolve correctly and cannot be supplied by caller. |
| AT-REV-02 | FR-REV-02 | Inspect each report/artifact/scene after edit; all expose consumed revision ID and correct producer version/hash where defined. |
| AT-REV-03 | FR-REV-03 | Delay old E29/E30 response until after selecting new revision; UI does not replace new panel with stale results. |
| AT-REV-04 | FR-REV-04 | Generate/repair then cancel; head remains same; only explicit Adopt changes it. |

## Nonfunctional verification

| Requirement | Expected verification |
| --- | --- |
| NFR-P-01 | Force each deadline and assert no head change. |
| NFR-P-02 | Record browser/API timings and hardware; set any user-facing latency target after W10 measurements, not by invented benchmark. |
| NFR-P-03 | Exceed each C1 limit and verify bounded rejection; valid boundary fixtures accepted. |
| NFR-SAF-01 | Inspect screens and exported metadata/report labels. |
| NFR-SAF-02 | FX-05/FX-06 show explicit unknown/failure/unpriced states. |
| NFR-SEC-01 | Second-account negative tests on each owned operation. |
| NFR-SEC-02 | Inspect DB and cookie flags; credential/token fields absent from logs. |
| NFR-SEC-03 | Cross-origin/missing-token requests fail without writes; limiter returns 429. |
| NFR-SEC-04 | Path traversal, malicious names, oversized image and injected text fixtures cannot change permissions or execute. |
| NFR-QUA-01 | Hash old snapshots before/after edit/repair/export. |
| NFR-QUA-02 | Run on empty test database and record commands/versions/results. |
| NFR-QUA-03 | Contract-negative tests and browser conflict test. |
| NFR-QUA-04 | AT-F7-01 and AT-F9-02 evidence. |
| NFR-QUA-05 | Keyboard-only register/login/profile/project flow. |
| NFR-BR-01 | AT-REV-04 and service boundary tests. |
| NFR-BR-02 | Draft/unverified fixtures remain unknown or rejected for pricing. |
| NFR-OTH-01 | Audit manifest shows exact release/rights evidence before any ingestion/training. |
| NFR-OTH-02 | Inspect evaluation register and results protocol. |
| NFR-OTH-03 | Manifest grouping and duplicate-report audit. |
| NFR-OTH-04 | Restore to isolated database and verify known revision/artifact checksum. |

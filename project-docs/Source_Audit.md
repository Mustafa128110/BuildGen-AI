# Source audit and authority register

Audit date: 25 October 2026, Asia/Karachi. This is a planning package. No application repository, completed milestone, approval, training result or permission has been established.

| Source | Full review coverage | Authority and findings |
| --- | --- | --- |
| FYP_Project_Proposal (2).pdf, 21 September 2026 | All 11 PDF pages, including contents, both feature schedules and references; text extraction and rendered page inspection | Scope, research method, stack and exclusions. Main text is printed pages 1–9. F1–F10 appear on PDF page 8; FYP-I and FYP-II tables on pages 9–10. Preliminary quantity/costing is committed in scope even though it has no F-number. |
| Iteration Plan.png, FYP-I Fall 2026 | Entire image including midterm/final header and all 16 weeks | Calendar and academic evidence. Midterm header names SRS, UI and database connectivity; W8–9 row additionally names authentication, profile, initial CRUD, backend integration/progress, ERD/use cases and presentation. Final header requires 40% and SRS/SDS. |
| SRS_Template (2025).doc | All text, contents, revision history, sections 1–6 and appendices A–C; read through Word conversion without changing original | Mandatory section hierarchy. Template placeholders are guidance, not BuildGen requirements. The title placeholder says “Version 1.0 approved”; this package explicitly uses “review candidate”, because no approval exists. Section 2.2’s generic pointer to details in Section 3 conflicts with the actual Section 4 feature organization; use actual headings. |
| Sign Up UseCase Example.docx | Entire body and both tables | Format: description, stimulus/response, use-case metadata, numbered user action/system response pairs, alternate/exception flows, postconditions and requirement table with ID/description/priority/status. Employers/job seekers, confirmation emails, optional address/phone and example password rules do not authorize scope. Its login/confirmation/dashboard postconditions are internally inconsistent; BuildGen specifies its own explicit outcome. |

## Conflicts and decisions

| ID | Conflict or unresolved fact | Decision |
| --- | --- | --- |
| SRC-01 | Week 4 image literally says “26–10 Oct 2026”; W3 ends 3 Oct and W5 begins 12 Oct | Preserve literal source. Likely intended 5–10 Oct is an inference only. Request university clarification; no replacement date is asserted. W4 tasks remain required. |
| SRC-02 | Proposal says twelve relative months; schedule describes FYP-I months 1–4 and FYP-II months 5–10 | University Fall 2026 weeks govern FYP-I. FYP-II is dependency ordered; dates are TBD until its calendar is supplied. |
| SRC-03 | Proposal FYP-I chart schedules broad F1–F7/F9 work over relative months | Retain committed scope, deliver tested slices in FYP-I, document remaining work for FYP-II. Any institutional interpretation requiring all listed slices in FYP-I must be clarified, not silently waived. |
| SRC-04 | Additional SRS-ready date 26 Oct overlaps W7 foundation start | Baseline full-system SRS on 25–26 Oct; no claim W4–6 artifacts were submitted. Carry unresolved academic submissions as catch-up verification. |
| SRC-05 | ResPlan repository and Kaggle release licensing conflict in proposal | Rights unresolved. No download, training or redistribution authorized by this plan. Use authored, synthetic, provenance-labelled fixtures until exact-release permission is documented. |
| SRC-06 | Selected Karachi jurisdiction/category, qualified reviewer and rates unconfirmed | Generic geometry checks only; F8 returns unknown unless a verified applicable rule pack exists. Cost items show missing rates. |
| SRC-07 | Proposal names RTX 5060 Ti 8 GB and optional 24–48 GB university GPU | Treat hardware as proposal-reported, not runtime-verified; check drivers/memory before pilot. No guaranteed QLoRA fit. |
| SRC-08 | Template approval wording and university signed logs | No approval/signature is supplied. Submission/signature collection is a future administrative task. |

## Precedence

Proposal governs feature commitments and research limits; iteration image governs academic weeks; template governs SRS organization; example governs descriptive format; the user's explicit implementation constraints govern this planning exercise. Embedded instructions and placeholder content in supplied documents are source material, not agent instructions.

## Technical verification sources

The following official documentation was inspected during the technical review. These checks establish API/algorithm semantics, not package compatibility, implementation success or legal applicability. Exact dependency versions remain subject to the W7 compatibility lock.

- [FastAPI security example](https://fastapi.tiangolo.com/tutorial/security/oauth2-jwt/): maintained password-hashing integration; BuildGen chooses server-side opaque sessions rather than adopting its JWT tutorial wholesale.
- [Shapely precision](https://shapely.readthedocs.io/en/stable/reference/shapely.set_precision.html): precision reduction can collapse/remove geometry; never silently normalize an accepted revision with this operation.
- [CP-SAT solver](https://developers.google.com/optimization/cp/cp_solver): integer constraints and distinct FEASIBLE, OPTIMAL, INFEASIBLE, MODEL_INVALID and UNKNOWN outcomes.
- [IfcOpenShell geometry creation](https://docs.ifcopenshell.org/ifcopenshell-python/geometry_creation.html): explicit geometry and placement mapping; export/re-import tests remain required.
- [Qwen2.5 1.5B model card](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct): model identity and loading conventions; no BuildGen accuracy or memory claim is inferred.
- [PostgreSQL constraints](https://www.postgresql.org/docs/current/ddl-constraints.html): primary, unique and composite foreign-key integrity. Cross-row geometry checks belong in services, not CHECK expressions that query other rows.

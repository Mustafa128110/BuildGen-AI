# Class diagram · Authentication and plan contracts

**Status** · Implemented types and services, grouped by responsibility.

**Print:** A4 landscape.

## Authentication package

| Type | Responsibility |
| --- | --- |
| `Settings` | Browser-facing origin, secure-cookie setting and database-enabled flag. |
| `Credentials` | Validated username or email identifier, password and remember preference. |
| `Registration` | Normalized username and email, validated password, display name and organization. |
| `JsonRequestError` | Carries the status and message for an invalid JSON request. Auth and plan routes reuse the underlying reader. |
| `AuthService` | Registers accounts, verifies credentials, issues and revokes sessions, and resolves the current user. |
| `AttemptLimitReached` | Signals that sign-in or registration exhausted its allowed attempts. |
| `AuthValidationError` and `DuplicateAccount` | Carry field details for readable client errors. |

FastAPI creates `AuthService` when PostgreSQL is configured and converts the error types to responses. `AuthService` accepts the separate registration and sign-in types and calls the auth-store module for persistence. The store is a module with functions. Omit example secret values.

## Plan contracts package

| Type | Responsibility |
| --- | --- |
| `ContractModel` | Pydantic base for the plan/request contracts. Unknown fields are rejected. |
| `PlanGeometry` | Version and millimetre units, one plot ring, zero or more rooms, walls and openings. Owns snapshot-level ID and reference validation. |
| `Room`, `Wall`, `Opening` | Room has a polygon and type. Wall is a directed segment with thickness and height. Opening references exactly one wall by ID, with relative offset and dimensions. |
| `BriefFields` | Brief name, optional notes, and plot width and depth in whole mm. |
| `LegacyBrief` | Original brief fields plus repeated required room types. Absence of a schema version identifies the legacy format. |
| `StructuredBrief` | Schema 1. Owns one to 100 room requirements and optional pair relationships. |
| `RoomRequirement` | Stable brief-local ID, supported type, and optional inclusive width, depth and area endpoints in integer mm or mm². |
| `Relationship` | Two distinct existing room IDs in canonical pair order, kind and strength. One relationship per unordered pair. |
| `ConfirmStructuredBrief` | Structured fields with a project-scoped retry UUID for this confirmation operation. |
| `SaveRevision` | Optional expected base ID, required confirmed brief ID, and one `PlanGeometry` snapshot. |
| `StaleRevision` | Store exception carrying the current head ID for the HTTP conflict response. |

Show `Room`, `Wall`, `Opening`, `PlanGeometry`, `NamedResource` and `SaveRevision` deriving from `ContractModel`, and `BriefFields` deriving from `NamedResource`. `LegacyBrief` and `StructuredBrief` derive from `BriefFields`. `ConfirmStructuredBrief` derives from `StructuredBrief`. A confirmed version wraps its payload with a PostgreSQL ID and timestamp. A saved revision refers to one confirmed version from the same project. Show room requirements separately from geometry rooms. Show the plan router depending on `AuthService` for account lookup and on the revision-store module for persistence.

## Evidence

[Auth service](../../../backend/buildgen_api/auth.py) · [Auth inputs](../../../backend/buildgen_api/validation.py) · [Geometry classes](../../../backend/buildgen_api/plan_geometry.py) · [Brief inputs](../../../backend/buildgen_api/brief_contracts.py) · [Revision inputs](../../../backend/buildgen_api/revision_contracts.py) · [Revision router](../../../backend/buildgen_api/revision_routes.py) · [Revision store](../../../backend/buildgen_api/revision_store.py)

## F01 contracts

`GenerateCandidate` carries the exact `briefVersionId`, original `baseRevisionId` and scoped `requestId`. `RectangleOutput` contains version 1 rectangular zones keyed by exact brief-local room references. The provider returns text and method metadata to the adapter.

`Candidate` holds immutable geometry, source method and provenance, room mapping and scoped check evidence. The read representation includes the current head independently of the original base. `ReviewCopy` and `AdoptedCopy` carry editable geometry, with the adopted copy also carrying the expressly reviewed save base. `SaveRevision` has an optional `candidateId` under the same plan, project and brief.

[Candidate contracts](../../../frontend/src/features/plan-revisions/generation/contracts.ts) · [Rectangle adapter](../../../backend/buildgen_api/generation_geometry.py) · [F01 evidence](../../features/F01-generation.md)

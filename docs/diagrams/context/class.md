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
| `NamedResource` and `ConfirmBrief` | Confirmation adds plot dimensions, notes and required room types to the named resource input. |
| `SaveRevision` | Optional expected base ID, required confirmed brief ID, and one `PlanGeometry` snapshot. |
| `StaleRevision` | Store exception carrying the current head ID for the HTTP conflict response. |

Show `Room`, `Wall`, `Opening`, `PlanGeometry`, `NamedResource` and `SaveRevision` deriving from `ContractModel`, and `ConfirmBrief` deriving from `NamedResource`. Show the plan router depending on `AuthService` for account lookup and on the revision-store module for persistence.

## Evidence

[Auth service](../../../backend/buildgen_api/auth.py) · [Auth inputs](../../../backend/buildgen_api/validation.py) · [Geometry classes](../../../backend/buildgen_api/plan_geometry.py) · [Revision inputs](../../../backend/buildgen_api/revision_contracts.py) · [Revision router](../../../backend/buildgen_api/revision_routes.py) · [Revision store](../../../backend/buildgen_api/revision_store.py)

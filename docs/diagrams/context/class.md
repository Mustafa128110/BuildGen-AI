# Class diagram · Authentication types and service

**Status** · Implemented password authentication.  
**Print:** A4 portrait.

| Type | Responsibility |
| --- | --- |
| `Settings` | Browser-facing origin, secure-cookie setting and database-enabled flag. |
| `Credentials` | Validated username or email identifier, password and remember preference. |
| `Registration` | Normalized username and email, validated password, display name and organization. |
| `AuthRequestError` | Carries the status and message for an invalid auth request. |
| `AuthService` | Registers accounts, verifies credentials, issues and revokes sessions, and resolves the current user. |
| `AttemptLimitReached` | Signals that sign-in or registration exhausted its allowed attempts. |
| `AuthValidationError` and `DuplicateAccount` | Carry field details for readable client errors. |

FastAPI creates `AuthService` when PostgreSQL is configured and converts the error types to responses. `AuthService` accepts the separate registration and sign-in types and calls the auth-store module for persistence. The store is a module with functions. Omit example secret values.

## Evidence

[Configuration](../../../backend/buildgen_api/config.py) · [Input types](../../../backend/buildgen_api/validation.py) · [FastAPI routes](../../../backend/buildgen_api/api.py) · [Auth service](../../../backend/buildgen_api/auth.py)

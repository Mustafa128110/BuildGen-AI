# Authentication

The React sign-in and registration screens use six-digit codes sent through Supabase. A session starts after the backend verifies the code with Supabase. The password registration and sign-in APIs and the email confirmation link also remain available.

Member pages require a provider-verified, email-confirmed, non-anonymous account. The frontend web server validates document requests through the backend session endpoint. React checks the session again before rendering a member view and rechecks on focus, restored pages and cross-tab sign-out. The requested path and query string are preserved when the user is sent to sign in.

## Supabase configuration

- Copy `backend/.env.example` to `backend/.env.local` and enter the project URL and public anon or publishable key. Existing `NEXT_PUBLIC_SUPABASE_URL` and `NEXT_PUBLIC_SUPABASE_ANON_KEY` names are accepted by the backend for compatibility. Use a public key for this workflow.
- Set `APP_ORIGIN` to the public frontend origin. The local default is `http://localhost:3000`. Use that same origin as Supabase's Site URL and allow its `/sign-in` URL for email redirects.
- Configure the Supabase Email provider and the email template used for the six-digit code. Use the Supabase token variable in that template.
- For password signup with email confirmation, use the following **Confirm signup** template.

  ```html
  <h2>Confirm your BuildGen account</h2>
  <p><a href="{{ .SiteURL }}/auth/confirm?token_hash={{ .TokenHash }}&amp;type=email">Confirm email</a></p>
  <p>After confirming, return to BuildGen and sign in.</p>
  ```

`/auth/confirm` verifies the link and redirects to sign-in. It preserves existing sessions. Provider and email delivery settings are verified with the real Supabase project separately from local tests.

## Sessions

The backend requires same-origin JSON for authentication writes and limits their request bodies to 8 KiB. Browser session cookies are HttpOnly, SameSite=Lax and Secure in production. **Keep me signed in** allows up to 30 days of cookie persistence, subject to the provider's policy.

The backend verifies provider identities and refreshes expired sessions. Temporary provider failures deny access and preserve recoverable cookies. The authentication response exposes a password-free user view. The React app removes the previous local-storage identity cache on startup.

The integration and browser suites use a local test provider. See the [test guide](../tests/README.md) for commands.

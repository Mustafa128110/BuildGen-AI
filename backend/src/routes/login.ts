import { readAuthBody, authJson } from "../auth/http.ts";
import { clearSessionCookies, setSessionCookies, signIn } from "../auth/server.ts";
import { validateCredentials } from "../auth/validation.ts";

export async function POST(request: Request) {
  const body = await readAuthBody(request);
  if (body.error) return body.error;
  const input = validateCredentials(body.data);
  if (!input.ok) return authJson({ success: false, error: input.error }, 400);
  const result = await signIn(input.value);
  if (!result.ok) {
    const response = authJson({ success: false, error: result.error }, result.status);
    if (result.status === 401) clearSessionCookies(response);
    return response;
  }
  const response = authJson({ success: true, user: result.value.user });
  setSessionCookies(response, result.value.session, input.value.remember);
  return response;
}

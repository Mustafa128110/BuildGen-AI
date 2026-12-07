import { readAuthBody, authJson } from "../auth/http.ts";
import { clearSessionCookies, registerAccount } from "../auth/server.ts";
import { validateRegistration } from "../auth/validation.ts";

export async function POST(request: Request) {
  const body = await readAuthBody(request);
  if (body.error) return body.error;
  const input = validateRegistration(body.data);
  if (!input.ok) return authJson({ success: false, error: input.error }, 400);
  const result = await registerAccount(input.value, new URL(request.url).origin);
  if (!result.ok) return authJson({ success: false, error: result.error }, result.status);
  const response = authJson({ success: true, message: "Registration received. If email confirmation is required, confirm your email first. Then sign in with your password." }, 201);
  clearSessionCookies(response);
  return response;
}

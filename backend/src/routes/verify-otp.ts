import { readAuthBody, authJson } from "../auth/http.ts";
import { clearSessionCookies, setSessionCookies, verifyOtpCode } from "../auth/server.ts";

export async function POST(request: Request) {
  const body = await readAuthBody(request);
  if (body.error) return body.error;
  const input = body.data as { email?: unknown; token?: unknown; password?: unknown; isSignUp?: unknown; remember?: unknown } | null;
  if (typeof input?.email !== "string" || !input.email.trim() || typeof input.token !== "string" || !input.token.trim()) {
    return authJson({ success: false, error: "Email and verification token are required." }, 400);
  }
  const remember = input.remember === true;
  const result = await verifyOtpCode(input.email, input.token, {
    password: typeof input.password === "string" ? input.password : undefined,
    isSignUp: input.isSignUp === true,
  });
  if (!result.ok) {
    const response = authJson({ success: false, error: result.error }, result.status);
    if (result.status === 401) clearSessionCookies(response);
    return response;
  }
  const response = authJson({ success: true, user: result.value.user });
  setSessionCookies(response, result.value.session, remember);
  return response;
}

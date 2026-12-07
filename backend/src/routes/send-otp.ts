import { readAuthBody, authJson } from "../auth/http.ts";
import { sendOtp } from "../auth/server.ts";

export async function POST(request: Request) {
  const body = await readAuthBody(request);
  if (body.error) return body.error;
  const input = body.data as { email?: unknown; isSignUp?: unknown; fullName?: unknown; organization?: unknown } | null;
  if (typeof input?.email !== "string" || !input.email.trim()) {
    return authJson({ success: false, error: "Valid email is required." }, 400);
  }
  const result = await sendOtp(input.email, {
    isSignUp: input.isSignUp === true,
    fullName: typeof input.fullName === "string" ? input.fullName : undefined,
    organization: typeof input.organization === "string" ? input.organization : undefined,
  });
  if (!result.ok) {
    return authJson({ success: false, error: result.error }, result.status);
  }
  return authJson({ success: true, isRateLimited: result.value.isRateLimited });
}

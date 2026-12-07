import { authJson, readAuthBody } from "../auth/http.ts";
import { AUTH_COOKIES, readCookies, clearSessionCookies, signOut } from "../auth/server.ts";

export async function POST(request: Request) {
  const cookies = readCookies(request.headers.get("cookie"));
  const body = await readAuthBody(request);
  if (body.error) return body.error;
  await signOut(cookies.get(AUTH_COOKIES.access)?.value, cookies.get(AUTH_COOKIES.refresh)?.value);
  const response = authJson({ success: true });
  clearSessionCookies(response);
  return response;
}

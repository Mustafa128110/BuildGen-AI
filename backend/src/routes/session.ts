import { authJson, authUnavailable } from "../auth/http.ts";
import { AUTH_COOKIES, readCookies, clearSessionCookies, resolveSession, setSessionCookies, userView } from "../auth/server.ts";

export async function GET(request: Request) {
  const cookies = readCookies(request.headers.get("cookie"));
  const result = await resolveSession(cookies);
  if (result.unavailable) {
    const response = authUnavailable();
    if (result.session) setSessionCookies(response, result.session, cookies.get(AUTH_COOKIES.remember)?.value === "1");
    return response;
  }
  if (!result.user) {
    const response = authJson({ success: false, user: null }, 401);
    clearSessionCookies(response); return response;
  }
  try {
    const access = result.session?.access_token || cookies.get(AUTH_COOKIES.access)?.value || "";
    const response = request.method === "HEAD"
      ? authJson({ success: true })
      : authJson({ success: true, user: await userView(result.user, access) });
    if (result.session) setSessionCookies(response, result.session, cookies.get(AUTH_COOKIES.remember)?.value === "1");
    return response;
  } catch { return authUnavailable(); }
}

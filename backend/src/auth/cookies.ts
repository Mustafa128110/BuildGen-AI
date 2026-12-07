import type { Session } from "./provider.ts";

export const AUTH_COOKIES = { access: "buildgen_access", refresh: "buildgen_refresh", remember: "buildgen_remember" };
export type CookieReader = { get(name: string): { value: string } | undefined };

export function readCookies(header: string | null): CookieReader {
  const cookies = new Map<string, { value: string }>();
  for (const part of header?.split(";") ?? []) {
    const separator = part.indexOf("=");
    if (separator === -1) continue;
    const name = part.slice(0, separator).trim();
    if (cookies.has(name)) continue;
    try { cookies.set(name, { value: decodeURIComponent(part.slice(separator + 1).trim()) }); }
    catch { /* Ignore malformed cookie values. */ }
  }
  return cookies;
}

function setCookie(response: Response, name: string, value: string, maxAge?: number) {
  const secure = process.env.NODE_ENV === "production" ? "; Secure" : "";
  const expiry = maxAge === undefined ? "" : `; Max-Age=${maxAge}`;
  response.headers.append("Set-Cookie", `${name}=${encodeURIComponent(value)}; Path=/; HttpOnly; SameSite=Lax${secure}${expiry}`);
}

export function setSessionCookies(response: Response, session: Session, remember: boolean) {
  const maxAge = remember ? 60 * 60 * 24 * 30 : undefined;
  setCookie(response, AUTH_COOKIES.access, session.access_token, maxAge);
  setCookie(response, AUTH_COOKIES.refresh, session.refresh_token, maxAge);
  setCookie(response, AUTH_COOKIES.remember, remember ? "1" : "0", maxAge);
}

export function clearSessionCookies(response: Response) {
  for (const name of Object.values(AUTH_COOKIES)) setCookie(response, name, "", 0);
}

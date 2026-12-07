import { confirmEmail } from "../auth/server.ts";

export async function GET(request: Request) {
  const url = new URL("/sign-in", request.url);
  const { searchParams } = new URL(request.url);
  const confirmed = await confirmEmail(searchParams.get("token_hash"), searchParams.get("type"));
  url.searchParams.set(confirmed ? "confirmed" : "error", confirmed ? "1" : "confirmation");
  // GET links must neither issue a login session nor sign an existing user out.
  return new Response(null, { status: 303, headers: {
    Location: url.pathname + url.search,
    "Cache-Control": "private, no-store",
    "Referrer-Policy": "no-referrer",
  } });
}

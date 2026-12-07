import { createServer, type IncomingMessage } from "node:http";
import { Readable } from "node:stream";
import { authJson } from "./auth/http.ts";
import { GET as confirm } from "./routes/confirm.ts";
import { POST as login } from "./routes/login.ts";
import { POST as logout } from "./routes/logout.ts";
import { POST as register } from "./routes/register.ts";
import { POST as sendOtp } from "./routes/send-otp.ts";
import { GET as session } from "./routes/session.ts";
import { POST as verifyOtp } from "./routes/verify-otp.ts";

type Handler = (request: Request) => Promise<Response>;
const routes = new Map<string, Readonly<Record<string, Handler>>>([
  ["/api/auth/login", { POST: login }],
  ["/api/auth/logout", { POST: logout }],
  ["/api/auth/register", { POST: register }],
  ["/api/auth/send-otp", { POST: sendOtp }],
  ["/api/auth/session", { GET: session, HEAD: session }],
  ["/api/auth/verify-otp", { POST: verifyOtp }],
  ["/auth/confirm", { GET: confirm }],
]);

process.env.NODE_ENV ??= import.meta.url.endsWith(".ts") ? "development" : "production";
const appOrigin = new URL(process.env.APP_ORIGIN ?? "http://localhost:3000").origin;
const host = process.env.BACKEND_HOST ?? "127.0.0.1";
const port = Number(process.env.BACKEND_PORT ?? 4000);

async function handleRequest(incoming: IncomingMessage) {
  const url = new URL(appOrigin + incoming.url);
  const method = incoming.method ?? "GET";
  const handlers = routes.get(url.pathname);
  if (!handlers) return authJson({ success: false, error: "Route not found." }, 404);
  if (!Object.hasOwn(handlers, method)) {
    const response = authJson({ success: false, error: "Method not allowed." }, 405);
    response.headers.set("Allow", Object.keys(handlers).join(", "));
    return response;
  }
  const headers = new Headers();
  for (const [name, value] of Object.entries(incoming.headers)) {
    if (value !== undefined) headers.set(name, Array.isArray(value) ? value.join(", ") : value);
  }
  const init: RequestInit & { duplex?: "half" } = { method, headers };
  if (method !== "GET" && method !== "HEAD") {
    init.body = Readable.toWeb(incoming) as ReadableStream<Uint8Array>;
    init.duplex = "half";
  }
  return handlers[method](new Request(url, init));
}

createServer(async (incoming, outgoing) => {
  try {
    const response = await handleRequest(incoming);
    outgoing.statusCode = response.status;
    for (const [name, value] of response.headers) {
      if (name !== "set-cookie") outgoing.setHeader(name, value);
    }
    const cookies = response.headers.getSetCookie();
    if (cookies.length) outgoing.setHeader("Set-Cookie", cookies);
    outgoing.end(incoming.method === "HEAD" ? undefined : await response.text());
  } catch {
    if (!outgoing.headersSent) outgoing.writeHead(500, {
      "Content-Type": "application/json",
      "Cache-Control": "no-store",
    });
    outgoing.end(JSON.stringify({ success: false, error: "The request could not be completed." }));
  } finally {
    incoming.resume();
  }
}).listen(port, host, () => console.log(`BuildGen backend listening on http://${host}:${port}`));

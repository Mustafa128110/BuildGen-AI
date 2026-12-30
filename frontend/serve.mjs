import { readFile } from "node:fs/promises";
import { createServer, request as httpRequest } from "node:http";
import { request as httpsRequest } from "node:https";
import { fileURLToPath } from "node:url";
import express from "express";
import { isMemberPath, MEMBER_PATHS, PUBLIC_PATHS } from "./src/lib/feature-registry.ts";

const development = process.argv.includes("--dev");
const host = process.env.FRONTEND_HOST ?? "127.0.0.1";
const port = Number(process.env.FRONTEND_PORT ?? 3000);
const backend = new URL(process.env.BACKEND_URL ?? "http://127.0.0.1:4000");
const requestBackend = backend.protocol === "https:" ? httpsRequest : httpRequest;
const baseDirectory = new URL(development ? "./" : "./dist/", import.meta.url);
const readIndex = () => readFile(new URL("index.html", baseDirectory), "utf8");
const productionIndex = development ? null : await readIndex();
const app = express();
app.disable("x-powered-by");
const server = createServer(app);

app.use((request, response, next) => {
  if (request.path !== "/api" && !request.path.startsWith("/api/") && request.path !== "/auth/confirm") {
    return next();
  }
  const upstream = requestBackend(backend, {
    method: request.method,
    path: request.originalUrl,
    headers: { ...request.headers, host: backend.host },
  }, (result) => {
    response.writeHead(result.statusCode, result.headers);
    result.pipe(response);
    result.on("error", () => response.destroy());
  });
  upstream.on("error", () => {
    if (response.headersSent) return response.destroy();
    response.set("Cache-Control", "no-store").status(502).json({ success: false, error: "The BuildGen API is unavailable." });
  });
  upstream.setTimeout(request.path === "/api/v1/design-chat" ? 245_000 : 25_000, () => upstream.destroy());
  response.on("close", () => upstream.destroy());
  request.pipe(upstream);
});

let vite;
if (development) {
  const { createServer: createViteServer } = await import("vite");
  vite = await createViteServer({
    appType: "custom",
    server: { middlewareMode: true, hmr: { server } },
  });
  app.use(vite.middlewares);
} else {
  app.use(express.static(fileURLToPath(baseDirectory), { index: false }));
}

app.use(async (request, response, next) => {
  if (request.method !== "GET" && request.method !== "HEAD") return next();
  const path = request.path.replace(/\/+$/, "") || "/";
  if (isMemberPath(path)) {
    response.set("Cache-Control", "private, no-store");
    try {
      const session = await fetch(new URL("/api/auth/session", backend), {
        method: "HEAD",
        headers: { Cookie: request.headers.cookie ?? "" },
        signal: AbortSignal.timeout(25_000),
      });
      for (const cookie of session.headers.getSetCookie()) response.append("Set-Cookie", cookie);
      if (!session.ok) return response.redirect(307, `/sign-in?next=${encodeURIComponent(request.originalUrl)}`);
    } catch {
      return response.redirect(307, `/sign-in?next=${encodeURIComponent(request.originalUrl)}`);
    }
  }
  const status = MEMBER_PATHS.includes(path) || PUBLIC_PATHS.includes(path) ? 200 : 404;
  const html = vite ? await vite.transformIndexHtml(request.originalUrl, await readIndex()) : productionIndex;
  response.status(status).type("html").send(html);
});

server.listen(port, host, () => {
  const localHost = host === "127.0.0.1" ? "localhost" : host;
  console.log(`BuildGen frontend listening on http://${localHost}:${port}`);
});

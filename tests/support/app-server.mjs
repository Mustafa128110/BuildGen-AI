import assert from "node:assert/strict";
import { createServer } from "node:http";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { existsSync } from "node:fs";
import { setTimeout as delay } from "node:timers/promises";
import { backendDirectory, python } from "../../tooling/backend-python.mjs";

export async function freePort() {
  const server = createServer();
  await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
  const port = server.address().port;
  await new Promise((resolve) => server.close(resolve));
  return port;
}

async function startProcess(executable, directory, args, environment, readyUrl) {
  let logs = "";
  const child = spawn(executable, args, {
    cwd: directory,
    windowsHide: true, stdio: ["ignore", "pipe", "pipe"],
    env: { ...process.env, NODE_ENV: "production", ...environment },
  });
  let startupError;
  child.on("error", (error) => { startupError = error; });
  child.stdout.on("data", (v) => { logs += v; });
  child.stderr.on("data", (v) => { logs += v; });
  async function stop() {
    if (!child.pid || child.exitCode !== null || child.signalCode !== null) return;
    const done = once(child, "exit"); child.kill(); await done;
  }
  try {
    const deadline = Date.now() + 25000;
    while (true) {
      if (startupError) throw startupError;
      if (child.exitCode !== null) throw new Error(logs);
      try { await fetch(readyUrl); break; } catch { /* Wait for startup. */ }
      assert.ok(Date.now() < deadline, logs || "Application startup timed out");
      await delay(100);
    }
    return stop;
  } catch (error) { await stop(); throw error; }
}

export async function startFrontend(backendBase, port) {
  assert.ok(existsSync("frontend/dist/index.html"), "Run npm run build first");
  port ??= await freePort();
  const base = `http://127.0.0.1:${port}`;
  const stop = await startProcess(process.execPath, "frontend", ["serve.mjs"], {
    BACKEND_URL: backendBase, FRONTEND_HOST: "127.0.0.1", FRONTEND_PORT: String(port),
  }, base + "/sign-in");
  return { base, stop };
}

export async function startApp() {
  const port = await freePort(), base = `http://127.0.0.1:${port}`;
  const backendPort = await freePort(), backendBase = `http://127.0.0.1:${backendPort}`;
  const stopBackend = await startProcess(python, backendDirectory, ["-m", "buildgen_api"], {
    APP_ENV: "production", APP_ORIGIN: base, BACKEND_HOST: "127.0.0.1", BACKEND_PORT: String(backendPort), PGHOST: "",
  }, backendBase + "/api/auth/session");
  try {
    const frontend = await startFrontend(backendBase, port);
    return { base, backendBase, async stop() { await Promise.all([frontend.stop(), stopBackend()]); } };
  } catch (error) { await stopBackend(); throw error; }
}

export function cookieHeader(jar = {}) {
  return Object.entries(jar).map(([name, value]) => `${name}=${value}`).join("; ");
}

export function httpClient(base) {
  return {
    async post(path, body, jar = {}, headers = {}) {
      return fetch(base + path, { method: "POST", redirect: "manual",
        headers: { Origin: base, "Content-Type": "application/json", Cookie: cookieHeader(jar), ...headers }, body: JSON.stringify(body) });
    },
    get: (path, jar = {}, headers = {}) => fetch(base + path, { redirect: "manual", headers: { Cookie: cookieHeader(jar), ...headers } }),
  };
}

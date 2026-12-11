import { createServer } from "node:http";
import { randomUUID } from "node:crypto";
import { startFrontend } from "../../support/app-server.mjs";

const member = { id: "fixture-member", name: "Example Member", email: "member@example.com",
  organization: "Test Studio", role: "Member", avatar: "EM", quotaTotal: 25, quotaUsed: 0 };

export async function startMemberViewFixture() {
  const session = randomUUID();
  // Only browser feature tests use this loopback server. The application API has its own suite.
  const server = createServer((request, response) => {
    if (request.url !== "/api/auth/session" || !["GET", "HEAD"].includes(request.method)) {
      response.writeHead(404).end();
      return;
    }
    const verified = request.headers.cookie?.split(";").some(cookie => cookie.trim() === `test_member=${session}`);
    response.writeHead(verified ? 200 : 401, { "Content-Type": "application/json" });
    response.end(JSON.stringify({ success: Boolean(verified), user: verified ? member : null }));
  });
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, "127.0.0.1", resolve);
  });
  const stopServer = () => new Promise(resolve => server.close(resolve));
  try {
    const frontend = await startFrontend(`http://127.0.0.1:${server.address().port}`);
    return {
      base: frontend.base,
      cookie: { name: "test_member", value: session, domain: "127.0.0.1", path: "/", httpOnly: true },
      async stop() {
        await frontend.stop();
        await stopServer();
      },
    };
  } catch (error) {
    await stopServer();
    throw error;
  }
}

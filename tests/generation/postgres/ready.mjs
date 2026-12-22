import { setTimeout as delay } from "node:timers/promises";
import { base } from "../../plan-revisions/postgres/fixture.mjs";

export async function waitForF01Api() {
  const deadline = Date.now() + 18000;
  let lastStatus;
  while (Date.now() < deadline) {
    try {
      const response = await fetch(base + "/api/auth/session", { signal: AbortSignal.timeout(2000) });
      lastStatus = response.status;
      await response.body?.cancel();
      if (lastStatus === 401) return;
    } catch (error) {
      lastStatus = error.message;
    }
    await delay(250);
  }
  throw new Error(`Disposable F01 API did not reach the unauthenticated session route at ${base}. Last result ${lastStatus}.`);
}

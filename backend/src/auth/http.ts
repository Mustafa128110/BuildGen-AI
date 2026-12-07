export function authJson(body: unknown, status = 200) {
  return Response.json(body, { status, headers: { "Cache-Control": "private, no-store", Vary: "Cookie" } });
}

export async function readAuthBody(request: Request): Promise<{ data: unknown; error?: never } | { error: Response; data?: never }> {
  // The server constructs request URLs using the configured public origin.
  if (request.headers.get("origin") !== new URL(request.url).origin || request.headers.get("sec-fetch-site") === "cross-site") {
    return { error: authJson({ success: false, error: "Request origin is not allowed." }, 403) };
  }
  if (request.headers.get("content-type")?.split(";")[0].trim() !== "application/json") {
    return { error: authJson({ success: false, error: "Send a JSON request." }, 415) };
  }
  const reader = request.body?.getReader();
  if (!reader) return { error: authJson({ success: false, error: "Request body is required." }, 400) };
  try {
    const chunks: Uint8Array[] = []; let length = 0;
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      length += value.byteLength;
      if (length > 8192) return { error: authJson({ success: false, error: "Request is too large." }, 413) };
      chunks.push(value);
    }
    const bytes = new Uint8Array(length); let offset = 0;
    for (const chunk of chunks) { bytes.set(chunk, offset); offset += chunk.byteLength; }
    return { data: JSON.parse(new TextDecoder("utf-8", { fatal: true }).decode(bytes)) };
  } catch { return { error: authJson({ success: false, error: "Invalid JSON request." }, 400) }; }
  finally { reader.releaseLock(); }
}

export function authUnavailable() {
  return authJson({ success: false, error: "Authentication is unavailable. Please try again later." }, 503);
}

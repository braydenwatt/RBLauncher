const INSTALLATION_ID_PATTERN =
  /^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$/i;

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (url.pathname !== "/heartbeat" || url.search) {
      return new Response(null, { status: 404 });
    }
    if (request.method !== "POST") {
      return new Response(null, { status: 405, headers: { Allow: "POST" } });
    }

    const contentLength = Number(request.headers.get("Content-Length"));
    if (Number.isFinite(contentLength) && contentLength > 256) {
      return new Response(null, { status: 400 });
    }

    const body = await request.text();
    if (body.length > 256) {
      return new Response(null, { status: 400 });
    }

    let payload;
    try {
      payload = JSON.parse(body);
    } catch {
      return new Response(null, { status: 400 });
    }
    if (
      payload === null ||
      typeof payload !== "object" ||
      Array.isArray(payload) ||
      Object.keys(payload).length !== 1 ||
      typeof payload.installation_id !== "string" ||
      !INSTALLATION_ID_PATTERN.test(payload.installation_id)
    ) {
      return new Response(null, { status: 400 });
    }

    const day = new Date().toISOString().slice(0, 10);
    const digest = await crypto.subtle.digest(
      "SHA-256",
      new TextEncoder().encode(`${day}:${payload.installation_id}`)
    );
    const installationHash = Array.from(new Uint8Array(digest), (byte) =>
      byte.toString(16).padStart(2, "0")
    ).join("");

    await env.COUNTS.prepare(
      "INSERT OR IGNORE INTO daily_installations (day, installation_hash) VALUES (?, ?)"
    ).bind(day, installationHash).run();
    return new Response(null, { status: 204 });
  },
};

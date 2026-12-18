import { NextResponse } from "next/server";
import { authorizedDjangoFetch } from "@/lib/session";

// Browser-facing proxy for the candidate (self-service) CBT endpoints only.
// Every path is forced under /api/v1/cbt/my/ and validated segment by
// segment, so this can never be used to reach staff endpoints or to escape
// the prefix with "..". Django still performs ownership checks; this is just
// the cookie-to-bearer bridge (tokens never reach the browser).
const SEGMENT = /^[A-Za-z0-9-]{1,64}$/;
const ALLOWED_METHODS = new Set(["GET", "POST"]);
const MAX_BODY_BYTES = 32 * 1024;

async function handle(request: Request, ctx: { params: Promise<{ path: string[] }> }) {
  if (!ALLOWED_METHODS.has(request.method)) {
    return NextResponse.json({ success: false, data: null, message: "Method not allowed", errors: null }, { status: 405 });
  }
  const { path } = await ctx.params;
  if (!path.length || path.length > 4 || !path.every((s) => SEGMENT.test(s))) {
    return NextResponse.json({ success: false, data: null, message: "Not found", errors: null }, { status: 404 });
  }

  let body: string | undefined;
  if (request.method === "POST") {
    body = await request.text();
    if (body.length > MAX_BODY_BYTES) {
      return NextResponse.json({ success: false, data: null, message: "Request too large", errors: null }, { status: 413 });
    }
  }

  let res: Response;
  try {
    res = await authorizedDjangoFetch(`/api/v1/cbt/my/${path.join("/")}`, {
      method: request.method,
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body,
    });
  } catch {
    return NextResponse.json({ success: false, data: null, message: "Upstream unavailable", errors: null }, { status: 502 });
  }
  const data = await res.json().catch(() => ({ success: false, data: null, message: "Unexpected response", errors: null }));
  return NextResponse.json(data, { status: res.status });
}

export { handle as GET, handle as POST };

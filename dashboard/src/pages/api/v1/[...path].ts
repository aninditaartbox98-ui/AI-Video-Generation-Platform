import type { NextApiRequest, NextApiResponse } from "next";

// Server-side env var (no NEXT_PUBLIC_ prefix needed here — this runs on the server)
const BACKEND_BASE =
  process.env.BACKEND_API_BASE ||
  process.env.NEXT_PUBLIC_API_BASE ||
  "http://localhost:8001";

const SESSION_KEY = "aivg_api_key";

function buildProxyHeaders(req: NextApiRequest): Record<string, string> {
  const headers: Record<string, string> = {};

  // Forward content-type for POST/PUT/PATCH
  if (req.headers["content-type"]) {
    headers["Content-Type"] = String(req.headers["content-type"]);
  }

  // Auth: session cookie takes priority, then env fallback
  const sessionKey = req.cookies[SESSION_KEY];
  const apiKey =
    sessionKey ||
    process.env.BACKEND_API_KEY ||
    process.env.NEXT_PUBLIC_API_KEY ||
    "";

  if (apiKey) {
    headers["X-API-Key"] = apiKey;
  }

  return headers;
}

export default async function handler(
  req: NextApiRequest,
  res: NextApiResponse
) {
  // Build target URL
  const path = req.query.path;
  const segments = Array.isArray(path) ? path : path ? [path] : [];
  const targetUrl = new URL(
    `${BACKEND_BASE}/api/v1/${segments.join("/")}`
  );

  // Preserve query string
  const rawUrl = req.url ?? "";
  const qIdx = rawUrl.indexOf("?");
  if (qIdx !== -1) {
    targetUrl.search = rawUrl.slice(qIdx);
  }

  const headers = buildProxyHeaders(req);
  const isBodyMethod =
    req.method !== "GET" && req.method !== "HEAD" && req.method !== "DELETE";
  const body = isBodyMethod ? JSON.stringify(req.body ?? {}) : undefined;

  let backendResponse: Response;
  try {
    backendResponse = await fetch(targetUrl.toString(), {
      method: req.method,
      headers,
      body,
    });
  } catch (err) {
    // Network error — backend unreachable
    console.error("[proxy] Backend unreachable:", targetUrl.toString(), err);
    return res.status(502).json({
      detail: `Backend unreachable at ${BACKEND_BASE}. Is it running?`,
    });
  }

  // Forward response headers (skip hop-by-hop headers)
  const skipHeaders = new Set([
    "transfer-encoding",
    "content-length",
    "connection",
    "keep-alive",
  ]);
  backendResponse.headers.forEach((value, key) => {
    if (!skipHeaders.has(key.toLowerCase())) {
      res.setHeader(key, value);
    }
  });

  const responseBody = await backendResponse.arrayBuffer();
  res.status(backendResponse.status).send(Buffer.from(responseBody));
}

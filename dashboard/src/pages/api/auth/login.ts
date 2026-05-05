import type { NextApiRequest, NextApiResponse } from "next";

// Server-side routes must use BACKEND_API_BASE (not NEXT_PUBLIC_API_BASE).
// NEXT_PUBLIC_ vars are injected into the browser bundle at build time and
// are NOT reliably available in Node.js API routes in all deployment setups.
const BACKEND_BASE =
  process.env.BACKEND_API_BASE ||
  process.env.NEXT_PUBLIC_API_BASE ||
  "http://localhost:8001";

const SESSION_KEY = "aivg_api_key";
const SESSION_MAX_AGE = 60 * 60 * 24 * 30; // 30 days

function buildCookie(apiKey: string) {
  const secureFlag = process.env.NODE_ENV === "production" ? "; Secure" : "";
  return `${SESSION_KEY}=${encodeURIComponent(apiKey)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${SESSION_MAX_AGE}${secureFlag}`;
}

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  if (req.method !== "POST") {
    res.setHeader("Allow", ["POST"]);
    return res.status(405).end();
  }

  const { apiKey } = req.body ?? {};
  if (!apiKey || typeof apiKey !== "string") {
    return res.status(400).json({ detail: "API key is required." });
  }

  let response: Response;
  try {
    response = await fetch(`${BACKEND_BASE}/api/v1/users/me`, {
      method: "GET",
      headers: {
        "X-API-Key": apiKey,
        "Content-Type": "application/json",
      },
    });
  } catch (err) {
    console.error("[auth/login] Backend unreachable:", BACKEND_BASE, err);
    return res.status(502).json({
      detail: `Backend unreachable at ${BACKEND_BASE}. Is it running?`,
    });
  }

  if (!response.ok) {
    const errorBody = await response.json().catch(() => ({ detail: response.statusText }));
    return res.status(response.status).json(errorBody);
  }

  const user = await response.json();
  res.setHeader("Set-Cookie", buildCookie(apiKey));
  return res.status(200).json(user);
}

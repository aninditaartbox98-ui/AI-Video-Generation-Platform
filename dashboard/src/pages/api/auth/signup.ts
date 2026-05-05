import type { NextApiRequest, NextApiResponse } from "next";

// Server-side routes must use BACKEND_API_BASE (not NEXT_PUBLIC_API_BASE).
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

  const { name, email } = req.body ?? {};
  if (!name || typeof name !== "string" || !email || typeof email !== "string") {
    return res.status(400).json({ detail: "Name and email are required." });
  }

  const serviceKey = process.env.BACKEND_API_KEY || process.env.NEXT_PUBLIC_API_KEY;

  // In dev mode (no API_KEY set on backend), user creation is open — no service key needed.
  // In production, BACKEND_API_KEY must be set to match the backend API_KEY.
  const createHeaders: Record<string, string> = {
    "Content-Type": "application/json",
  };
  if (serviceKey) {
    createHeaders["X-API-Key"] = serviceKey;
  }

  let createResponse: Response;
  try {
    createResponse = await fetch(`${BACKEND_BASE}/api/v1/users`, {
      method: "POST",
      headers: createHeaders,
      body: JSON.stringify({ name, email }),
    });
  } catch (err) {
    console.error("[auth/signup] Backend unreachable:", BACKEND_BASE, err);
    return res.status(502).json({
      detail: `Backend unreachable at ${BACKEND_BASE}. Is it running?`,
    });
  }

  if (!createResponse.ok) {
    const errorBody = await createResponse.json().catch(() => ({ detail: createResponse.statusText }));
    return res.status(createResponse.status).json(errorBody);
  }

  const payload = await createResponse.json();
  const rawKey = payload.raw_key;
  if (!rawKey) {
    return res.status(500).json({ detail: "Failed to create user." });
  }

  let userResponse: Response;
  try {
    userResponse = await fetch(`${BACKEND_BASE}/api/v1/users/me`, {
      method: "GET",
      headers: {
        "X-API-Key": rawKey,
        "Content-Type": "application/json",
      },
    });
  } catch (err) {
    console.error("[auth/signup] Backend unreachable on user fetch:", err);
    return res.status(502).json({ detail: "Account created but could not fetch user profile." });
  }

  if (!userResponse.ok) {
    const errorBody = await userResponse.json().catch(() => ({ detail: userResponse.statusText }));
    return res.status(userResponse.status).json(errorBody);
  }

  const user = await userResponse.json();
  res.setHeader("Set-Cookie", buildCookie(rawKey));
  return res.status(201).json({ ...user, raw_key: rawKey, message: payload.message });
}

import type { NextApiRequest, NextApiResponse } from "next";

// Server-side routes must use BACKEND_API_BASE (not NEXT_PUBLIC_API_BASE).
const BACKEND_BASE =
  process.env.BACKEND_API_BASE ||
  process.env.NEXT_PUBLIC_API_BASE ||
  "http://localhost:8001";

export default async function handler(req: NextApiRequest, res: NextApiResponse) {
  if (req.method !== "GET") {
    res.setHeader("Allow", ["GET"]);
    return res.status(405).end();
  }

  const apiKey = req.cookies["aivg_api_key"];
  if (!apiKey) {
    return res.status(401).json({ detail: "Not authenticated." });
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
    console.error("[auth/me] Backend unreachable:", BACKEND_BASE, err);
    return res.status(502).json({
      detail: `Backend unreachable at ${BACKEND_BASE}. Is it running?`,
    });
  }

  const body = await response.text();
  if (!response.ok) {
    return res.status(response.status).send(body);
  }

  res.status(200).send(body);
}

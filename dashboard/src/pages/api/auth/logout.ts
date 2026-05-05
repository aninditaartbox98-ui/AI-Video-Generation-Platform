import type { NextApiRequest, NextApiResponse } from "next";

const SESSION_KEY = "aivg_api_key";

function buildExpiredCookie() {
  const secureFlag = process.env.NODE_ENV === "production" ? "; Secure" : "";
  return `${SESSION_KEY}=deleted; Path=/; HttpOnly; SameSite=Lax; Max-Age=0${secureFlag}`;
}

export default function handler(req: NextApiRequest, res: NextApiResponse) {
  if (req.method !== "POST") {
    res.setHeader("Allow", ["POST"]);
    return res.status(405).end();
  }

  res.setHeader("Set-Cookie", buildExpiredCookie());
  return res.status(204).end();
}

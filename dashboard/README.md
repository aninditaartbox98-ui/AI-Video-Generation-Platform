# AI Video Generator — Dashboard

Professional Next.js dashboard for the AI Video Generator backend.

## Stack

- **Next.js 14** (App Router)
- **Tailwind CSS** — dark theme, responsive
- **TanStack Query** — data fetching, polling, caching
- **TypeScript**

## Features

| Page | Description |
|------|-------------|
| `/` | Dashboard overview with quick-action cards |
| `/create` | Topic input, scene count slider, generate button |
| `/jobs` | Paginated job list with live polling every 3s |
| `/jobs/[id]` | Job detail: pipeline visualizer, progress bar, video player, download |
| `/settings` | System health panel (FFmpeg, LLM, TTS, Visual) + config reference |

## Run

```bash
cd dashboard
npm install
npm run dev
```

Open **http://localhost:3000**

The backend must be running at **http://localhost:8000**.

## Production build

```bash
npm run build
npm start
```

## Environment

```bash
# dashboard/.env.local
NEXT_PUBLIC_API_BASE=http://localhost:8000
```

All `/api/*` requests are proxied to the backend via Next.js rewrites — no CORS issues.

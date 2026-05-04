# AI Video Generator — Frontend

Minimal demo UI. Plain HTML + CSS + JS. No build step, no npm, no framework.

## Run

### Option 1 — Python (zero dependencies)

```bash
cd frontend
python3 -m http.server 3000
```

Open http://localhost:3000

### Option 2 — Node (if installed)

```bash
cd frontend
npx serve .
```

### Option 3 — Open directly

Double-click `index.html`. Note: the browser will block `fetch()` requests
to `localhost:8000` from a `file://` origin due to CORS. Use a local server
(option 1 or 2) for full functionality.

## Backend requirement

The backend must be running at `http://localhost:8000`:

```bash
cd backend
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

## Custom backend URL

If your backend runs on a different host/port, set `window.API_BASE` before
`app.js` loads by adding a script tag to `index.html`:

```html
<script>window.API_BASE = "https://your-backend.example.com";</script>
<script src="app.js"></script>
```

## Features

- Submit a topic + scene count → POST `/api/v1/generate-video-from-topic`
- Live progress bar polling every 2 seconds → GET `/api/v1/jobs/{job_id}`
- Inline video player when the job completes
- Download button for the MP4
- Error display with retry option
- No fake data — all API calls are real

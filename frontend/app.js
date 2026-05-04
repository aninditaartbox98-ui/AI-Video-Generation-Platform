/**
 * AI Video Generator — Frontend
 *
 * Pure vanilla JS. No framework, no build step.
 * Open index.html directly in a browser (or serve with any static server).
 *
 * API base URL is auto-detected from the current page origin so the UI
 * works whether the backend is on localhost:8000 or any other host.
 * Override by setting window.API_BASE before this script loads.
 */

// ── Config ────────────────────────────────────────────────────────────────

const API_BASE = window.API_BASE || "http://localhost:8000";
const POLL_INTERVAL_MS = 2000;

// ── DOM refs ──────────────────────────────────────────────────────────────

const formCard      = document.getElementById("form-card");
const progressCard  = document.getElementById("progress-card");
const errorCard     = document.getElementById("error-card");
const resultCard    = document.getElementById("result-card");

const generateForm  = document.getElementById("generate-form");
const topicInput    = document.getElementById("topic");
const sceneInput    = document.getElementById("scene-count");
const submitBtn     = document.getElementById("submit-btn");

const jobTopicLabel = document.getElementById("job-topic-label");
const statusBadge   = document.getElementById("status-badge");
const progressFill  = document.getElementById("progress-fill");
const progressPct   = document.getElementById("progress-pct");
const stepLabel     = document.getElementById("step-label");
const jobIdDisplay  = document.getElementById("job-id-display");

const errorMessage  = document.getElementById("error-message");
const retryBtn      = document.getElementById("retry-btn");

const resultVideo   = document.getElementById("result-video");
const downloadBtn   = document.getElementById("download-btn");
const newVideoBtn   = document.getElementById("new-video-btn");

const apiBaseDisplay = document.getElementById("api-base-display");

// ── State ─────────────────────────────────────────────────────────────────

let pollTimer = null;   // setInterval handle
let currentJobId = null;

// ── Init ──────────────────────────────────────────────────────────────────

apiBaseDisplay.textContent = API_BASE;
showCard("form");

// ── Event listeners ───────────────────────────────────────────────────────

generateForm.addEventListener("submit", handleSubmit);
retryBtn.addEventListener("click", () => showCard("form"));
newVideoBtn.addEventListener("click", resetToForm);

// ── Submit ────────────────────────────────────────────────────────────────

async function handleSubmit(e) {
  e.preventDefault();

  const topic = topicInput.value.trim();
  if (!topic) {
    topicInput.focus();
    topicInput.classList.add("field__input--error");
    return;
  }
  topicInput.classList.remove("field__input--error");

  const sceneCount = parseInt(sceneInput.value, 10) || 3;

  setSubmitLoading(true);

  try {
    const jobId = await submitJob(topic, sceneCount);
    currentJobId = jobId;
    startPolling(jobId, topic);
  } catch (err) {
    setSubmitLoading(false);
    showError(`Failed to submit job: ${err.message}`);
  }
}

async function submitJob(topic, sceneCount) {
  const res = await fetch(`${API_BASE}/api/v1/generate-video-from-topic`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ topic, scene_count: sceneCount }),
  });

  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `HTTP ${res.status}`);
  }

  const data = await res.json();
  return data.job_id;
}

// ── Polling ───────────────────────────────────────────────────────────────

function startPolling(jobId, topic) {
  stopPolling();

  // Show progress card immediately
  showCard("progress");
  setSubmitLoading(false);
  updateProgress({ status: "pending", progress: 0, step: "Queued", topic });
  jobIdDisplay.textContent = jobId;
  jobTopicLabel.textContent = topic;

  pollTimer = setInterval(() => pollJob(jobId), POLL_INTERVAL_MS);

  // Poll once immediately so we don't wait 2s for the first update
  pollJob(jobId);
}

function stopPolling() {
  if (pollTimer !== null) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

async function pollJob(jobId) {
  let data;
  try {
    const res = await fetch(`${API_BASE}/api/v1/jobs/${jobId}`);
    if (!res.ok) {
      // 404 means the job ID is gone — stop polling
      if (res.status === 404) {
        stopPolling();
        showError(`Job ${jobId} not found. The server may have restarted.`);
        return;
      }
      // Other errors: log and keep trying
      console.warn(`Poll returned HTTP ${res.status} — will retry`);
      return;
    }
    data = await res.json();
  } catch (err) {
    // Network error — keep polling, don't crash
    console.warn("Poll network error:", err.message);
    return;
  }

  updateProgress(data);

  if (data.status === "done") {
    stopPolling();
    showResult(data);
  } else if (data.status === "failed") {
    stopPolling();
    showError(data.error || "The job failed for an unknown reason.");
  }
}

// ── UI updates ────────────────────────────────────────────────────────────

function updateProgress(data) {
  const pct = Math.max(0, Math.min(100, data.progress ?? 0));

  progressFill.style.width = `${pct}%`;
  progressPct.textContent  = `${pct}%`;
  stepLabel.textContent    = data.step || "";

  // Badge
  const status = data.status || "pending";
  statusBadge.textContent = status;
  statusBadge.className   = `badge badge--${status}`;
}

function showResult(data) {
  const videoUrl = `${API_BASE}${data.video_url}`;

  resultVideo.src       = videoUrl;
  downloadBtn.href      = videoUrl;
  downloadBtn.download  = data.video_filename || "video.mp4";

  showCard("result");
}

function showError(message) {
  errorMessage.textContent = message;
  showCard("error");
}

// ── Card visibility ───────────────────────────────────────────────────────

/**
 * Show exactly one card, hide the rest.
 * @param {"form"|"progress"|"error"|"result"} name
 */
function showCard(name) {
  formCard.hidden     = name !== "form";
  progressCard.hidden = name !== "progress";
  errorCard.hidden    = name !== "error";
  resultCard.hidden   = name !== "result";
}

// ── Helpers ───────────────────────────────────────────────────────────────

function setSubmitLoading(loading) {
  submitBtn.disabled = loading;
  submitBtn.classList.toggle("btn--loading", loading);
}

function resetToForm() {
  stopPolling();
  currentJobId = null;

  // Clear video src to stop any ongoing playback / network request
  resultVideo.src = "";

  // Reset form
  generateForm.reset();
  setSubmitLoading(false);

  showCard("form");
  topicInput.focus();
}

# Stable Local Version — LOCKED

## Tag: `stable-local-v1`
## Commit: `504bf1c`
## Branch: `phase1/isolation-credit-hardening`
## Locked: 2026-05-05

---

## This is the Reference Build

This version is **locked**. Do not modify it directly.

### What is running (live localhost):
| Component | Location | Status |
|-----------|----------|--------|
| Backend   | `backend/` | ✅ Locked |
| Dashboard | `dashboard/` | ✅ Locked |

### What is isolated (NOT the live version):
| Folder | Status |
|--------|--------|
| `AI-Video-Generation-Platform/` | ⚠️ Old copy — isolated, do not run |
| `frontend/` | ⚠️ Legacy static frontend — not in use |

---

## Rules

1. **No changes** to `backend/` or `dashboard/` on this branch without explicit approval
2. All future development must happen on the `dev` branch or a new feature branch
3. To start a new feature: `git checkout dev` then branch from there
4. To restore this exact state: `git checkout stable-local-v1`

---

## Branch Structure

```
main                          ← original initial commit
phase1/isolation-credit-hardening  ← LIVE LOCKED VERSION (this branch)
  └── tag: stable-local-v1   ← exact snapshot of working state
dev                           ← use this for all future changes
```

---

## Verification Checklist (at time of lock)

- [x] Backend services: script, tts, video, visual, job, user, health, variation
- [x] Dashboard pages: home, create, jobs, admin, usage, settings, login, signup
- [x] Auth system: login/signup/session/AuthGate
- [x] Config routes and quality validator included
- [x] No background process modifying state
- [x] No cached/old code from nested folder being used
- [x] Duplicate folder (`AI-Video-Generation-Platform/`) isolated and documented

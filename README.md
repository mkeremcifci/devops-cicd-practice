# Containerized Portal & Multi-Arch CI/CD Pipeline

[![CI](https://github.com/mkeremcifci/devops-cicd-practice/actions/workflows/ci.yml/badge.svg)](https://github.com/mkeremcifci/devops-cicd-practice/actions/workflows/ci.yml)
[![CD](https://github.com/mkeremcifci/devops-cicd-practice/actions/workflows/deploy.yml/badge.svg)](https://github.com/mkeremcifci/devops-cicd-practice/actions/workflows/deploy.yml)

Production-oriented **4-tier containerized web & API stack** with an automated **Test → Security Scan → Multi-Arch Build → GHCR Push → Self-Hosted Deploy & Rollback** pipeline built with **Docker Compose**, **GitHub Actions**, **Trivy**, and **FastAPI/Redis**.

---

## Architecture

### 1. Runtime & Network Isolation
```text
Client (HTTP :8000)
   │
   ▼
[ proxy ]  (nginx:alpine — Only externally exposed port)
   │
   ├── "/"     ──▶ http://web:80        ──▶ [ web ]   (nginx:alpine, read-only HTML)
   └── "/api/" ──▶ http://api:8000/     ──▶ [ api ]   (FastAPI, non-root `appuser`, GHCR SHA image)
                                               │
                                               ▼ redis:6379
                                         [ redis ] (redis:7-alpine, AOF + named volume + healthcheck)
```

### 2. CI/CD Pipeline Flow
```text
git push / PR (main)
   │
   ▼
[ CI Workflow (ubuntu-latest) ]
   ├── 1. Unit Tests (pytest -v) ──▶ Fails fast on broken code
   ├── 2. Vulnerability Scan (Trivy: CRITICAL, HIGH) ──▶ Blocks insecure images
   └── 3. (main only) Multi-Arch Build & Push (linux/amd64, linux/arm64)
          └── Pushes to GHCR with immutable `<git-sha>` + `latest` tags
   │
   ▼ (on CI success)
[ CD Workflow (self-hosted runner on Ubuntu VM) ]
   ├── 1. Logs in to GHCR
   ├── 2. Pulls exact `<git-sha>` image (`IMAGE_TAG=<head_sha>`)
   ├── 3. Updates stack (`docker compose up -d`)
   └── 4. Verifies `/api/health` returns HTTP 200 (12x retry loop)
```

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Containerization** | Docker, Docker Compose v2, Docker Buildx (QEMU multi-arch) |
| **Reverse Proxy & Web** | Nginx (`nginx:alpine`) with read-only bind mounts |
| **API & Persistence** | Python 3.12 (`python:3.12-slim`), FastAPI, Uvicorn, Redis 7 (`appendonly yes`) |
| **CI/CD** | GitHub Actions (`ci.yml` + `deploy.yml`), Self-Hosted Runner (`systemd` service) |
| **Security & Registry** | Trivy (`aquasecurity/trivy-action`), GitHub Container Registry (`ghcr.io`), Non-root `appuser` |
| **Testing** | `pytest` + FastAPI `TestClient` (isolated with `monkeypatch`) |

---

## Repository Structure

```text
devops-cicd-practice/
├── .github/workflows/
│   ├── ci.yml                # Automated pytest, Trivy CVE scan, multi-arch GHCR build & push
│   └── deploy.yml            # Self-hosted CD triggered on successful CI, with health verification
├── api/
│   ├── Dockerfile            # Non-root Python 3.12-slim image running as `appuser`
│   ├── app.py                # FastAPI service (/health, /info, /visits)
│   ├── requirements.txt      # Application & test dependencies
│   └── test_app.py           # Unit tests for API endpoints
├── proxy/
│   └── nginx.conf            # Reverse proxy routing (/ -> web, /api/ -> api:8000)
├── web/
│   └── index.html            # Static portal frontend
├── compose.yaml              # Multi-container orchestration, internal network, volumes, healthchecks
├── .dockerignore
└── .gitignore
```

---

## Security & Reliability Highlights

- **Non-Root Container Execution:** `api/Dockerfile` creates a dedicated `appuser` and drops root privileges (`USER appuser`).
- **Network Isolation:** `web`, `api`, and `redis` communicate exclusively over an internal Docker bridge network (`internal`); only `proxy` exposes a host port.
- **Data Persistence:** `redis` runs with `--appendonly yes` backed by a named volume (`redis_data`), preserving state across `docker compose down` / `up` cycles.
- **Shift-Left Security Gate:** Every build is scanned with **Trivy** (`CRITICAL` & `HIGH`, `exit-code: 1`) before any image is pushed to `ghcr.io`.
- **Immutable Deployments & Multi-Arch:** Images are tagged with the full Git commit SHA and built for both `linux/amd64` and `linux/arm64` (supporting both cloud x86_64 and Apple Silicon ARM64 hosts).

---

## Rollback Strategy

Because every deployment pins `IMAGE_TAG` to a specific Git commit SHA rather than relying solely on `latest`, rolling back a faulty release takes seconds:

```bash
# Roll back to a known-good commit SHA
IMAGE_TAG=<previous-healthy-commit-sha> docker compose up -d

# Verify recovery
curl -fsS http://localhost:8000/api/health
```

---

## Verification & Chaos Testing

- **Fail-Fast CI Gate:** Pushed an intentional test failure; GitHub Actions halted at the `Run pytest` step before Trivy scan, image push, or CD could run. Reverted via PR/commit and verified full green CI → CD recovery.
- **Non-Root Verification:**
  ```bash
  $ docker exec api whoami
  appuser
  ```
- **Endpoint & Persistence Verification:**
  ```bash
  $ curl -s http://localhost:8000/api/health
  {"status":"ok"}

  $ curl -s http://localhost:8000/api/visits
  {"visits":16}

  $ docker compose down && IMAGE_TAG=<sha> docker compose up -d
  $ curl -s http://localhost:8000/api/visits
  {"visits":17}
  ```
- **Port Isolation:** Direct connection attempts to Redis (`6379`) from outside the host are refused (`Connection refused`).

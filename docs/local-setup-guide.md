# ArchLens — Local Setup Guide

Complete guide for running ArchLens on your local machine, with or without Docker,
and integrating with a corporate Bitbucket instance accessible only from a company VM.

---

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Environment Setup](#environment-setup)
3. [Option A — Run with Docker (recommended)](#option-a--run-with-docker-recommended)
4. [Option B — Run without Docker](#option-b--run-without-docker)
5. [Logging In](#logging-in)
6. [Bitbucket Integration via Company VM](#bitbucket-integration-via-company-vm)
7. [Exposing ArchLens to VM Browser (localtunnel)](#exposing-archlens-to-vm-browser-localtunnel)
8. [Useful Commands](#useful-commands)
9. [Troubleshooting](#troubleshooting)

---

## Prerequisites

| Tool           | Version | Required For      | Install                              |
| -------------- | ------- | ----------------- | ------------------------------------ |
| Python         | 3.11+   | Backend API       | https://www.python.org/downloads/    |
| Node.js        | 20+     | Frontend build    | https://nodejs.org/                  |
| pnpm           | 10+     | Monorepo manager  | `npm install -g pnpm`               |
| Docker Desktop | 24+     | Container runtime | https://www.docker.com/products/docker-desktop/ |
| Git            | 2.40+   | Version control   | https://git-scm.com/                 |

> **Windows users**: Run all commands in Git Bash or WSL2. PowerShell works for most,
> but shell scripts (`.sh`) need Bash.

---

## Environment Setup

```bash
# 1. Clone the repo
git clone <repo-url> archlens && cd archlens

# 2. Create your local .env from the template
cp .env.example .env
```

Edit `.env` and replace **all placeholder values**:

```dotenv
# Generate a random Postgres password
POSTGRES_PASSWORD=<generate-a-random-string>

# Update the password in BOTH database URLs (replace "replace-me")
ARCHLENS_DB_URL=postgresql+asyncpg://archlens:<same-password>@db:5432/archlens
ARCHLENS_MIGRATION_DB_URL=postgresql+psycopg2://archlens:<same-password>@db:5432/archlens

# App token — this is what you enter on the login page
ARCHLENS_APP_TOKEN=<generate-a-long-random-token>

# Encryption key — generate with:
#   python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
ARCHLENS_SETTINGS_ENCRYPTION_KEY=<paste-generated-key>
```

Quick generator (run in terminal):
```bash
# Generate all secrets at once
echo "POSTGRES_PASSWORD=$(openssl rand -hex 16)"
echo "ARCHLENS_APP_TOKEN=$(openssl rand -hex 24)"
echo "ARCHLENS_SETTINGS_ENCRYPTION_KEY=$(python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())')"
```

> **Never commit `.env`** — it is already in `.gitignore`.

---

## Option A — Run with Docker (recommended)

This starts all 4 services: PostgreSQL, API, Worker, and Web (nginx).

```bash
# Build and start everything
docker compose up --build

# Or run in the background
docker compose up --build -d
```

Wait for all containers to report healthy, then verify:

| Service         | URL                                      |
| --------------- | ---------------------------------------- |
| Web UI          | http://localhost:3000                     |
| API             | http://localhost:8000                     |
| API Health      | http://localhost:8000/api/v1/health/live  |

### Manage services

```bash
# View running containers
docker compose ps

# View logs (follow mode)
docker compose logs -f

# View logs for a specific service
docker compose logs -f api

# Stop all services
docker compose down

# Stop and remove all data (fresh start)
docker compose down -v && docker compose up --build
```

### Shortcut scripts (from repo root)

```bash
pnpm compose:up       # docker compose up --build
pnpm compose:down     # docker compose down
pnpm compose:reset    # down -v + up --build (wipes DB)
```

---

## Option B — Run without Docker

Use this when you want hot-reload for development. You still need PostgreSQL running
(easiest via a single Docker container).

### Step 1 — Start PostgreSQL

```bash
docker run -d --name archlens-db \
  -e POSTGRES_DB=archlens \
  -e POSTGRES_USER=archlens \
  -e POSTGRES_PASSWORD=localdev \
  -p 5432:5432 \
  postgres:15
```

### Step 2 — Backend (API)

```bash
cd apps/api

# Create virtual environment
python -m venv .venv

# Activate it
# Linux/Mac:
source .venv/bin/activate
# Windows (Git Bash):
source .venv/Scripts/activate
# Windows (PowerShell):
.venv\Scripts\Activate.ps1

# Install dependencies
pip install -e ".[dev]"

# Set environment variables (adjust password to match Step 1)
export ARCHLENS_DB_URL=postgresql+asyncpg://archlens:localdev@localhost:5432/archlens
export ARCHLENS_MIGRATION_DB_URL=postgresql+psycopg2://archlens:localdev@localhost:5432/archlens
export ARCHLENS_APP_TOKEN=dev-token
export ARCHLENS_SETTINGS_ENCRYPTION_KEY=$(python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())")

# Run database migrations
alembic upgrade head

# Start API with hot reload
python -m uvicorn archlens.main:app --reload --host 0.0.0.0 --port 8000
```

API is now at http://localhost:8000.

### Step 3 — Frontend (Web)

Open a **new terminal** at the repo root:

```bash
# Install Node dependencies
pnpm install

# Start dev server with hot-reload
pnpm web:dev
```

Frontend is now at http://localhost:5173 (Vite dev server with HMR).

### Step 4 — Worker (optional, needed for scans)

Open a **third terminal**:

```bash
cd apps/api
source .venv/bin/activate   # or .venv\Scripts\activate on Windows

# Same env vars as the API
export ARCHLENS_DB_URL=postgresql+asyncpg://archlens:localdev@localhost:5432/archlens
export ARCHLENS_MIGRATION_DB_URL=postgresql+psycopg2://archlens:localdev@localhost:5432/archlens
export ARCHLENS_APP_TOKEN=dev-token
export ARCHLENS_SETTINGS_ENCRYPTION_KEY=<same-key-as-api>

python -m archlens.worker_main
```

### Summary (no Docker)

| Service    | Terminal | Command                | URL                   |
| ---------- | -------- | ---------------------- | --------------------- |
| PostgreSQL | —        | Docker one-liner above | localhost:5432        |
| API        | 1        | `pnpm api:dev`         | http://localhost:8000 |
| Web        | 2        | `pnpm web:dev`         | http://localhost:5173 |
| Worker     | 3        | `python -m archlens.worker_main` | — (background process) |

---

## Logging In

The login page asks for an **"App Token"** (labeled "Bitbucket PAT" in the UI).

**Enter the value of `ARCHLENS_APP_TOKEN` from your `.env` file** — not your Bitbucket
personal access token. This is the shared app secret used for Phase 0 authentication.

For example, if your `.env` has:
```
ARCHLENS_APP_TOKEN=8955a2a90b917df2f0e40db28b43f1d45f90adf10b9794f6
```
Paste `8955a2a90b917df2f0e40db28b43f1d45f90adf10b9794f6` into the login form.

---

## Bitbucket Integration via Company VM

**Problem**: ArchLens runs on your local machine, but Bitbucket
(`bitbucket.elevancehealth.com`) is only reachable from your company VM. Your local
machine and the VM are on different networks (can't SSH or ping between them).

**Solution**: Run a Bitbucket proxy on the VM and expose it via localtunnel.

### Architecture

```
┌──────────────────── Local Machine ────────────────────┐
│                                                        │
│  Docker: api / worker                                  │
│    → https://<bb-proxy>.loca.lt/rest/api/1.0/...       │
│                                                        │
└──────────┬─────────────────────────────────────────────┘
           │ (internet)
           ▼
┌──────────────────── localtunnel relay ────────────────┐
│  https://<bb-proxy>.loca.lt  →  VM:8010               │
└──────────┬────────────────────────────────────────────┘
           │
           ▼
┌──────────────────── Company VM (10.226.79.227) ──────┐
│                                                       │
│  bb-proxy.js (localhost:8010)                         │
│    → https://bitbucket.elevancehealth.com             │
│                                                       │
│  localtunnel (exposes port 8010)                      │
│    → https://<bb-proxy>.loca.lt                       │
│                                                       │
└───────────────────────────────────────────────────────┘
```

### Step 1 — Set up the proxy on the Company VM

Copy `scripts/bb-proxy.js` from this repo to the VM. You can do this by:
- Downloading it from the repo, or
- Creating the file manually on the VM

On the **VM** (PowerShell):

```powershell
# Create a directory
mkdir C:\Users\AM31854\bb-proxy -ErrorAction SilentlyContinue

# Save bb-proxy.js there (copy from scripts/bb-proxy.js in this repo)
# Then start the proxy:
node C:\Users\AM31854\bb-proxy\bb-proxy.js
```

Expected output:
```
  Bitbucket proxy running on http://localhost:8010
  Forwarding to https://bitbucket.elevancehealth.com
```

### Step 2 — Expose the proxy via localtunnel

Open a **second terminal** on the VM:

```powershell
npx localtunnel --port 8010
```

Copy the URL it prints, e.g. `https://some-random-name.loca.lt`.

> **Tip**: On first visit, localtunnel shows an interstitial page. Open the URL once
> in a browser and click through it to activate the tunnel.

### Step 3 — Configure Bitbucket in ArchLens

In the ArchLens Settings UI (http://localhost:3000/settings), enter:

| Field       | Value                                         |
| ----------- | --------------------------------------------- |
| Base URL    | `https://some-random-name.loca.lt` (from Step 2) |
| Username    | Your Bitbucket username (e.g. `AM31854`)      |
| PAT         | Your Bitbucket personal access token          |
| Verify SSL  | **Unchecked**                                 |

Click **Test Connection**. If successful, click **Save**.

---

## Exposing ArchLens to VM Browser (localtunnel)

If you need to access the ArchLens web UI from the company VM's browser
(e.g., for demos or when the VM has no Docker):

On your **local machine**:

```bash
# Install localtunnel globally (one-time)
npm install -g localtunnel

# Expose the web UI (port 3000)
npx localtunnel --port 3000
```

Copy the printed URL (e.g. `https://curvy-cobras-reply.loca.lt`) and open it
in the VM's browser.

> Both tunnels (web UI + Bitbucket proxy) can run simultaneously.

---

## Useful Commands

### From repo root

| Command               | Description                          |
| --------------------- | ------------------------------------ |
| `pnpm compose:up`     | Build and start all Docker services  |
| `pnpm compose:down`   | Stop all Docker services             |
| `pnpm compose:reset`  | Wipe DB + restart fresh              |
| `pnpm api:dev`        | Start API with hot-reload (no Docker)|
| `pnpm api:test`       | Run backend tests                    |
| `pnpm api:lint`       | Lint backend code                    |
| `pnpm web:dev`        | Start frontend dev server            |
| `pnpm web:test`       | Run frontend tests                   |
| `pnpm web:lint`       | Lint frontend code                   |
| `pnpm web:build`      | Production build of frontend         |

### Database migrations

```bash
cd apps/api
alembic upgrade head                              # apply all migrations
alembic current                                    # check current version
alembic revision --autogenerate -m "description"   # create new migration
```

### Docker debugging

```bash
docker compose ps                  # service status
docker compose logs -f api         # follow API logs
docker compose exec api bash       # shell into API container
docker compose exec db psql -U archlens archlens   # connect to DB
```

---

## Troubleshooting

### "401 Unauthorized" on login
You're entering the wrong token. Use the value of `ARCHLENS_APP_TOKEN` from your
`.env` file, not your Bitbucket PAT.

### "Name or service not known" on Bitbucket test
The Docker container can't resolve the Bitbucket hostname. If Bitbucket is on a
corporate network, set up the proxy tunnel described in
[Bitbucket Integration via Company VM](#bitbucket-integration-via-company-vm).

### localtunnel shows "click to continue" page
Open the tunnel URL once in a browser and click through the interstitial.
Subsequent API requests will work. If this is persistent, use `ngrok` instead:
```bash
ngrok http 8010   # on VM for Bitbucket proxy
ngrok http 3000   # on local machine for web UI
```

### Containers keep restarting
Check logs: `docker compose logs -f`. Common causes:
- `.env` has placeholder values (`replace-me`, `GENERATE-ME`)
- `ARCHLENS_SETTINGS_ENCRYPTION_KEY` is not a valid Fernet key
- Port 5432, 8000, or 3000 already in use

### Database connection errors (without Docker)
Make sure the PostgreSQL container is running and the URLs in your environment
use `localhost` (not `db`). The `db` hostname only works inside Docker Compose.

### Frontend can't reach API (without Docker)
The Vite dev server proxies `/api` to `http://localhost:8000`. Make sure the API
is running before starting the frontend.

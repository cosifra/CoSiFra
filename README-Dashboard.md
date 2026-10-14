# COSIFRA Dashboard

Vue 3 front-end + FastAPI back-end for the CoSiFra co-simulation stack.

- Toggle federates, start/stop the middleware, watch its logs live
- Per-container CPU / MEM / NET as sparklines and full-history ECharts panels
- Live 2D map of every simulated vehicle and UAV
- 3D CesiumJS globe tracking each space_veins satellite from its TLE
- Simulation-domain metrics (vehicle counts, speed, UAV altitudes, real-time factor) in a tabbed footer

## First-time setup

Required once, regardless of which startup method below you use - including
all-Docker. `generate_clientServer_from_protos.sh` generates the gRPC stub
files every federate (and the dashboard) imports; they're gitignored, not
shipped in the repo, and every container reaches them through the bind mount
of this same directory - there's nothing Docker-side that generates them on
its own, so this host step can't be skipped.

```
poetry install
./generate_clientServer_from_protos.sh
docker compose -f docker/docker-compose.yml build       # ~1h on first build
```

## Every-time startup (three shells)

```bash
# 1. Bring the docker stack up (all 6 containers stay up between simulations)
docker compose -f docker/docker-compose.yml up -d

# 2. Start the FastAPI backend
poetry run uvicorn dashboard_server:app --port 8000

# 3. Start the Vue front-end
cd COSIFRA-Dashboard && npm run dev
```

Then open http://localhost:5173.

## All-in-Docker (alternative to the three shells)

Still needs [First-time setup](#first-time-setup) done once on the host first
(same reason: the generated gRPC stubs reach every container through the bind
mount, nothing generates them Docker-side). From there, the dashboard can
also run inside Docker, as two more services (`dashboard_backend`,
`dashboard_frontend`) gated behind a `dashboard` profile:

```bash
# Simulation stack only (unchanged)
docker compose -f docker/docker-compose.yml up -d

# Simulation stack + dashboard
docker compose -f docker/docker-compose.yml --profile dashboard up -d

# Bring just the dashboard back down
docker compose -f docker/docker-compose.yml --profile dashboard down
```

Open http://localhost:5173, same as before - still hot-reloading.

Notes:
- `dashboard_backend` mounts `/var/run/docker.sock` (same access level as
  running it on the host - it needs `docker exec`/`docker compose`/`docker stats`).
- Both images build for `linux/amd64`. Drop the `platform:` lines in
  `docker/docker-compose.yml` to build natively instead.
- `Dockerfile.backend.dockerignore` (repo root) scopes `dashboard_backend`'s
  build to just the files it needs (`pyproject.toml`, `dashboard_server.py`,
  `scenario_manager.py`, `cosim_middleware/`) instead of the full repo -
  BuildKit picks it up automatically by name, nothing to configure.

### After changing code, do you need to rebuild?

Depends what changed.

**Python source** (`dashboard_server.py`, `scenario_manager.py`) - bind-mounted
live, no rebuild, just restart:
```bash
docker compose -f docker/docker-compose.yml restart dashboard_backend
```

**Vue/JS source** (`.vue`, `.js`) - nothing to run, Vite hot-reloads it.

**Backend deps changed** (`pyproject.toml` / `poetry.lock`):
```bash
docker compose -f docker/docker-compose.yml --profile dashboard build dashboard_backend
docker compose -f docker/docker-compose.yml --profile dashboard up -d dashboard_backend
```

**Frontend deps changed** (`package.json` / `package-lock.json`) - `node_modules`
lives in a named volume that survives rebuilds on its own, so drop it too:
```bash
docker compose -f docker/docker-compose.yml --profile dashboard build dashboard_frontend
docker compose -f docker/docker-compose.yml --profile dashboard down dashboard_frontend
docker volume rm docker_dashboard-node-modules
docker compose -f docker/docker-compose.yml --profile dashboard up -d dashboard_frontend
```

**A Dockerfile changed** (`Dockerfile.backend`, `Dockerfile.frontend`,
`Dockerfile.backend.dockerignore`) - same as the deps case for that image.

**`docker-compose.yml` changed** (env vars, ports, volumes - not the
Dockerfiles) - not baked into the image, just:
```bash
docker compose -f docker/docker-compose.yml --profile dashboard up -d
```

**Rebuild everything, no guessing:**
```bash
docker compose -f docker/docker-compose.yml --profile dashboard build
docker compose -f docker/docker-compose.yml --profile dashboard up -d
```


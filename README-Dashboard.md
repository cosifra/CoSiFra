# COSIFRA Dashboard

Vue 3 front-end + FastAPI back-end for the CoSiFra co-simulation stack.

- Toggle federates, start/stop the middleware, watch its logs live
- Per-container CPU / MEM / NET as sparklines and full-history ECharts panels
- Live 2D map of every simulated vehicle and UAV
- 3D CesiumJS globe tracking each space_veins satellite from its TLE
- Simulation-domain metrics (vehicle counts, speed, UAV altitudes, real-time factor) in a tabbed footer

## First-time setup

Required once, on the host, before any startup method below - including
all-Docker. Generates the gRPC stub files every federate and the dashboard
import; not shipped in the repo, nothing Docker-side generates them.

Needs **70GB+ free disk space** - INET/Simu5G/veins_server/space_veins source
and build artifacts, the vendored gRPC C++ source each of them compiles from
scratch, and the Docker images add up.

```bash
poetry install
./generate_clientServer_from_protos.sh

# ~1h on first build. If this fails with "additional privileges requested",
# see Troubleshooting below.
docker compose -f docker/docker-compose.yml build --print > /tmp/cosifra-bake.json
docker buildx bake --allow=network.host -f /tmp/cosifra-bake.json
```

**After `docker compose up`, `veins_server` and `space_veins` are not ready
yet.** Both compile their C++ code (INET, Simu5G, gRPC) at container
*startup*, not at `docker build` time - this is a CoSiFra limitation, not
dashboard-specific. First run can take 30-90+ minutes depending on hardware,
during which CPU usage looks very high (normal - it's parallel compilation,
not a hang or a leak).

On the very first run, bring the stack up with a much longer wait so
`cosifra_middleware` doesn't give up on the federates mid-compile (matches
upstream CoSiFra's own recommendation):
```bash
COSIFRA_WAIT_TIMEOUT=10800 docker compose -f docker/docker-compose.yml up -d
```
This only affects that one startup - `COSIFRA_WAIT_TIMEOUT` defaults back to
180s (fine for every run after the first) if you omit it.

This does **not** mean the dashboard's Start button is safe to use yet - it
has its own, shorter readiness check. Hitting Start before the federates are
actually done compiling causes either a confusing `NetworkError` in the
browser or a clean timeout error. Check readiness directly instead:
```bash
docker logs -f veins_translator        # wait for "Core  compiled successfully"
docker logs -f space_veins_translator  # wait for "space_Veins compiled successfully"
```
This only happens once - the compiled output is bind-mounted to the host and
reused on every later restart.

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

Still needs [First-time setup](#first-time-setup) done once on the host first.
From there, the dashboard runs inside Docker too, as two more services
(`dashboard_backend`, `dashboard_frontend`) gated behind a `dashboard` profile:

```bash
# Simulation stack only (unchanged)
docker compose -f docker/docker-compose.yml up -d

# Dashboard images (first time only - no --allow needed, these two don't use network:host)
docker compose -f docker/docker-compose.yml --profile dashboard build dashboard_backend dashboard_frontend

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

## Troubleshooting

- **`build` fails with `additional privileges requested: pass "--allow=network.host"`**
  — some of CoSiFra's own Dockerfiles (`sumo`, `application`, `cosifra`, etc.)
  request `network: host` during their build step; newer Docker Compose
  versions gate this behind an explicit opt-in that `docker compose build`
  has no flag for. Print the equivalent build plan and feed it to `buildx`
  directly instead:
  ```bash
  docker compose -f docker/docker-compose.yml build --print > /tmp/cosifra-bake.json
  docker buildx bake --allow=network.host -f /tmp/cosifra-bake.json
  ```
  If `--print` itself fails with `failed to get console: provided file is
  not a console`, add `--progress=plain` right after `compose`:
  `docker compose --progress=plain -f docker/docker-compose.yml build --print > /tmp/cosifra-bake.json`.
- **`Start` reports `docker-compose file not found`** — you are not running
  the backend from the repo root (where `dashboard_server.py` itself lives).
- **`Start` reports `'cosifra_middleware' failed to reach running state`** —
  the middleware container's entrypoint waits for every federate service to
  open its gRPC port (`COSIFRA_WAIT_TIMEOUT` in the compose file, 180s by
  default, overridable from the host - see [First-time setup](#first-time-setup)
  for why the first run needs much longer). Check `docker logs cosifra_middleware`
  and `docker logs <federate>_translator` to see which federate failed to start.
- **All container HTTP requests time out during build** — check for a stale
  proxy in Docker Desktop → Settings → Resources → Proxies. If the proxy
  isn't reachable, container traffic hangs. Set it to `None` or `System`.
- **`Command not found: uvicorn`** — a fresh Poetry venv was created without
  installing dependencies. Run `poetry install` from the repo root.
- **Dashboard can't reach Docker at all / `docker CLI not found on PATH`** —
  `dashboard_server.py` shells out to the `docker` binary directly (`exec`,
  `compose`, `stats`, `ps`). If you're using Podman instead (see root
  `README.md`), make sure a `docker`-compatible CLI is on `PATH` and
  `/var/run/docker.sock` resolves to it.
- **Build fails with `self-signed certificate in certificate chain`** — your
  network has a TLS-inspecting proxy (corporate security software). Disable
  it for the build, or trust its root CA inside the image.
- **`Start` fails with `Timeout for omnet port file`, and `docker logs
  veins_translator` (or `space_veins_translator`) shows `CMake Error ...
  does not contain a CMakeLists.txt file`** — `veins_server` and `space_veins`
  each vendor their own copy of gRPC's C++ source and build it from scratch
  at container startup. The clone command CoSiFra uses
  (`git clone --recurse-submodules --depth 1 --shallow-submodules`) is
  unreliable for doubly-nested submodules (gRPC → c-ares → c-ares's own
  nested submodule) and can silently leave `third_party/cares/cares` empty,
  which fails the whole gRPC build and crashes the simulation on `Start`.
  Fix by finishing the submodule clone manually, then force-recreating the
  affected container(s):
  ```bash
  cd lib/veins_server/grpc_dependency_manager/grpc && git submodule update --init --recursive && cd -
  cd lib/space_veins/lib/veins/grpc_dependency_manager/grpc && git submodule update --init --recursive && cd -

  docker compose -f docker/docker-compose.yml up -d --force-recreate veins_server space_veins
  ```
  This is non-deterministic — it depends on network conditions during the
  container's own clone — so it can happen on one build and not the next.
- **`Start` fails, and the simulation only works again after deleting a
  leftover `*.tmp` file** (e.g. `lib/AirMobiSim/1.tmp`) — each federate's
  protocol translator writes a `<pid>.tmp` port file on startup and deletes
  it once read. If a previous run was killed before that cleanup ran (a
  crash, a force-recreate mid-run), the file is orphaned. On the next run, a
  second `.tmp` file appears alongside it, and the translator refuses to
  guess which one is current — it exits instead of starting. This affects
  `lib/AirMobiSim/`, `lib/veins-simu5g/`, and `lib/space_veins/examples/veins/`.
  Fix: delete the stray `*.tmp` file(s) in the affected directory and retry
  `Start`. This is an upstream CoSiFra behavior, present the same way on
  `cosifra/CoSiFra`'s own master branch — not something this fork introduced.


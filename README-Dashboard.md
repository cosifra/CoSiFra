# COSIFRA Dashboard

Vue 3 front-end + FastAPI back-end for the CoSiFra co-simulation stack.

- Toggle federates, start/stop the middleware, watch its logs live
- Per-container CPU / MEM / NET as sparklines and full-history ECharts panels
- Live 2D map of every simulated vehicle and UAV
- 3D CesiumJS globe tracking each space_veins satellite from its TLE
- Simulation-domain metrics (vehicle counts, speed, UAV altitudes, real-time factor) in a tabbed footer

## First-time setup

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

The dashboard can also run inside Docker, as two more services
(`dashboard_backend`, `dashboard_frontend`) gated behind a `dashboard` profile:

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

## Architecture

- Middleware runs in its own container (`cosifra_middleware`)
- application_sim protocol translator runs in its own container (`application_translator`)
- Nothing simulation-related runs on the host - the dashboard is a thin façade over Docker:

```
Browser (Vue 3)
    │  HTTP / WebSocket
    ▼
dashboard_server.py  ──┐
    │                  ├── docker compose up -d       (idempotent)
    │  Start button ──►├── docker exec cosifra_middleware
    │                  │       poetry run python run_middleware.py \
    │                  │           --config example/simpleCoSimulation/sim_config.json
    │                  │
    │  Stop button ───►├── docker exec cosifra_middleware
    │                  │       pkill -TERM -f run_middleware.py
    │                  │
    │  /api/metrics ──►├── docker stats {sumo,airmobisim,veins,space_veins,
    │                  │       application,cosifra}_translator/_middleware
    │                  │
    │  /ws/entities ──►├── gRPC GetManagedHosts against
    │                  │       sumo_translator:50051 / airmobisim_translator:50053
    │                  │   (127.0.0.1 instead, when run on the host - see "All-in-Docker")
    │                  │   → UTM → WGS84 with pyproj → 4 Hz WebSocket push
    │                  │
    │  Container tab ──┤   (client-side: same /api/metrics poll, kept in a
    │                  │   300-sample rolling buffer, rendered by ECharts)
    │                  │
    │  Simulation tab ─┘   (client-side: aggregated from /ws/entities + parsed
    │                       SimTime/Elapsed from the progress log; six charts
    │                       for vehicle & UAV activity plus real-time factor)
    └──────────────────

The middleware inside cosifra_middleware then opens gRPC channels to the other
five federate containers using their compose service names (sumo, airmobisim,
veins_server, space_veins, application) as declared in sim_config.json.
```

## Real-time metrics

- Each simulator card's CPU / MEM / NET sparkline shows live data, not synthetic values
- `dashboard_server.py` collects it and exposes it at `GET /api/metrics`

### One background collector

**`DockerMetricsCollector`** — covers all 6 containers (`sumo_translator`,
`airmobisim_translator`, `veins_translator`, `space_veins_translator`,
`application_translator`, `cosifra_middleware`):

- Spawns `docker stats --format '{{json .}}' <container names>` as a
  long-lived **streaming** subprocess (not `--no-stream`, which costs ~1-2s
  per call since Docker samples CPU twice internally to compute a delta).
- Docker pushes a fresh JSON line per container roughly once a second, forever.
- Each line is parsed and cached in memory, so an HTTP request never waits
  on Docker — it just reads the cache.
- `docker stats <names>` resolves names to container IDs once at launch, so
  if a container is later removed and recreated with the same name (`docker
  compose down/up`, or a single-service restart), the stream silently stops
  reporting it without erroring. To self-heal, the stream is torn down and
  relaunched every `REFRESH_INTERVAL` (20s), which re-resolves names against
  whatever's currently running.

### How each number is calculated

| Metric | Source | Calculation |
|---|---|---|
| `cpu_percent` | `CPUPerc` string, e.g. `"7.33%"` | Parsed as a float — Docker computes this itself from two internal CPU-usage samples. |
| `mem_used_mb` | `MemUsage`, e.g. `"287.1MiB / 7.75GiB"` | Split on `" / "`, the used side is parsed by a unit-aware size parser (handles `kB`/`KiB`/`MB`/`MiB`/... in both decimal-1000 and binary-1024 bases) and converted to MB. |
| `mem_percent` | `MemPerc` | Parsed directly (Docker computes it against the container's memory limit). |
| `net_kbps` | `NetIO`, e.g. `"279kB / 1.64MB"` | The one *derived* metric — Docker only reports **cumulative** bytes since container start, not a rate. The collector keeps the previous `(timestamp, total_bytes)` per container and computes `(bytes_now - bytes_prev) / (time_now - time_prev) / 1024` on every new sample to get KB/s. |

### Serving it

- `GET /api/metrics` reads `docker_metrics.latest`
- Remaps container names to federate names (`sumo_translator` → `sumo`, `cosifra_middleware` → `cosifra`, etc.)
- No computation on request - pure cache read, effectively instant

### Frontend side

`fetchMetrics()` in `COSIFRA-Dashboard/src/stores/simulation.js` polls that
endpoint every 1s and for each card:

- Pushes `cpu_percent` / `mem_percent` straight into the sparkline history
  (clamped 0-100).
- For `net_kbps`, since there's no natural 0-100 ceiling, it's scaled against
  an arbitrary visualization cap (`NET_SPARK_CAP_KBPS`) just for the sparkline
  shape — the exact KB/s value is still shown as text and in the tooltip;
  only the graph line is normalized.
- Pushes a `[timestamp, value]` tuple into `metricsHistory[metricsKey][cpu|mem|net]`
  (`HISTORY_LEN = 300` samples, i.e. 5 minutes at 1 Hz). This feeds the
  detailed ECharts panels in the footer's `Metrics` tab.

### Container-metric charts (footer `Container` tab)

- `MetricsCharts.vue` renders three ECharts time-series (CPU %, Memory MB, Network KB/s) via `vue-echarts`
- Each chart overlays all six federates, same accent colour as their `SimulatorCard`
- Click a legend entry to toggle its line; hover for a tooltip; drag the axis for cursor snapshots
- Reads the same `metricsHistory` buffer the sparklines use - no extra HTTP polling
- Footer is an Ant Design tabbed `ACard` (`Terminal`, `Simulation`, `Container`); every pane stays mounted, so switching tabs is instant

## Simulation-domain charts (footer `Simulation` tab)

- `SimulationMetrics.vue` renders six ECharts panels in a 3x2 grid
- All fed client-side from data the dashboard already receives - no extra polling, no changes to the federate containers

| Chart | Source | Derivation |
|---|---|---|
| Active vehicles | `/ws/entities` snapshot | `vehicles.length` per tick |
| Avg vehicle speed | `/ws/entities` snapshot | `mean(vehicle.speed) * 3.6` (km/h) |
| Speed distribution | `/ws/entities` snapshot | Bucketed into six 10-km/h bins (0-50 + overflow), refreshed every second |
| Active UAVs | `/ws/entities` snapshot | `uavs.length` per tick |
| UAV altitudes | `/ws/entities` snapshot | Per-UAV altitude track, tracks pruned 30 s after a UAV disappears |
| Real-time factor | Progress log parser | `SimTime / Elapsed` extracted from `=== PROGRESS === SimTime: X \| Elapsed: Ys \| Z% complete` lines emitted by the middleware every simulation second |

- `stores/simulation.js` exposes `simMetricsHistory`, rolling `[timestamp, value]` buffers (`HISTORY_LEN = 300`, 5 min at 1 Hz)
- `Dashboard.vue` calls `store.sampleSimMetrics()` on the same 1 s interval as `store.fetchMetrics()`, so container and simulation metrics stay on a synchronised time grid

## Live map

Right column: a Leaflet map of the scenario area, vehicles/UAVs as canvas markers updating ~4x/sec during a simulation.

Data flow:

1. `dashboard_server.py` opens two gRPC clients on `Start`: `127.0.0.1:50051` (SUMO) and `127.0.0.1:50053` (AirMobiSim), both published to the host in `docker-compose.yml`
2. Every 250 ms the streamer issues `CoSim.GetManagedHosts` on each channel, in parallel, each with a 500 ms timeout so a slow federate can't freeze the map
3. Vehicle `(px, py)` come from TraCI in SUMO's projected metres (Erlangen: UTM zone 32, WGS84) - `pyproj.Transformer` converts to `(lat, lon)`
4. UAV `(px, py, pz)` come from AirMobiSim in local playground metres - anchored to the SUMO scene's south-west corner, then projected with the same transformer so cars and UAVs share one coordinate frame
5. Snapshots go out on `/ws/entities`:

```json
{"t": 12.3,
 "vehicles": [{"id":"veh0","lat":49.5771,"lon":11.0101,"speed":11.4,"angle":92.0}, ...],
 "uavs":     [{"id":"uav0","lat":49.5785,"lon":11.0121,"alt":50.0,"speed":8.0}, ...]}
```

6. `EntityMap.vue` reuses one set of `L.circleMarker`s across ticks - position updates call `setLatLng`, only new IDs create markers, only removed IDs delete them. Stays smooth up to a few thousand vehicles with Leaflet's canvas renderer.

- Map centre/bounds come from `GET /api/map/info`, which parses `<location>` from `erlangen.net.xml`
- Cached in `EntityStreamer`, re-read on scenario activation (see [Scenario Manager](#scenario-manager)) or simulation start - no backend restart needed to re-centre
- On first live positions, `EntityMap.vue` flies the view to fit them - the network's full bounding box can be larger than the routes actually cover

- Tile provider: OpenStreetMap standard tiles (`{s}.tile.openstreetmap.org`) - free with attribution, no API key
- Swap providers by editing the `L.tileLayer` URL in `EntityMap.vue`

## 3D satellite globe

- `SatelliteGlobe.vue` renders a CesiumJS globe: each `space_veins` satellite as a bright point + label + one-orbit dashed ground track, propagated in real time from the scenario's TLE
- Sits behind a tab in `MapPanel.vue` next to the 2D map - same right-column space, no extra layout cost

Data flow:

1. `GET /api/satellites` reads
   `example/simpleCoSimulation/space_veins-config/omnetpp.ini`, extracts
   `*.satelliteInserter.pathToTleFile` (usually `demosat.txt`) and
   `wall_clock_sim_start_time_utc`, then loads the referenced TLE file
   from the space_veins scenario tree. It responds with:

   ```json
   {
     "epoch_utc": "2025-12-31T00:12:04Z",
     "satellites": [{"id": "12345U", "name": "space_Veins-1",
                     "line1": "1 12345U ...", "line2": "2 12345 ..."}],
     "source": "lib/space_veins/examples/veins/demosat.txt"
   }
   ```

2. The frontend feeds each TLE into `satellite.js`'s `twoline2satrec` to
   build a SGP4 propagator, then every 500 ms it advances a virtual sim
   clock (scenario UTC epoch + current SimTime parsed from the middleware
   progress log), propagates ECI positions, converts to geodetic
   `lat/lon/altitude`, and moves the Cesium entities in place. Between
   progress log lines it interpolates SimTime with wall-clock delta so the
   satellite keeps moving smoothly.

3. On load it also samples one full orbital period (derived from mean
   motion in the TLE, capped at 180 min) and draws it as a dashed cyan
   polyline so you can see where the satellite is heading.

- Imagery: same OpenStreetMap tiles as the 2D map (no Ion token needed, `Cesium.Ion.defaultAccessToken` set to empty)
- Terrain: `EllipsoidTerrainProvider` (smooth, no Ion dependency)
- Sky box / sun / moon / atmosphere disabled - clean aesthetic, avoids Ion-hosted assets

- Cesium is lazily imported (`defineAsyncComponent`) - the ~1 MB gzipped runtime only loads when a user first opens the 3D tab
- Static assets (`Workers`, `Assets`, `Widgets`, `ThirdParty`, `Cesium.js`) are copied into `dist/cesium/` by `vite-plugin-cesium` - globe works fully offline behind the FastAPI backend

## Where the entity counts come from

`/api/entities` (vehicles / UAVs / satellites / gNBs on the top-right card) reads directly from the per-federate scenario files under `example/simpleCoSimulation/<federate>-config/`:

| Card | File |
|---|---|
| Vehicle count | `example/simpleCoSimulation/sumo-config/erlangen.rou.xml` (via `erlangen.sumo.cfg`) |
| UAV count | `example/simpleCoSimulation/airmobisim-config/simulation.config` |
| Satellite count / bitrates | `lib/space_veins/examples/space_veins/space_Veins-1.txt` + `example/simpleCoSimulation/space_veins-config/omnetpp.ini` |
| gNB count / mobility | `example/simpleCoSimulation/veins_server-config/omnetpp.ini` |

## Scenario Manager

- `Manager` tab swaps the simulated map (SUMO network, routes, polygons/POIs) without touching the filesystem by hand
- Logic lives in `scenario_manager.py`, wired into `dashboard_server.py`'s `/api/scenarios*` endpoints

### Why it isn't a simple file swap

Three independent parts of the stack each load their own copy of the road network, all three by the literal filenames `erlangen.net.xml` / `erlangen.poly.xml` / `erlangen.rou.xml` / `erlangen.sumo.cfg`:

| Federate | Directory | How it's referenced |
|---|---|---|
| SUMO | `example/simpleCoSimulation/sumo-config/` | Zipped and shipped to the SUMO translator at simulation start |
| space_veins | `lib/space_veins/examples/veins/` | `xmldoc("erlangen.net.xml")` / `xmldoc("erlangen.launchd.xml")` in `omnetpp.ini` |
| veins_server / Simu5G | `lib/veins-simu5g/examples/co_simulation/` | Same `xmldoc(...)` pattern in its own `omnetpp.ini` |

- The `xmldoc(...)` references are compiled into the OMNeT++ ini files - can't be repointed at an arbitrary filename without editing NED/C++ assets
- So instead of renaming files per scenario, activation always writes to those same three directories under the same fixed `erlangen.*` names - only the *content* changes
- `sumo.cfg`'s `<input>` block is rewritten on every activation so `net-file` / `route-files` / `additional-files` point at those fixed names too, regardless of what the uploaded config referenced

### Library layout

```
scenarios/
  active.json                       # which slug is currently live
  run_history.json                  # simulation execution log (see below)
  <country>.<city>/
    meta.json                       # display name + timestamps
    current/{net.xml, poly.xml, rou.xml, sumo.cfg}
    history/<YYYYMMDD-HHMMSS>/{...} # snapshots of previous `current/` versions
```

- Each scenario gets its own folder, keyed by a `country.city` slug
- Nothing is ever deleted: uploading a file set for a scenario that already exists moves the current one into `history/<timestamp>/` first

### Upload → Activate

These are deliberately separate steps:

- **`POST /api/scenarios`** (upload) validates the four files — each must
  parse as XML and have the right root element (`<net>`, `<additional>` or
  `<shapes>`, `<routes>`, `<configuration>`; `net.xml` additionally needs a
  `<location>` with `netOffset`/`convBoundary`/`origBoundary`/`projParameter`,
  since the map's centring and coordinate projection depend on it) — then
  writes them into `scenarios/<slug>/current/`. This never touches the three
  live simulator directories.
- **`POST /api/scenarios/{slug}/activate`** copies `current/` onto the three
  live directories, rewrites `sumo.cfg`, updates `active.json`, and refreshes
  the dashboard's cached map centre/bounds/coordinate transformer so the map
  and live vehicle/UAV positions immediately reflect the new area. Refused
  with `409` while a simulation is running.

### File-version history vs. run history

These are two different logs and easy to conflate since both are called
"history" in the UI:

| | Tracks | Grows when | Endpoint |
|---|---|---|---|
| **File versions** (Scenario library card → "View history") | Uploaded `net.xml`/`poly.xml`/`rou.xml`/`sumo.cfg` content for one scenario | You upload a new file set for a scenario that already exists | `GET /api/scenarios/{slug}/history` |
| **Simulation runs** ("Recent simulation runs" card) | Every Start/Stop, which scenario was active, how it ended | Every time you press Start on the Dashboard | `GET /api/simulation/runs` |

- Running a simulation never changes scenario files, so it never creates a file-version entry
- Uploading a file set doesn't run anything, so it never creates a run-history entry
- A scenario only ever uploaded once (or seeded directly, like `germany.erlangen`) correctly shows "No earlier versions" no matter how many times it's been simulated
- `POST /api/scenarios/{slug}/history/{timestamp}/restore` moves an archived version back into `current/`, archiving the version it replaces first - restoring is itself non-destructive
- Restore only updates the library - call `/activate` afterward to push it live, or use the Manager tab's "Restore & activate" button to do both at once

## Troubleshooting

- **`Start` reports `docker-compose file not found`** — you are not running
  the backend from the repo root. `cd` to `co_sim_framework/` first.
- **`Start` reports `'cosifra_middleware' failed to reach running state`** —
  the middleware container's entrypoint waits for every federate service to
  open its gRPC port (up to 180s, `COSIFRA_WAIT_TIMEOUT` in the compose file).
  Check `docker logs cosifra_middleware` and `docker logs <federate>_translator`
  to see which federate failed to start.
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

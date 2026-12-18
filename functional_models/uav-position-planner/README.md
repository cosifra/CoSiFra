# 6G-TWIN — UAV position planner (gRPC federate)

Functional model (FM) developed by UBOU for the 6G-TWIN UAV placement use case
(Esch-Belval scenario). Given the positions of the cars, it computes where the
UAVs should be. It is packaged as a gRPC server that implements CoSiFra's
`CoSim` service (`coSim.proto`), in the same way the SUMO and AirMobiSim protocol
translators do for their simulators.

Maintainer: Iskander Zellagui (UBOU).

**Status.**
- The FM and its gRPC server are implemented. Its test suite (`test_fm_server.py`, 24 tests,
  a gRPC client that drives a running server) passes against the server in this package.
- The CoSiFra side needs a few small middleware changes (section 5). They are provided in
  `integration/` as a patch that applies to the `src/` of the CoSiFra copy this was written
  against and compiles, but they have **not been executed** in a co-simulation.
- Open design decisions and known limitations are listed in sections 5.3 and 7.

## 1. What the FM does

- **Input** (`ExecuteOneTimeStep`): positions of the cars (the demand), and
  optionally satellite positions and the UAV positions realised by the simulator.
- **Output** (`GetManagedHosts`): the new UAV positions.
- **Algorithm** (`heuristic.py`): greedy coverage maximisation.
  1. Build a 3-D candidate grid over the playground (default 150 m spacing,
     altitudes 50/100/150 m).
  2. Keep candidates with satellite elevation >= `theta_elev` (8.2 deg by
     default) to at least one supplied satellite. If no satellite is supplied
     this filter is skipped (see 7.2).
  3. Process UAVs in order of fewest reachable candidates first. Each UAV
     picks the reachable candidate that covers the most not-yet-covered cars
     (3-D distance <= `R_vu`), then those cars are removed for the next UAV.
  4. If a UAV cannot reach any candidate, it steps toward the nearest
     satellite-feasible one.
  5. The UAV flies toward the chosen target for the elapsed time `dt`, within
     its motion limits (horizontal `v_max_horizontal`, vertical `climb_rate`).
- **Time handling:** the FM can be executed at any simulated time. Each
  `ExecuteOneTimeStep` moves the UAVs for the time since the previous call. The
  target is the best spot reachable within `max(dt, window_seconds)` and the
  UAV flies toward it as far as `dt` allows, re-planning on the next call. With
  `dt = window_seconds = 20` the output is identical to the original
  fixed-window heuristic used in the space_Veins runs (checked on 300 random
  states; the check script and its output are not part of this package).
- **No learning:** all parameters are fixed configuration values.
- **No line-of-sight or obstacle model:** `los()` always returns True
  (`heuristic.py`), matching a scenario without obstacle loss.

## 2. Package contents

| File | Role |
|---|---|
| `fm_protocol_translator.py` | gRPC server: `Start`, `ExecuteOneTimeStep`, `GetManagedHosts`, `Finish` |
| `functional_model.py` | the FM as a stateful object (UAV positions + time of last execution) |
| `heuristic.py` | the placement algorithm |
| `fm_config.py`, `fm_config.yaml` | configuration loader and defaults |
| `coSim.proto` | the CoSiFra service contract (copy of `protos/coSim.proto`, identical apart from one trailing blank line; keep in sync) |
| `compile_proto.sh` | generates the Python stubs (`protoc_generated/`) from `coSim.proto` |
| `test_fm_server.py` | test suite: a gRPC client driving a running server |
| `Dockerfile`, `requirements.txt`, `.dockerignore` | container image |
| `integration/` | the CoSiFra-side changes: scenario manager, middleware patch, compose and `sim_config.json` entries, example config (section 5) |
| `LICENSE`, `.gitignore`, `.gitattributes` | licence (GPL-2.0-or-later) and repository housekeeping |

`protoc_generated/` is not shipped: `compile_proto.sh` and the Docker build create it.

The FM logic alone (`functional_model.py`, `heuristic.py`, `fm_config.py`,
`fm_config.yaml`) has no gRPC dependency and needs only `pyyaml`.

## 3. Run it standalone

```bash
pip install -r requirements.txt
./compile_proto.sh                    # creates protoc_generated/ from coSim.proto
python fm_protocol_translator.py      # listens on 50054 (--port / $COSIM_FM_PORT)
python test_fm_server.py              # second terminal; --address host:port
```

Container (the build context is this folder):

```bash
docker build -t uav-position-planner .
docker run --rm -p 50054:50054 uav-position-planner
python test_fm_server.py              # same suite against the container
```

The test run prints, per test, what is sent and expected, every RPC with its
input and output, and the result. `--full` lists long entity lists in full,
`--quiet` prints only the unittest summary, and a test name selects one test.

Environment: `COSIM_FM_PORT` (default 50054), `COSIM_FM_CONFIG` (default
config file), `COSIM_FM_LOG_LEVEL` (default INFO).

## 4. RPC behaviour

| RPC | Behaviour |
|---|---|
| `Start(Config)` | `Config.configFile` is an optional zip holding one YAML file (`fm_config.yaml`, or the only `.yaml`/`.yml` in the zip). Its keys are overlaid on the defaults; unknown keys are rejected with `INVALID_ARGUMENT`. Without a config file the defaults in `fm_config.yaml` are used. A rejected `Start` leaves a running simulation untouched; `Start` while running restarts it. |
| `ExecuteOneTimeStep(StepRequest)` | `StepRequest.simTime` is the time of this execution (**must be set**, see 5.2). `vehicles` is split by `entity_type`: `CAR` = demand; `SATELLITE` = optional, feeds the satellite filter; `UAV` = optional, positions realised by the simulator replace the FM's own (an unknown id adds a UAV). `OPERATOR` is ignored. `proceed` is ignored. A `simTime` earlier than the previous execution, or a non-finite position, gives `INVALID_ARGUMENT`; the same time again moves nothing. Replies `status = "OK"`. |
| `GetManagedHosts` | The UAVs as `Vehicle`s: `entity_type = UAV`, `objectId`, `px/py/pz`, `speed` (mean speed over the last step). `angle` is not set. The position is where the UAV is at the `simTime` of the last step. |
| `Finish` | Drops the simulation; the server keeps running and `Start` begins a new one. |
| `QueryRequest`, `SetAttribute`, `GetAttribute` | Not implemented (`UNIMPLEMENTED`). |

Before `Start` (or after `Finish`) the other RPCs return `FAILED_PRECONDITION`.

## 5. Coupling with CoSiFra

This section is based on `src/masterScenarioManager.py`, `src/baseScenarioManager.py`,
`docker/docker-compose.yml` and `example/simpleCoSimulation/sim_config.json` of the
CoSiFra copy this package was written against. The files in `integration/` are
**proposals that have not been run in a co-simulation**.

### 5.1 How the FM fits the middleware's stages

`initializeFederates` assigns each federate to a stage from its `vehicle_types`
(what it produces) and `needs_vehicle_types` (what it consumes). The FM consumes
`CAR` and produces `UAV`, so it is a **stage-2 "hybrid"** federate, like
`space_veins`. In `processNextStep` the middleware builds the FM's `StepRequest`
from the hosts collected so far and then adds the FM's `GetManagedHosts()` output
to the pool under its produced type (`UAV`).

### 5.2 What to add to CoSiFra (files in `integration/`)

| Where in CoSiFra | What | File here |
|---|---|---|
| `functional_models/uav-position-planner/` | this package | (everything outside `integration/`) |
| `src/` | scenario manager for the FM | `integration/src/uavPositionPlannerScenarioManager.py` |
| `src/masterScenarioManager.py` | import + one `elif` + set `simTime` in the step request | `integration/masterScenarioManager.patch` (apply from the CoSiFra root with `patch -p1 < ...`) |
| `docker/docker-compose.yml` | service, `depends_on`, `COSIFRA_WAIT_FOR_SERVICES` | `integration/docker-compose.service.yml` |
| `example/simpleCoSimulation/sim_config.json` | federate entry | `integration/sim_config.federate.json` |
| `example/simpleCoSimulation/uav_position_planner-config/` | FM configuration sent in `Start` | `integration/example-config/uav_position_planner-config/fm_config.yaml` |

The patch makes three changes to `masterScenarioManager.py`:

1. **Import and `elif`.** `initializeFederates` selects the manager by federate
   name and exits with "Unknown federate name" for anything else, so the new name
   `uav_position_planner` needs a manager class and one `elif`.
2. **`simTime` (required).** `_build_step_request_for_federate` currently sets only
   `proceed` and `vehicles`, so `simTime` is the proto default 0 on every call. The
   FM would then see dt = 0 at every step and **never move the UAVs**. The patch
   sets `step_request.simTime = Simulationparameter.stepLength * Simulationparameter.currentSimStep`.
   I have not checked how the other federates use `simTime` in this request.
3. Nothing else: the FM is not a "network" or "application" federate, so the
   middleware never calls `query_request()` on it, and `launchFederates` only
   starts known federates by name, so the FM is started separately (compose
   service) and `managed_externally` is `true`.

`"types": ["mobility"]` in the federate entry is a choice, not a requirement:
`initializeFederates` only branches on `"network"` and `"application"`; I have not
checked every other use of `types`.

The FM's configuration is sent in `Start`: `BaseScenarioManager.start()` zips
everything in `example/simpleCoSimulation/<configuration_file_dir>/` and sends it as
`Config.configFile`. The example config is the package default (Esch-Belval); set
`R_vu`, `theta_elev` and `playground_size_*` to the simulated scenario's values.

### 5.3 Open design decisions

- **Two producers of `UAV`.** In the example `sim_config.json`, AirMobiSim already
  declares `vehicle_types: ["UAV"]`. If both federates are active, the middleware
  merges both UAV lists (`_merge_hosts_by_entity_type` extends the list), giving
  duplicate UAVs for `veins_server` and `space_veins`. Either the FM **replaces**
  AirMobiSim as the UAV producer (simplest: set `airmobisim` to `"active": false`;
  the FM already enforces speed and climb limits), or AirMobiSim stays and the FM's
  output must be fed to it as waypoints. The latter needs a mechanism that does not
  exist today: AirMobiSim declares only `VEHICLE: ["SPEED"]` as a supported request,
  and the FM does not implement `SetAttribute`.
- **Order of hybrid federates.** Stage-2 federates run in the order they appear in
  `federates`. `space_veins` needs `UAV` positions, so the FM must be listed
  **before** it, otherwise `space_veins` gets the UAV positions one step late. But
  then the FM runs before `space_veins` has produced `SATELLITE` positions, so the
  FM receives no satellites and **skips the satellite-feasibility filter** (7.2).
  Closing that loop (FM after `space_veins`, with a one-step lag on UAV positions)
  needs a decision from whoever owns the middleware.

## 6. Configuration

Defaults are in `fm_config.yaml`. These must equal the simulator's values, or the
placements are quietly wrong:

| Key | Default | Corresponding simulator setting (space_Veins `omnetpp.ini`) |
|---|---|---|
| `R_vu` | 5000 m | `*.**.terrestrialNic[0].radio.transmitter.communicationRange` |
| `theta_elev` | 8.2 deg | `*.satelliteRadioMedium.mediumLimitCache.minElevationAngleD2S` |
| `playground_size_x/y` | 6000 / 4300 m | `*.playgroundSizeX` / `*.playgroundSizeY` |

Other keys: `grid_xy_spacing` (150 m), `altitude_levels` ([50, 100, 150] m),
`v_max_horizontal` (15 m/s), `climb_rate` (3 m/s), `window_seconds` (20),
`initial_sim_time` (0.0), and `uavs` (id and start position of each UAV).

The default start positions are `uav[0]` = (1000, 1000, 10) m and `uav[1]` =
(5000, 4000, 0) m, which are the original hard-coded positions of the space_Veins
scenario (baseline "B0"). The proposed-placement runs in space_Veins started the
UAVs at z = 50 m instead.

## 7. Known limitations and open items

1. **Not validated inside CoSiFra.** Only standalone use with `test_fm_server.py`
   (synthetic states). No end-to-end run and no comparison against the space_Veins
   numbers (joint availability) exist.
2. **Satellite filter needs satellite positions.** Without `SATELLITE` entries in
   the step request the filter is skipped (every grid point counts as feasible),
   which differs from the space_Veins runs.
3. **Coordinate frame.** `px/py` must be in OMNeT++ playground coordinates, the same
   frame as `playground_size_x/y` and the candidate grid. SUMO coordinates differ by
   an offset in Veins; the FM does not convert.
4. **Idle UAV drift.** When no reachable spot covers any car (or there are no cars),
   the tie-break picks the first grid point in reach (lowest x, then lowest y), so
   an idle UAV keeps moving toward the low-x/low-y corner instead of holding (with no
   cars: 300 m west per 20 s).
5. **Call frequency and cost.** The middleware calls every federate every step (the
   example uses `simulation_step_length` 0.1 s), so the FM would be executed at that
   rate rather than once per 20 s window. At small `dt` the UAVs fly part of the way
   and re-plan each call. The execution time per call has not been measured; if it
   matters, the FM or the middleware needs a minimum execution interval (not
   implemented).
6. **Unimplemented RPCs:** `QueryRequest`, `SetAttribute`, `GetAttribute`.
7. **Single-objective, no learning, no obstacle model** (section 1).

## 8. Licence

GPL-2.0-or-later, like CoSiFra and space_Veins (see `LICENSE`). Copyright (C) 2026
Universite Bourgogne Europe (UBOU) - 6G-TWIN project.

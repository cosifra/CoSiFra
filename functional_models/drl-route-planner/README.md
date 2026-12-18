# 6G-TWIN — DRL route planner (gRPC federate)

A coverage-aware route planner for the Esch-sur-Alzette / Belval scenario,
exposed as a **CoSiFra gRPC federate** implementing `coSim.proto`.

Ask it for a route between two road edges and it returns the sequence of SUMO
edges a teleoperated vehicle should drive. Instead of the shortest path, it
returns the path that a PPO policy chooses by trading route length against the
radio conditions predicted along the way.

Everything needed to answer a request is inside the image — the trained policy,
the coverage maps and the road network. There is nothing to mount and no SUMO
installation to provide.

---

## 1. Quick start

### What the build machine needs

| | |
|---|---|
| Docker | any recent version with BuildKit (Desktop or Engine) |
| Architecture | `linux/amd64` verified. `linux/arm64` (Apple Silicon) should work — Torch 2.5.1 and Ray 2.54.0 both publish aarch64 wheels — but it has not been tested here. |
| Network | access to `pypi.org` and `download.pytorch.org` during the build only. The running container needs no network. |
| Disk | ~2.3 GB for the image. |
| RAM | ~1.5 GB for the running container. |
| SUMO | **not required**, on the host or in the image. |

Nothing else has to be installed, mounted or downloaded: the policy, the coverage
maps and the road network are in the repository and get copied into the image.

Verified end to end on 2026-09-06: `git clone` into an empty directory, then
`docker build --no-cache` from scratch, 1 min 46 s, followed by 10/10 on the
acceptance test of section 1.1.

### Build and run

```bash
docker build -t 6gtwin/drl-route-planner:1.0 .
```

```bash
docker run -d --name 6gtwin-fm -p 50051:50051 6gtwin/drl-route-planner:1.0
```

Check that it came up:

```bash
docker logs 6gtwin-fm
```

```
Smart gRPC Server active and listening on: 0.0.0.0:50051
DRL checkpoint input: default
Resolved checkpoint path: /app/checkpoints/policy_shape_both
Coverage map: coverage_cache/giuseppe17_train25.npz
Observation layout: 71 features
Inference controls: max_steps=300, max_revisit_ratio=0.35, max_detour_ratio=3.0
```

Then verify it actually answers correctly — see the next section, it is worth
the thirty seconds.

Stop and remove it with:

```bash
docker rm -f 6gtwin-fm
```

### Why the build is reproducible

`requirements.txt` pins the direct dependencies; `constraints.txt` pins the
**complete resolved set**, transitive packages included, exactly as it was when
this image was built and tested. Without it, pip would be free to pick a newer
version of any of the forty-odd indirect dependencies, and an unchanged
Dockerfile could quietly produce a different environment months from now. RLlib
in particular serialises the policy alongside its class layout, so a Ray minor
bump is enough to make the checkpoint unrestorable.

Torch is the one exception, installed on its own line: its x86_64 wheel is
`2.5.1+cpu`, a local version that does not exist for arm64, so pinning it in the
constraints file would break the build on Apple Silicon.

### 1.1 Verify the deployment

`selftest.py` asks for ten origin-destination pairs and checks the answers are
**byte-identical** to the routes recorded during the evaluation campaign whose
KPIs were reported in D5.2.

```bash
docker exec 6gtwin-fm python selftest.py --host 127.0.0.1 --port 50051
```

```
10/10 routes reproduced exactly
PASS
```

This is a much stronger check than "the server replies". Three settings feed the
observation the policy reads — the objective weights, the episode horizon and
the feature layout — and getting any of them wrong still returns a
plausible-looking route to the right destination. Only comparison against
known-good routes catches that class of mistake.

To run it from the host instead of inside the container, install
`grpcio protobuf` in any Python 3.9+ environment and run
`python selftest.py --host localhost --port 50051` from this directory.

### 1.2 A single query

```bash
docker exec 6gtwin-fm python test_client.py \
    --host 127.0.0.1 --port 50051 \
    --start-edge=325927377#0 --dest-edge=-23977937#3
```

```
Path length: 44
Complete path: ['325927377#0', '325927377#2', '325927377#4', '223581248', ...]
```

Note the `--start-edge=` form with the equals sign: many SUMO edge IDs begin
with `-`, and without it `argparse` reads the value as another option.

---

## 2. The gRPC interface

The service implements `coSim.proto` (the CoSiFra interface). One RPC does the
real work; the others are present so the federate satisfies the contract.

| RPC | Behaviour |
|---|---|
| `GetAttribute(Request) -> Request` | **The route query.** See below. |
| `Start(Config) -> Empty` | Loads Ray and the policy. Optional but recommended: it moves the ~15 s of one-off startup out of the first route request. |
| `Finish(Empty) -> Empty` | Releases the policy. A later request reloads it. |
| `ExecuteOneTimeStep(StepRequest) -> StepReply` | Returns `status="OK"`. This federate holds no simulation clock: a route is computed on demand, not per time step. |
| `GetManagedHosts(Empty) -> VehicleList` | Empty list. The planner manages no hosts of its own. |
| `QueryRequest(Empty) -> Requests` | Empty list. The planner never initiates requests. |
| `SetAttribute(Request) -> Empty` | Accepted and ignored. |

### 2.1 Asking for a route

Send a `Request` with:

| Field | Value |
|---|---|
| `attribute` | `ROUTE` |
| `type` | `GET` |
| `category` | `VEHICLE` (not inspected, but correct) |
| `id` | your vehicle id — echoed back, useful for correlation |
| `value.stringArray.values` | `[start_edge_id, destination_edge_id]` |

The reply is a copy of the request with `value.stringArray.values` replaced by
the full route: the ordered list of SUMO edge IDs, starting with the start edge
and ending with the destination edge.

```python
import grpc, coSim_pb2, coSim_pb2_grpc

channel = grpc.insecure_channel("localhost:50051")
stub = coSim_pb2_grpc.CoSimStub(channel)

request = coSim_pb2.Request()
request.attribute = coSim_pb2.Request.ROUTE
request.type = coSim_pb2.Request.GET
request.category = coSim_pb2.Request.VEHICLE
request.id = "car[3]"
request.value.stringArray.values.extend(["325927377#0", "-23977937#3"])

route = list(stub.GetAttribute(request).value.stringArray.values)
```

The list can be written straight into a SUMO `.rou.xml` as a `<route edges="…">`.

### 2.2 Errors

| Condition | gRPC status |
|---|---|
| Start or destination edge not in `sumo/Esch-Belval.net.xml` | `NOT_FOUND` |
| Policy or coverage map failed to load | `INTERNAL` |

A request for an attribute other than `ROUTE` is echoed back unchanged.

### 2.3 Edge identifiers

Start and destination are **SUMO edge IDs** of `sumo/Esch-Belval.net.xml`, the
same network used throughout the 6G-TWIN Luxembourg scenario — for example
`325927377#0`, `-23977937#3`, `24045356#0`. Internal junction edges (IDs
beginning with `:`) are not valid inputs.

`expected_routes.json` contains ten valid origin-destination pairs to test with.
To resolve a coordinate to an edge, use SUMO's own tooling against the same
network file, for instance:

```python
import sumolib
net = sumolib.net.readNet("sumo/Esch-Belval.net.xml")
edge = net.getNeighboringEdges(x, y, r=100)[0][0].getID()
```

Coordinates are in the SUMO frame of that network. Beware that OMNeT++ mirrors
the Y axis relative to SUMO in this scenario (`y_omnet = 4186.75 - y_sumo`); if
positions come from a Simu5G module, convert before snapping.

---

## 3. Configuration

Override the command to change any of these:

```bash
docker run -d --name 6gtwin-fm -p 50051:50051 6gtwin/drl-route-planner:1.0 \
    python grpc_server.py --port 50051 --bind 0.0.0.0 \
    --coverage-map coverage_cache/giuseppe17_vm5000s_FIXED.npz
```

| Option | Default | Meaning |
|---|---|---|
| `--checkpoint` | `default` | Policy folder, or `default` for the shipped one. |
| `--coverage-map` | `coverage_cache/giuseppe17_train25.npz` | The radio map the routes are optimised against. |
| `--port` | `50051` | TCP port. |
| `--bind` | `auto` (`0.0.0.0` in the image) | Bind address. |
| `--max-steps` | `300` | Episode horizon and per-request step budget. |
| `--obs-dim` | `auto` | Observation layout; `auto` reads `obs_config.json` from the checkpoint. |
| `--max-revisit-ratio` | `0.35` | Anti-loop guard: fraction of repeated edges that triggers a shortest-path fallback. Negative disables. |
| `--max-detour-ratio` | `3.0` | Anti-loop guard: route length over shortest-path length. Negative disables. |

**`--max-steps` is not just a safety limit.** Normalised progress through the
episode is one of the features the policy reads, so changing it changes the
routes. `300` is the value used in the evaluation runs; `selftest.py` will fail
if you change it.

### 3.1 The shipped coverage maps

| File | Scenario |
|---|---|
| `giuseppe17_train25.npz` | **Default.** 16 gNodeBs at 3.585 GHz (n78), Random Forest fitted on the CBR-UL campaign. This is the map the reported KPIs were measured on. |
| `giuseppe17_vm5000s_FIXED.npz` | Same layout, earlier Random Forest, corrected coordinate frame. Kept for comparison. |
| `native.npz` | The original 5-gNodeB layout of the first project phase. Historical. |

---

## 4. What is inside

```
grpc_server.py          entry point: CLI, binding, observation-layout selection
grpc_service.py         the coSim.proto servicer
route_engine.py         inference: drives RouteEnv, restores the policy
proto_adapter.py        Request <-> (start, dest) / route translation
coSim.proto             the CoSiFra interface, as provided
coSim_pb2*.py           generated with protoc 31.1 from that file

env/                    the routing environment, shared with training
  route_env.py            pure sumolib graph walk, no SUMO process, no TraCI
  obs_builder.py          the observation — one code path for train and serve
  action_ordering.py      canonical ordering of the outgoing edges + mask
  reward.py               the objective
coverage/               coverage map: baking, caching, edge sampling
models/                 the action-masking Torch model the checkpoint needs
tools/                  build_coverage_cache.py — bake a new map
coverage_prediction/    Random Forest -> SINR/QoS grid (used only when baking)

sumo/Esch-Belval.net.xml    the road network (the coordinate frame of everything)
coverage_cache/*.npz        baked radio maps, ~250 KB each
checkpoints/policy_shape_both/
  policy_state.pkl          the trained policy
  rllib_checkpoint.json     RLlib metadata
  run_meta.json             training arguments — the objective weights are read
                            back from here at serving time
  obs_config.json           the observation width this policy expects

selftest.py             acceptance test against expected_routes.json
test_client.py          single ad-hoc query
```

### 4.1 Why there is no SUMO in the image

The routing environment walks the road graph directly through the `sumolib`
Python library. It does not launch SUMO and does not speak TraCI, so the image
installs no apt packages at all. The `.net.xml` file is the only thing needed
from the SUMO ecosystem.

### 4.2 Why the checkpoint carries its own metadata

Two observation features are derived from the objective weights, and the
observation width changed during development. Both were originally passed on the
command line, which meant a correct-looking server could quietly serve different
routes than the ones that were evaluated. `run_meta.json` and `obs_config.json`
now travel with the policy and are read at startup, and `selftest.py` fails
loudly if the combination is wrong.

---

## 5. Running without Docker

Python 3.10 is expected — the pinned Ray and Torch wheels target it.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install --index-url https://download.pytorch.org/whl/cpu \
            --extra-index-url https://pypi.org/simple torch==2.5.1
pip install -r requirements.txt
python grpc_server.py --port 50051 --bind 0.0.0.0
```

Then, in another shell, `python selftest.py`.

If you import `route_engine` directly instead of going through `grpc_server.py`,
set `ROUTE_OBS_LEGACY71=1` first: the observation layout is fixed at import time,
and `grpc_server.py` is what normally sets it from `obs_config.json`.

---

## 6. Using a different radio scenario

The policy is map-conditioned: it reads the coverage map at inference rather
than having memorised one, so a new gNodeB layout needs a new map, not
retraining — as long as the number of transmitters stays inside the 3–20 range
it was trained over.

A map is baked from two Random Forest models that predict SINR and QoS from
`(x, y)` in the coordinate frame of `sumo/Esch-Belval.net.xml`:

```bash
python tools/build_coverage_cache.py real --name my_scenario \
    --cp-model  /models/sinr_rf.pkl \
    --qos-model /models/qos_rf.pkl \
    --calibration-offset-db 0.0 \
    --model-frame omnet
```

Three things to get right:

1. **`--model-frame`.** Models fitted on Simu5G `.vec` coordinates are in the
   OMNeT frame, whose Y axis is mirrored with respect to SUMO. Passing `sumo`
   for such a model registers every road against its mirror image; the symptom
   is a coverage field that looks almost flat along the roads.
2. **The calibration offset.** It is specific to the Random Forest that produced
   the map, and the 15 dB outage threshold is applied to calibrated dB. Measure
   it against the new `.vec` rather than reusing a previous value.
3. **Do not regenerate `Esch-Belval.net.xml`.** Add gNodeBs in `omnetpp.ini` and
   keep the network file, or the coordinate frame shifts under the models.

The Random Forest pickles are not in this repository — they are hundreds of
megabytes. The baked `.npz` maps are ~250 KB, which is why those are what ships.

---

## 7. Provenance of the shipped policy

`checkpoints/policy_shape_both` was trained with PPO for 20 M steps over a pool
of one real and 48 synthetic coverage maps with 3–20 transmitters, with the
coverage, QoS and outage terms phased in over a curriculum. Full arguments are
in its `run_meta.json`.

It was validated in Simu5G against the SUMO shortest path, paired: same 20
vehicles, same origin-destination pairs, same departure times, same CBR uplink
load at 30 Mbps, same 16-gNodeB scenario — between the two runs only the
sequence of road edges changes.

| KPI (mean over 20 flows) | DRL | SUMO | Change |
|---|---:|---:|---:|
| Uplink throughput | 25.10 Mbps | 23.11 Mbps | +8.6 % |
| Mean latency | 154.6 ms | 239.8 ms | −35.5 % |
| Latency p95 | 732.6 ms | 1110.7 ms | −34.0 % |
| Packet loss | 0.163 | 0.230 | −29.0 % |
| SINR p10 | 4.90 dB | 3.25 dB | +1.65 dB |
| Time below 0 dB | 4.4 % | 6.6 % | −2.3 pts, better in 19/20 |
| Distance driven | 2709 m | 2627 m | +3.1 % |

The mechanism is worth stating because it is easy to misread: the policy does
**not** raise the mean SINR — the mean is slightly lower. It cuts the lower
tail. Those worst moments are what generate queueing and retransmissions, which
is where the p95 and the throughput come from, and it is what the objective was
built to reward (outage weight 20 against 10 for the SINR rank).

**Scope.** The policy is specific to the Esch-Belval road network: the
observation is built from that graph and the edge IDs are its own. It is not
tied to one radio layout, which is the point of section 6, but it is tied to
that map.

---

## 8. Troubleshooting

| Symptom | Cause |
|---|---|
| `observation width mismatch: the checkpoint expects N features…` | The layout selected does not match the checkpoint. The engine refuses to load rather than answering every request with a one-edge route, which is what the earlier code did. Force the right one with `--obs-dim 71` or `--obs-dim 79`. |
| `selftest.py` reports mismatches but the server answers | A setting differs from the evaluated configuration: checkpoint, coverage map, or `--max-steps`. The failure output lists them in order of likelihood. |
| `NOT_FOUND` on a query | The edge ID is not in `Esch-Belval.net.xml`, or it is an internal junction edge (`:`-prefixed). |
| First request takes ~15 s | Ray and the policy load lazily. Call `Start()` once after connecting to pay it up front. |
| Warnings about `/dev/shm` in the logs | Ray's object store falling back to disk. Harmless here — nothing is shared between workers. Silence it with `docker run --shm-size=512m`. |
| Build fails resolving `flit_core` or another build dependency | The PyTorch index is being used as the only index. Both `--index-url` and `--extra-index-url` are needed on that line; see the Dockerfile. |
| Build fails on arm64 with no matching torch distribution | Drop the `--index-url` line and install `torch==2.5.1` from PyPI instead: the aarch64 wheel there is already CPU-only. |

---

## 9. Licence

**GPL-2.0-or-later.** Full text in `LICENSE`; every source file carries an SPDX
identifier.

The choice follows the interface rather than being an independent decision:
`coSim.proto` is distributed by its author under GPL-2.0-or-later, and
`coSim_pb2.py` / `coSim_pb2_grpc.py` are generated from it. Licensing the rest
of the repository the same way keeps the whole thing coherent, and matches the
surrounding simulation stack.

| component | copyright | licence |
|---|---|---|
| route planner, environment, coverage tooling, gRPC service | Politecnico di Bari, 6G-TWIN | GPL-2.0-or-later |
| `coSim.proto` | Touhid Hossain Pritom | GPL-2.0-or-later (original header kept) |
| `coSim_pb2.py`, `coSim_pb2_grpc.py` | generated by protoc from `coSim.proto` | follows the proto |
| `sumo/Esch-Belval.net.xml` | derived from OpenStreetMap data | ODbL — attribution: © OpenStreetMap contributors |
| trained policy, coverage maps | Politecnico di Bari, 6G-TWIN | GPL-2.0-or-later |

Anything the 6G-TWIN Grant Agreement or Consortium Agreement stipulates about
the exploitation of results takes precedence over this file.

---

## 10. Contacts

Michele Marvulli, Politecnico di Bari — `m.marvulli5@phd.poliba.it`

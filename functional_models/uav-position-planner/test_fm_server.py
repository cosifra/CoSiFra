#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Universite Bourgogne Europe (UBOU) - 6G-TWIN project
"""Test suite for the FM protocol translator: a gRPC client that connects to a
RUNNING server and drives it with dump data.

    python fm_protocol_translator.py &                 # or: docker run -p 50054:50054 <image>
    python test_fm_server.py                           # localhost:50054
    python test_fm_server.py --address host:port       # other server

Every test prints what it does: a header saying what is sent and expected, then
every RPC with its INPUT and OUTPUT, CHECK lines for the computed numbers behind
the assertions, and a RESULT line. Long entity lists are shortened.

    --full     list every entity / config line instead of a short preview
    --quiet    no trace, only the unittest summary
    -k NAME    run only matching tests (any other unittest option works too)

The address can also come from $COSIM_FM_ADDRESS. Also collectable by pytest
(trace shown with `pytest -s`).
Every test starts and ends with Finish, leaving the server in the idle state.
The tests send their own configuration (R_vu = 500 m, UAVs at known positions),
so they do not depend on the server's default fm_config.yaml -- except the one
test that checks those defaults.
"""

import argparse
import contextlib
import io
import math
import os
import sys
import textwrap
import unittest
import zipfile

import grpc
from google.protobuf.empty_pb2 import Empty

from protoc_generated import coSim_pb2 as pb
from protoc_generated import coSim_pb2_grpc as pb_grpc

ADDRESS = os.environ.get("COSIM_FM_ADDRESS", "localhost:50054")
TIMEOUT_S = 30

R_VU = 500.0
CLIMB = 3.0
V_MAX = 15.0

TEST_CONFIG = f"""
R_vu: {R_VU}
theta_elev: 8.2
playground_size_x: 6000.0
playground_size_y: 4300.0
grid_xy_spacing: 150.0
altitude_levels: [50.0, 100.0, 150.0]
v_max_horizontal: {V_MAX}
climb_rate: {CLIMB}
window_seconds: 20
initial_sim_time: 0.0
uavs:
  - {{id: "uav[0]", x: 1000.0, y: 1000.0, z: 50.0}}
  - {{id: "uav[1]", x: 5000.0, y: 4000.0, z: 50.0}}
"""
START_POSITIONS = {"uav[0]": (1000.0, 1000.0, 50.0), "uav[1]": (5000.0, 4000.0, 50.0)}


# ------------------------------------------------------------------ tracing
class Trace:
    enabled = True
    full = False
    preview = 3  # entities shown per type when not --full
    _muted = 0

    @classmethod
    def active(cls):
        return cls.enabled and not cls._muted

    @classmethod
    def line(cls, text=""):
        if cls.enabled:
            print(text, flush=True)

    @classmethod
    def block(cls, label, title, body=()):
        if not cls.active():
            return
        print(f"  {label:<7} {title}", flush=True)
        for text in body:
            print(" " * 10 + text, flush=True)

    @classmethod
    @contextlib.contextmanager
    def muted(cls):
        cls._muted += 1
        try:
            yield
        finally:
            cls._muted -= 1


def num(v):
    return f"{v:.10g}"


def xyz(x, y, z):
    return f"({num(x)}, {num(y)}, {num(z)})"


def fmt_entities(vehicles):
    if not vehicles:
        return ["vehicles: (none)"]
    groups = {}
    for v in vehicles:
        groups.setdefault(v.entity_type, []).append(v)
    lines = []
    for kind in sorted(groups):
        vs = groups[kind]
        head = f"vehicles: {len(vs)} x {pb.EntityType.Name(kind)}"
        if len(vs) > 1:
            head += (
                f"   (x {num(min(v.px for v in vs))}..{num(max(v.px for v in vs))}, "
                f"y {num(min(v.py for v in vs))}..{num(max(v.py for v in vs))})"
            )
        lines.append(head)
        shown = vs if Trace.full or len(vs) <= Trace.preview else vs[: Trace.preview]
        for v in shown:
            lines.append(f"    {v.objectId:<10} {xyz(v.px, v.py, v.pz)}")
        if len(shown) < len(vs):
            lines.append(f"    ... {len(vs) - len(shown)} more (--full lists all)")
    return lines


def fmt_config(cfg):
    data = cfg.configFile
    if not data:
        return ["configFile: (empty) -> the server uses its default configuration"]
    if not zipfile.is_zipfile(io.BytesIO(data)):
        return [f"configFile: {len(data)} bytes, NOT a zip archive: {data[:40]!r}"]
    lines = []
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = [i.filename for i in zf.infolist() if not i.is_dir()]
        lines.append(f"configFile: zip with {len(names)} file(s): {', '.join(names)}")
        for name in names:
            content = zf.read(name).decode("utf-8", "replace")
            if not name.lower().endswith((".yaml", ".yml")):
                lines.append(f"  {name}: {content[:60]!r}")
            elif Trace.full:
                lines.append(f"  {name}:")
                lines += [f"    {text}" for text in content.strip().splitlines()]
            elif content.strip() == TEST_CONFIG.strip():
                lines.append(
                    f"  {name} = the test config: R_vu {num(R_VU)} m, v_max {num(V_MAX)} m/s, climb {num(CLIMB)} m/s,"
                )
                lines.append("      uavs " + ", ".join(f"{k} at {xyz(*p)}" for k, p in START_POSITIONS.items()) + ",")
                lines.append("      all other keys as in the defaults (--full prints the file)")
            else:
                # one "key: value" entry per top-level key; indented / list lines continue the previous entry
                entries = []
                for text in content.splitlines():
                    if not text.strip() or text.strip().startswith("#"):
                        continue
                    if entries and (text[0] in " \t-"):
                        entries[-1] += " " + text.strip()
                    else:
                        entries.append(text.strip())
                lines += textwrap.wrap("; ".join(entries), width=84, initial_indent=f"  {name}: ", subsequent_indent="      ")
    return lines


def fmt_message(msg):
    if isinstance(msg, Empty):
        return ["(Empty)"]
    if isinstance(msg, pb.Config):
        return fmt_config(msg)
    if isinstance(msg, pb.StepRequest):
        return [f"simTime = {num(msg.simTime)}   proceed = {msg.proceed}"] + fmt_entities(msg.vehicles)
    if isinstance(msg, pb.StepReply):
        return [f"status = {msg.status!r}"]
    if isinstance(msg, pb.VehicleList):
        lines = [f"{len(msg.vehicles)} host(s)"]
        for v in msg.vehicles:
            lines.append(
                f"  {v.objectId:<8} {pb.EntityType.Name(v.entity_type):<4} "
                f"pos = {xyz(v.px, v.py, v.pz)}   speed = {num(v.speed)} m/s"
            )
        return lines
    return str(msg).strip().splitlines()


class TracingStub:
    """Same call interface as the generated CoSimStub; prints each RPC's input and output."""

    def __init__(self, stub):
        self._stub = stub

    def __getattr__(self, rpc_name):
        rpc = getattr(self._stub, rpc_name)

        def call(request, **kwargs):
            Trace.block("INPUT", rpc_name, fmt_message(request))
            try:
                reply = rpc(request, **kwargs)
            except grpc.RpcError as e:
                Trace.block("OUTPUT", f"{rpc_name}: ERROR {e.code().name}", (e.details() or "").splitlines())
                raise
            Trace.block("OUTPUT", rpc_name, fmt_message(reply))
            return reply

        return call


# ------------------------------------------------------------------ helpers
def make_zip(files: dict) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        for name, content in files.items():
            zf.writestr(name, content)
    return buf.getvalue()


def entity(kind, object_id, x, y, z=0.0):
    return pb.Vehicle(objectId=object_id, px=x, py=y, pz=z, entity_type=kind)


def car(object_id, x, y, z=0.0):
    return entity(pb.EntityType.CAR, object_id, x, y, z)


def satellite(object_id, x, y, z):
    return entity(pb.EntityType.SATELLITE, object_id, x, y, z)


def uav(object_id, x, y, z):
    return entity(pb.EntityType.UAV, object_id, x, y, z)


def cluster(prefix, cx, cy, spread=60.0):
    """20 cars on a 5x4 lattice around (cx, cy), at most `spread` m off-centre."""
    return [
        car(f"{prefix}{i}{j}", cx + (i - 2) * spread / 2, cy + (j - 1.5) * spread / 3)
        for i in range(5)
        for j in range(4)
    ]


def step_request(sim_time, entities):
    return pb.StepRequest(proceed=True, vehicles=entities, simTime=sim_time)


def dist3d(a, b):
    return math.dist(a, b)


def pos_of(host):
    return (host.px, host.py, host.pz)


# --------------------------------------------------------------------- base
class FMTestCase(unittest.TestCase):
    channel = None
    raw_stub = None  # untraced: used for the setUp/tearDown resets
    stub = None  # traced: used by the tests

    @classmethod
    def setUpClass(cls):
        cls.channel = grpc.insecure_channel(ADDRESS)
        try:
            grpc.channel_ready_future(cls.channel).result(timeout=10)
        except grpc.FutureTimeoutError:
            cls.channel.close()
            raise RuntimeError(
                f"cannot reach the FM protocol translator at {ADDRESS}. Start it "
                f"(python fm_protocol_translator.py) or pass --address."
            )
        cls.raw_stub = pb_grpc.CoSimStub(cls.channel)
        cls.stub = TracingStub(cls.raw_stub)

    @classmethod
    def tearDownClass(cls):
        cls.channel.close()

    def setUp(self):
        self.raw_stub.Finish(Empty(), timeout=TIMEOUT_S)
        Trace.line()
        Trace.line("=" * 88)
        Trace.line(f"TEST {type(self).__name__}.{self._testMethodName}")
        if self.shortDescription():
            Trace.line("  " + self.shortDescription())
        Trace.line("-" * 88)

    def tearDown(self):
        self.raw_stub.Finish(Empty(), timeout=TIMEOUT_S)

    def note(self, text):
        """A computed fact behind an assertion, shown in the trace."""
        Trace.block("CHECK", text)

    # -- thin RPC wrappers
    def start(self, config_yaml=TEST_CONFIG):
        files = {"fm_config.yaml": config_yaml}
        return self.stub.Start(pb.Config(configFile=make_zip(files)), timeout=TIMEOUT_S)

    def step(self, sim_time, entities):
        return self.stub.ExecuteOneTimeStep(step_request(sim_time, entities), timeout=TIMEOUT_S)

    def hosts(self):
        reply = self.stub.GetManagedHosts(Empty(), timeout=TIMEOUT_S)
        return {h.objectId: h for h in reply.vehicles}

    def assertRpcError(self, code, fn, *args, **kwargs):
        with self.assertRaises(grpc.RpcError) as cm:
            fn(*args, **kwargs)
        self.assertEqual(cm.exception.code(), code, cm.exception.details())
        self.note(f"rejected with {code.name}, as expected")

    def assertAllCovered(self, cars, positions):
        worst = max(min(dist3d((c.px, c.py, c.pz), p) for p in positions) for c in cars)
        self.note(f"all {len(cars)} cars within R_vu = {num(R_VU)} m of a UAV (worst car: {worst:.0f} m)")
        self.assertLessEqual(worst, R_VU, "a car is out of range of every UAV")


# ---------------------------------------------------------------- lifecycle
class TestLifecycle(FMTestCase):
    def test_calls_before_start_are_rejected(self):
        """No simulation running: ExecuteOneTimeStep and GetManagedHosts -> FAILED_PRECONDITION."""
        self.assertRpcError(grpc.StatusCode.FAILED_PRECONDITION, self.step, 20.0, [car("c", 1, 1)])
        self.assertRpcError(
            grpc.StatusCode.FAILED_PRECONDITION, self.stub.GetManagedHosts, Empty(), timeout=TIMEOUT_S
        )

    def test_start_without_config_uses_defaults(self):
        """Start with an empty Config -> default fm_config.yaml: uav[0], uav[1] at their omnetpp.ini positions."""
        self.stub.Start(pb.Config(), timeout=TIMEOUT_S)
        hosts = self.hosts()
        # defaults of fm_config.yaml: omnetpp.ini initial positions of uav[0], uav[1]
        self.assertEqual(list(hosts), ["uav[0]", "uav[1]"])
        self.assertEqual(pos_of(hosts["uav[0]"]), (1000.0, 1000.0, 10.0))
        self.assertEqual(pos_of(hosts["uav[1]"]), (5000.0, 4000.0, 0.0))

    def test_finish_ends_the_simulation_and_start_begins_a_new_one(self):
        """Step, Finish, Start again -> calls rejected in between, then UAVs back at start and time back at 0."""
        self.start()
        self.step(20.0, cluster("a", 1250, 1000))
        moved = self.hosts()
        self.assertNotEqual(pos_of(moved["uav[0]"]), START_POSITIONS["uav[0]"])

        self.stub.Finish(Empty(), timeout=TIMEOUT_S)
        self.assertRpcError(grpc.StatusCode.FAILED_PRECONDITION, self.step, 40.0, [])
        self.assertRpcError(
            grpc.StatusCode.FAILED_PRECONDITION, self.stub.GetManagedHosts, Empty(), timeout=TIMEOUT_S
        )

        # the server is still up; a new Start gives a fresh simulation: UAVs back
        # at their initial positions and simulated time rewound to 0
        self.start()
        hosts = self.hosts()
        for uav_id, p in START_POSITIONS.items():
            self.assertEqual(pos_of(hosts[uav_id]), p)
        self.step(20.0, cluster("a", 1250, 1000))  # t=20 again would be "backwards" without the reset
        self.assertEqual(pos_of(self.hosts()["uav[0]"]), pos_of(moved["uav[0]"]))  # deterministic
        self.note("the second simulation reproduced the first one's uav[0] position")

    def test_finish_without_running_simulation_is_harmless(self):
        """Finish twice with nothing running -> OK both times."""
        self.stub.Finish(Empty(), timeout=TIMEOUT_S)
        self.stub.Finish(Empty(), timeout=TIMEOUT_S)

    def test_start_while_running_restarts(self):
        """Start again without Finish -> the simulation restarts (UAVs back at their start positions)."""
        self.start()
        self.step(20.0, cluster("a", 1250, 1000))
        self.start()
        for uav_id, p in START_POSITIONS.items():
            self.assertEqual(pos_of(self.hosts()[uav_id]), p)


# ------------------------------------------------------------- Start config
class TestStartConfig(FMTestCase):
    def test_config_zip_is_applied(self):
        """Start with a zipped YAML that defines 3 custom UAVs -> GetManagedHosts lists exactly those."""
        custom = TEST_CONFIG.split("uavs:")[0] + 'uavs:\n  - {id: "d1", x: 10.0, y: 20.0, z: 30.0}\n  - {id: "d2", x: 40.0, y: 50.0, z: 60.0}\n  - {id: "d3", x: 70.0, y: 80.0, z: 90.0}\n'
        self.start(custom)
        hosts = self.hosts()
        self.assertEqual(list(hosts), ["d1", "d2", "d3"])
        self.assertEqual(pos_of(hosts["d3"]), (70.0, 80.0, 90.0))

    def test_partial_config_is_overlaid_on_defaults(self):
        """Start with a YAML holding only `R_vu: 800` -> accepted, other settings (incl. the 2 UAVs) from the defaults."""
        self.stub.Start(pb.Config(configFile=make_zip({"fm_config.yaml": "R_vu: 800\n"})), timeout=TIMEOUT_S)
        self.assertEqual(list(self.hosts()), ["uav[0]", "uav[1]"])

    def test_config_inside_a_folder_and_other_names(self):
        """Zip with cfg/my.yml (+ an unrelated txt file) -> the single YAML file is found and used."""
        self.stub.Start(pb.Config(configFile=make_zip({"cfg/my.yml": TEST_CONFIG, "cfg/readme.txt": "x"})), timeout=TIMEOUT_S)
        self.assertEqual(pos_of(self.hosts()["uav[0]"]), START_POSITIONS["uav[0]"])

    def test_invalid_configs_are_rejected(self):
        """Ten broken configs (bad zip, no/ambiguous YAML, syntax error, typo'd key, bad values) -> INVALID_ARGUMENT each."""
        cases = {
            "not a zip": b"this is not a zip archive",
            "zip without yaml": make_zip({"notes.txt": "nothing here"}),
            "two ambiguous yaml files": make_zip({"a.yaml": "R_vu: 1\n", "b.yaml": "R_vu: 2\n"}),
            "yaml syntax error": make_zip({"fm_config.yaml": "R_vu: [unclosed\n"}),
            "yaml is not a mapping": make_zip({"fm_config.yaml": "- 1\n- 2\n"}),
            "unknown key (typo)": make_zip({"fm_config.yaml": "R_uv: 800\n"}),
            "negative range": make_zip({"fm_config.yaml": "R_vu: -5\n"}),
            "non-numeric value": make_zip({"fm_config.yaml": "R_vu: far\n"}),
            "empty altitude list": make_zip({"fm_config.yaml": "altitude_levels: []\n"}),
            "duplicate uav ids": make_zip(
                {"fm_config.yaml": 'uavs:\n  - {id: a, x: 0, y: 0, z: 0}\n  - {id: a, x: 1, y: 1, z: 1}\n'}
            ),
        }
        for name, data in cases.items():
            with self.subTest(name):
                Trace.line(f"  case: {name}")
                self.assertRpcError(
                    grpc.StatusCode.INVALID_ARGUMENT, self.stub.Start, pb.Config(configFile=data), timeout=TIMEOUT_S
                )

    def test_rejected_start_leaves_running_simulation_intact(self):
        """Running simulation + a Start with a garbage config -> rejected, UAV positions unchanged."""
        self.start()
        self.step(20.0, cluster("a", 1250, 1000))
        before = {k: pos_of(v) for k, v in self.hosts().items()}
        self.assertRpcError(
            grpc.StatusCode.INVALID_ARGUMENT, self.stub.Start, pb.Config(configFile=b"garbage"), timeout=TIMEOUT_S
        )
        self.assertEqual({k: pos_of(v) for k, v in self.hosts().items()}, before)
        self.note("UAV positions after the rejected Start are identical to those before it")


# ------------------------------------------------------ ExecuteOneTimeStep
class TestExecuteOneTimeStep(FMTestCase):
    def test_uavs_move_to_cover_the_cars(self):
        """One 20-car cluster near each UAV, step at t=20 -> each UAV ends within R_vu of its cluster."""
        # one cluster near each UAV's start, both within one 20 s window of flight
        a = cluster("a", 1250, 1000)
        b = cluster("b", 4850, 3900)
        self.start()
        reply = self.step(20.0, a + b)
        self.assertEqual(reply.status, "OK")

        hosts = self.hosts()
        self.assertAllCovered(a, [pos_of(hosts["uav[0]"])])
        self.assertAllCovered(b, [pos_of(hosts["uav[1]"])])

    def test_moves_respect_flight_limits_for_the_elapsed_time(self):
        """Step at t=7 (7 s after the start) -> no UAV moves more than 15 m/s horizontally or 3 m/s vertically x 7 s."""
        self.start()
        self.step(7.0, cluster("a", 1250, 1000))  # dt = 7 s since the start at t=0
        for uav_id, h in self.hosts().items():
            horizontal = math.hypot(h.px - START_POSITIONS[uav_id][0], h.py - START_POSITIONS[uav_id][1])
            vertical = abs(h.pz - START_POSITIONS[uav_id][2])
            self.note(
                f"{uav_id}: moved {horizontal:.1f} m horizontally (limit {V_MAX * 7:.0f}), "
                f"{vertical:.1f} m vertically (limit {CLIMB * 7:.0f})"
            )
            self.assertLessEqual(horizontal, V_MAX * 7 + 1e-6, uav_id)
            self.assertLessEqual(vertical, CLIMB * 7 + 1e-6, uav_id)

    def test_short_calls_keep_making_progress(self):
        """Step every second for 40 s with cars out of range at the start -> the UAV flies to them and covers them."""
        cars = cluster("a", 1600, 1000)  # ~600 m east of uav[0]: out of range until it flies there
        self.start()
        previous = START_POSITIONS["uav[0]"]
        self.assertTrue(
            any(dist3d((c.px, c.py, c.pz), previous) > R_VU for c in cars), "setup: cars must start uncovered"
        )
        self.note(f"setup: uav[0] starts at {xyz(*previous)}, cars are out of its range")
        Trace.line("  (the 40 x [ExecuteOneTimeStep + GetManagedHosts] calls are not listed; uav[0] every 5 s:)")
        with Trace.muted():
            for t in range(1, 41):
                self.step(float(t), cars)
                current = pos_of(self.hosts()["uav[0]"])
                self.assertLessEqual(math.hypot(current[0] - previous[0], current[1] - previous[1]), V_MAX + 1e-6)
                previous = current
                if t % 5 == 0:
                    Trace.line(f"    t = {t:>2} s   uav[0] at {xyz(*current)}")
        self.assertAllCovered(cars, [previous])

    def test_long_gap_lets_uavs_fly_far(self):
        """Cars ~2.9 km away, next step only at t=1000 -> 1000 s x 15 m/s of reach, UAVs get there."""
        far = cluster("f", 3000, 2150)  # ~2.9 km from either start: unreachable in 20 s
        self.start()
        self.step(1000.0, far)  # 1000 s * 15 m/s = 15 km of reach
        positions = [pos_of(h) for h in self.hosts().values()]
        self.assertAllCovered(far, positions)

    def test_same_time_twice_moves_nothing(self):
        """Two steps at the same simTime -> the second changes nothing and reports speed 0."""
        cars = cluster("a", 1250, 1000)
        self.start()
        self.step(20.0, cars)
        before = {k: pos_of(v) for k, v in self.hosts().items()}
        self.step(20.0, cars)
        after = self.hosts()
        self.assertEqual({k: pos_of(v) for k, v in after.items()}, before)
        self.assertTrue(all(h.speed == 0 for h in after.values()))
        self.note("positions identical before/after the repeated step; speeds are 0")

    def test_time_must_not_go_backwards_or_be_invalid(self):
        """simTime 10 after 20, NaN, inf -> INVALID_ARGUMENT; a later valid step still works."""
        self.start()
        self.step(20.0, [])
        self.assertRpcError(grpc.StatusCode.INVALID_ARGUMENT, self.step, 10.0, [])
        self.assertRpcError(grpc.StatusCode.INVALID_ARGUMENT, self.step, float("nan"), [])
        self.assertRpcError(grpc.StatusCode.INVALID_ARGUMENT, self.step, float("inf"), [])
        self.step(30.0, [])  # a rejected step does not poison the simulation

    def test_non_finite_position_is_rejected(self):
        """A car with x = NaN -> INVALID_ARGUMENT."""
        self.start()
        self.assertRpcError(grpc.StatusCode.INVALID_ARGUMENT, self.step, 20.0, [car("bad", float("nan"), 0)])

    def test_no_cars_is_fine(self):
        """A step with an empty vehicle list -> OK, still 2 UAVs."""
        self.start()
        self.assertEqual(self.step(20.0, []).status, "OK")
        self.assertEqual(len(self.hosts()), 2)

    def test_satellites_are_consumed(self):
        """Satellite below the horizon -> UAVs hold position; overhead satellite -> UAVs go cover the cars."""
        cars = cluster("a", 1250, 1000)
        # below the horizon from everywhere: no grid point is satellite-feasible, UAVs hold position
        Trace.line("  part 1: a satellite below the horizon (z = -1000 m)")
        self.start()
        self.step(20.0, cars + [satellite("below", 3000, 2150, -1000.0)])
        held = self.hosts()
        for uav_id, p in START_POSITIONS.items():
            self.assertEqual(pos_of(held[uav_id]), p, uav_id)
        self.note("both UAVs stayed at their start positions")

        # an overhead satellite makes every point feasible: UAVs go cover the cars
        Trace.line("  part 2: a satellite overhead (z = 780 km)")
        self.start()
        self.step(20.0, cars + [satellite("above", 3000, 2150, 780_000.0)])
        self.assertAllCovered(cars, [pos_of(self.hosts()["uav[0]"])])

    def test_uav_positions_reported_by_the_simulator_are_used(self):
        """Step at t=0 that reports uav[0] at (2000,2000,100) and a new UAV 'extra' -> GetManagedHosts shows them."""
        self.start()
        self.step(0.0, [uav("uav[0]", 2000, 2000, 100), uav("extra", 10, 20, 30), car("c", 1, 1)])
        hosts = self.hosts()  # dt = 0: nobody moves, so the reported positions are visible as they are
        self.assertEqual(pos_of(hosts["uav[0]"]), (2000.0, 2000.0, 100.0))
        self.assertEqual(pos_of(hosts["uav[1]"]), START_POSITIONS["uav[1]"])
        self.assertEqual(pos_of(hosts["extra"]), (10.0, 20.0, 30.0))
        self.note("uav[0] overridden, 'extra' registered, uav[1] untouched")

    def test_other_entity_types_are_ignored(self):
        """Same cars with and without an OPERATOR entity -> identical UAV positions."""
        cars = cluster("a", 1250, 1000)
        self.start()
        self.step(20.0, cars + [entity(pb.EntityType.OPERATOR, "op", 1250, 1000)])
        with_operator = {k: pos_of(v) for k, v in self.hosts().items()}
        self.start()
        self.step(20.0, cars)
        self.assertEqual({k: pos_of(v) for k, v in self.hosts().items()}, with_operator)
        self.note("UAV positions are identical with and without the OPERATOR entity")


# ------------------------------------------------------- GetManagedHosts
class TestGetManagedHosts(FMTestCase):
    def test_output_format(self):
        """After a step, every host is a UAV inside the 6000 x 4300 m playground at a candidate altitude."""
        self.start()
        self.step(20.0, cluster("a", 1250, 1000) + cluster("b", 4850, 3900))
        hosts = self.hosts()
        self.assertEqual(set(hosts), {"uav[0]", "uav[1]"})
        for uav_id, h in hosts.items():
            self.assertEqual(h.entity_type, pb.EntityType.UAV, uav_id)
            self.assertTrue(0 <= h.px <= 6000 and 0 <= h.py <= 4300, f"{uav_id} outside the playground")
            self.assertIn(h.pz, (50.0, 100.0, 150.0), f"{uav_id} not at a candidate altitude")
            self.assertLessEqual(h.speed, math.hypot(V_MAX, CLIMB) + 1e-6)
        self.note("both hosts are UAVs, inside the playground, at altitudes 50/100/150 m, speed <= 15.3 m/s")

    def test_speed_is_displacement_over_elapsed_time(self):
        """Speed reported after a 20 s step = distance from the start position / 20."""
        self.start()
        self.step(20.0, cluster("a", 1250, 1000))
        for uav_id, h in self.hosts().items():
            expected = dist3d(pos_of(h), START_POSITIONS[uav_id]) / 20.0
            self.note(f"{uav_id}: reported {num(h.speed)} m/s, distance / 20 s = {num(expected)} m/s")
            self.assertAlmostEqual(h.speed, expected, places=9, msg=uav_id)

    def test_positions_persist_between_steps(self):
        """Reading twice changes nothing; a second step with the same (already covered) cars keeps them covered."""
        cars = cluster("a", 1250, 1000)
        self.start()
        self.step(20.0, cars)
        first = {k: pos_of(v) for k, v in self.hosts().items()}
        self.assertEqual({k: pos_of(v) for k, v in self.hosts().items()}, first)  # reading does not move them
        self.step(40.0, cars)  # already covered: stays covered
        self.assertAllCovered(cars, [pos_of(self.hosts()["uav[0]"])])


# ------------------------------------------------------------------- runner
def load_tests(loader, tests, pattern):
    """Run the groups in lifecycle order instead of unittest's alphabetical class order."""
    suite = unittest.TestSuite()
    for case in (TestLifecycle, TestStartConfig, TestExecuteOneTimeStep, TestGetManagedHosts):
        suite.addTests(loader.loadTestsFromTestCase(case))
    return suite


class TracedResult(unittest.TextTestResult):
    """Prints a RESULT line under each test's trace instead of unittest's dots."""

    def startTest(self, test):
        unittest.TestResult.startTest(self, test)

    @staticmethod
    def _first_line(err):
        text = str(err[1]).strip()
        return text.splitlines()[0] if text else err[0].__name__

    def addSuccess(self, test):
        unittest.TestResult.addSuccess(self, test)
        Trace.block("RESULT", "PASS")

    def addFailure(self, test, err):
        unittest.TestResult.addFailure(self, test, err)
        Trace.block("RESULT", f"FAIL - {self._first_line(err)}")

    def addError(self, test, err):
        unittest.TestResult.addError(self, test, err)
        Trace.block("RESULT", f"ERROR - {self._first_line(err)}")

    def addSubTest(self, test, subtest, err):
        unittest.TestResult.addSubTest(self, test, subtest, err)
        label = getattr(subtest, "_subDescription", subtest.__str__)()
        Trace.block("SUBTEST", f"{label}: " + ("PASS" if err is None else f"FAIL - {self._first_line(err)}"))


def main():
    global ADDRESS
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--address", default=ADDRESS)
    parser.add_argument("--full", action="store_true")
    parser.add_argument("--quiet", action="store_true")
    known, rest = parser.parse_known_args()
    ADDRESS = known.address
    Trace.full = known.full
    Trace.enabled = not known.quiet

    runner = unittest.TextTestRunner(
        stream=sys.stdout, verbosity=2 if Trace.enabled else 1,
        resultclass=TracedResult if Trace.enabled else unittest.TextTestResult,
    )
    unittest.main(argv=[sys.argv[0]] + rest, testRunner=runner)


if __name__ == "__main__":
    main()

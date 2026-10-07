#!/usr/bin/env python3
"""FastAPI backend for the COSIFRA dashboard.

Bridges the browser-based dashboard to the local filesystem and Docker:
  - reads/writes example/simpleCoSimulation/sim_config.json (federate "active" flags)
  - ensures the docker-compose stack is up and streams `run_middleware.py`
    inside the `cosifra_middleware` container over `docker exec`
  - forwards the middleware's stdout/stderr to the dashboard terminal via websocket

Run with: poetry run uvicorn dashboard_server:app --reload --port 8000
"""
import asyncio
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import asdict
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree as ET

from fastapi import FastAPI, File, Form, HTTPException, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import scenario_manager

# The gRPC stubs shipped with the co-simulation middleware are treated as
# namespace packages here. Adding the workspace root to sys.path lets us
# reuse them to poll the SUMO/AirMobiSim translator containers for live
# entity positions without regenerating a second copy.
_WORKSPACE_ROOT = Path(__file__).resolve().parent
if str(_WORKSPACE_ROOT) not in sys.path:
    sys.path.insert(0, str(_WORKSPACE_ROOT))

import grpc  # noqa: E402
from cosim_middleware.protoc_generated import coSim_pb2_grpc  # noqa: E402
from google.protobuf.empty_pb2 import Empty  # noqa: E402
from pyproj import Transformer  # noqa: E402

ROOT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = ROOT_DIR / "example" / "simpleCoSimulation" / "sim_config.json"
COMPOSE_FILE = ROOT_DIR / "docker" / "docker-compose.yml"

# Per-federate scenario files live under `example/simpleCoSimulation/<name>-config/`.
# The dashboard reads them to compute entity counts (vehicles, UAVs, satellites, gNBs).
EXAMPLE_DIR = ROOT_DIR / "example" / "simpleCoSimulation"
SUMO_CFG_DIR = EXAMPLE_DIR / "sumo-config"
SUMO_CFG_PATH = SUMO_CFG_DIR / "erlangen.sumo.cfg"
SUMO_NET_PATH = SUMO_CFG_DIR / "erlangen.net.xml"
AIRMOBISIM_CONFIG_PATH = EXAMPLE_DIR / "airmobisim-config" / "simulation.config"
SPACE_VEINS_INI_PATH = EXAMPLE_DIR / "space_veins-config" / "omnetpp.ini"
VEINS_SERVER_INI_PATH = EXAMPLE_DIR / "veins_server-config" / "omnetpp.ini"

# The satellite TLE file did not move with the config split; it still lives in
# the space_veins example directory shipped with the framework.
SPACE_VEINS_SAT_PATH = ROOT_DIR / "lib" / "space_veins" / "examples" / "space_veins" / "space_Veins-1.txt"

# Where to look for the TLE file referenced by omnetpp.ini's pathToTleFile
# option (usually just a filename like "demosat.txt"). Checked in order.
SPACE_VEINS_TLE_SEARCH_DIRS = [
    SPACE_VEINS_INI_PATH.parent,
    ROOT_DIR / "lib" / "space_veins" / "examples" / "veins",
    ROOT_DIR / "lib" / "space_veins" / "examples" / "space_veins",
]

LOG_LINE_RE = re.compile(r"^(DEBUG|INFO|WARNING|ERROR|CRITICAL):\s?(.*)$")
MAX_LOG_LINES = 2000

# Maps sim_config.json federate names to the docker-compose container that runs them.
# Every card on the dashboard is backed by a container we query via `docker stats`,
# including the middleware itself (`cosifra_middleware`) and the application
# protocol translator (`application_translator`).
FEDERATE_CONTAINERS = {
    "sumo": "sumo_translator",
    "airmobisim": "airmobisim_translator",
    "veins_server": "veins_translator",
    "space_veins": "space_veins_translator",
    "application": "application_translator",
    "cosifra": "cosifra_middleware",
}
CONTAINER_FEDERATES = {v: k for k, v in FEDERATE_CONTAINERS.items()}

# `cosifra` and `application` show up on the dashboard as metrics cards, but only
# actual federates in sim_config.json can be toggled active/inactive.
NON_FEDERATE_KEYS = {"cosifra", "application"}

# Host loopback by default; overridden to compose service names (e.g.
# sumo_translator:50051) when the backend itself runs as a container.
SUMO_GRPC_ENDPOINT = os.environ.get("SUMO_GRPC_ENDPOINT", "127.0.0.1:50051")
AIRMOBISIM_GRPC_ENDPOINT = os.environ.get("AIRMOBISIM_GRPC_ENDPOINT", "127.0.0.1:50053")

# How often the streamer polls each federate for a fresh position snapshot.
# 4 Hz is smooth on the map and light on the sim (~1 % translator CPU).
ENTITY_STREAM_INTERVAL = 0.25

# Fallback projection metadata for Erlangen, used if erlangen.net.xml cannot
# be parsed. The values match what SUMO's netconvert wrote into the shipped
# scenario so the map still centres correctly.
FALLBACK_SUMO_PROJ = "+proj=utm +zone=32 +ellps=WGS84 +datum=WGS84 +units=m +no_defs"
FALLBACK_SUMO_NET_OFFSET = (0.0, 0.0)
FALLBACK_SUMO_CONV_BOUNDARY = (644465.09, 5491786.25, 647071.55, 5494795.98)
FALLBACK_SUMO_ORIG_BOUNDARY = (10.998195, 49.560791, 11.034775, 49.587847)

MIDDLEWARE_CONTAINER = "cosifra_middleware"
MIDDLEWARE_CMD = [
    "poetry",
    "--directory", "/workspace/co_sim_framework",
    "run", "python", "run_middleware.py",
    "--config", "example/simpleCoSimulation/sim_config.json",
]

EMPTY_METRICS = {"available": False, "cpu_percent": 0.0, "mem_percent": 0.0, "mem_used_mb": 0.0, "net_kbps": 0.0}

_SIZE_UNITS = {
    "B": 1, "kB": 1000, "KB": 1000, "KiB": 1024,
    "MB": 1000 ** 2, "MiB": 1024 ** 2,
    "GB": 1000 ** 3, "GiB": 1024 ** 3,
    "TB": 1000 ** 4, "TiB": 1024 ** 4,
}
_SIZE_RE = re.compile(r"([0-9.]+)\s*([a-zA-Z]+)")
# `docker stats` always emits cursor-control codes around each line to redraw
# its live table, even when stdout isn't a TTY. Strip them before parsing.
_ANSI_RE = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")


def _parse_size(token: str) -> float:
    match = _SIZE_RE.match(token.strip())
    if not match:
        return 0.0
    value, unit = match.groups()
    return float(value) * _SIZE_UNITS.get(unit, 1)


def _parse_percent(token: str) -> float:
    try:
        return float(token.strip().rstrip("%"))
    except (ValueError, AttributeError):
        return 0.0


class NetRateTracker:
    """Derives KB/s from cumulative byte counters.

    Docker stats reports cumulative totals, not rates, and often emits several
    identical samples per second; recomputing on every line mostly yields zero
    and the dashboard flickers. We therefore sample at most once per
    MIN_INTERVAL and keep an EMA so HTTP polls read a stable value.
    """

    MIN_INTERVAL = 0.8
    EMA_ALPHA = 0.4
    IDLE_DECAY = 0.7

    def __init__(self):
        self._prev: dict[str, tuple[float, float]] = {}
        self._kbps: dict[str, float] = {}

    def update(self, key: str, total_bytes: float, now: float | None = None) -> float:
        now = now or time.monotonic()
        prev = self._prev.get(key)
        if prev is None:
            self._prev[key] = (now, total_bytes)
            self._kbps[key] = 0.0
            return 0.0

        prev_t, prev_total = prev
        dt = now - prev_t
        instant = 0.0
        if dt >= self.MIN_INTERVAL:
            if total_bytes >= prev_total:
                instant = (total_bytes - prev_total) / dt / 1024
            self._prev[key] = (now, total_bytes)

        ema = self._kbps.get(key, 0.0)
        if instant > 0:
            ema = ema * (1 - self.EMA_ALPHA) + instant * self.EMA_ALPHA
        elif dt >= self.MIN_INTERVAL:
            ema *= self.IDLE_DECAY
        self._kbps[key] = ema
        return ema

    def reset(self, key: str | None = None):
        if key is None:
            self._prev.clear()
            self._kbps.clear()
        else:
            self._prev.pop(key, None)
            self._kbps.pop(key, None)


app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ToggleRequest(BaseModel):
    active: bool


async def _docker_container_running(name: str) -> bool:
    """True iff a docker container with this exact name is currently running."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "docker", "ps", "--format", "{{.Names}}", "--filter", f"name=^{name}$",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
    except FileNotFoundError:
        return False
    stdout, _ = await proc.communicate()
    return name in stdout.decode(errors="replace").splitlines()


async def _missing_federate_containers() -> list[str]:
    """Return the compose-service names whose containers are not currently running.

    application_translator and airmobisim_translator exit cleanly at the end
    of every simulation (they are bounded federates that terminate when their
    scenario finishes), so we cannot assume a full stack just because the
    middleware container is still sleeping. Every federate container is checked
    independently so `_ensure_stack_up` can decide whether to re-run `up -d`.
    """
    missing: list[str] = []
    for compose_service, container in FEDERATE_CONTAINERS.items():
        if not await _docker_container_running(container):
            missing.append(compose_service)
    return missing


# OMNeT-backed federates keep their translator process alive across runs, but
# a crashed `opp_run` leaves zombie children and stale pending V2V/V2S messages
# in the translator. The next Start then hits "Sender module not found for
# flow0.0" → exit(1) → "Socket closed" on QueryRequest. Force-recreating these
# services (plus the bounded mobility/app translators) on every Start clears
# that state. SUMO and the middleware stay up — they do not accumulate zombies.
STATEFUL_FEDERATE_SERVICES = (
    "veins_server",
    "space_veins",
    "application",
    "airmobisim",
)


async def _recreate_stateful_federates() -> tuple[bool, str]:
    """Force-recreate OMNeT / application / airmobisim containers before a run."""
    try:
        proc = await asyncio.create_subprocess_exec(
            "docker", "compose", "-f", str(COMPOSE_FILE),
            "up", "-d", "--force-recreate", *STATEFUL_FEDERATE_SERVICES,
            cwd=str(ROOT_DIR),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
    except FileNotFoundError:
        return False, "docker CLI not found on PATH"
    stdout, _ = await proc.communicate()
    output = stdout.decode(errors="replace").strip()
    if proc.returncode != 0:
        return False, (
            f"'docker compose up --force-recreate' failed "
            f"(code {proc.returncode}):\n{output}"
        )
    return True, "recreated stateful federates"


# Runs inside cosifra_middleware to poll every translator's gRPC port on the
# docker compose network. Kept as a module-level constant so the docker-exec
# invocation stays a single call, avoiding one exec per second per federate.
_WAIT_FOR_GRPC_SCRIPT = """
import socket, sys, time
targets = [
    ('sumo', 50051),
    ('airmobisim', 50053),
    ('veins_server', 50052),
    ('space_veins', 50056),
    ('application', 50055),
]
deadline = time.monotonic() + {timeout}
pending = list(targets)
while pending and time.monotonic() < deadline:
    still = []
    for host, port in pending:
        s = socket.socket()
        s.settimeout(1.0)
        try:
            s.connect((host, port))
            s.close()
        except Exception:
            still.append((host, port))
    pending = still
    if pending:
        time.sleep(1.0)
if pending:
    sys.stderr.write('pending: ' + ', '.join('{{}}:{{}}'.format(h, p) for h, p in pending))
    sys.exit(1)
sys.exit(0)
"""


async def _wait_for_translator_grpc_ports(timeout_s: float = 60) -> tuple[bool, str]:
    """Wait until every translator accepts a TCP connection on its gRPC port.

    `docker compose up -d` returns as soon as the container process starts,
    which is well before the translator's gRPC server has bound its port. If
    run_middleware.py opens its gRPC channels in that window it fails outright
    (StatusCode.UNAVAILABLE), so we ping every port from inside the middleware
    container before returning.
    """
    if not await _docker_container_running(MIDDLEWARE_CONTAINER):
        return False, f"'{MIDDLEWARE_CONTAINER}' is not running"
    script = _WAIT_FOR_GRPC_SCRIPT.format(timeout=int(timeout_s))
    try:
        proc = await asyncio.create_subprocess_exec(
            "docker", "exec", MIDDLEWARE_CONTAINER, "python3", "-c", script,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
    except FileNotFoundError:
        return False, "docker CLI not found on PATH"
    _, stderr = await proc.communicate()
    if proc.returncode != 0:
        detail = stderr.decode(errors="replace").strip() or "grpc ports not reachable"
        return False, f"translator gRPC endpoints not ready: {detail}"
    return True, "all translator gRPC endpoints reachable"


async def _ensure_stack_up() -> tuple[bool, str]:
    """Ensure every compose service is running and its gRPC port is listening.

    Called from `SimulationProcess.start` so a user can hit Start in the UI
    without first running `docker compose up -d` on the CLI. Returns
    (success, message). If `docker` or the compose file is missing we surface
    the failure to the caller instead of silently trying to `docker exec`.
    """
    if not COMPOSE_FILE.exists():
        return False, f"docker-compose file not found at {COMPOSE_FILE}"

    # Always wipe OMNeT/application state left by a previous run (zombie
    # opp_run children, queued V2V messages). Cheap relative to a failed
    # simulation and avoids the intermittent "Socket closed" crash.
    ok, detail = await _recreate_stateful_federates()
    if not ok:
        return False, detail

    missing = await _missing_federate_containers()
    if missing:
        try:
            proc = await asyncio.create_subprocess_exec(
                "docker", "compose", "-f", str(COMPOSE_FILE), "up", "-d",
                cwd=str(ROOT_DIR),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,
            )
        except FileNotFoundError:
            return False, "docker CLI not found on PATH"

        stdout, _ = await proc.communicate()
        output = stdout.decode(errors="replace").strip()

        if proc.returncode != 0:
            return False, f"'docker compose up -d' failed (code {proc.returncode}):\n{output}"

        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            still_missing = await _missing_federate_containers()
            if not still_missing:
                break
            await asyncio.sleep(0.5)
        else:
            return False, (
                f"containers still missing after 30s: {', '.join(still_missing)}"
            )

    ok, detail = await _wait_for_translator_grpc_ports(timeout_s=90)
    if not ok:
        return False, detail
    return True, "docker stack ready"


class SimulationProcess:
    """Runs `run_middleware.py` inside the cosifra_middleware container.

    The middleware lives in a container, so we shell into `cosifra_middleware`
    via `docker exec` and stream its stdout. Stopping is implemented by
    SIGTERM'ing the python process inside the container (via `docker exec ...
    pkill`), because SIGTERM'ing the `docker exec` client on the host is not
    forwarded across the container boundary.
    """

    def __init__(self):
        self.process: Optional[asyncio.subprocess.Process] = None
        self.log_buffer: list[dict] = []
        self.subscribers: set[WebSocket] = set()
        self._user_requested_stop = False
        self._current_run_id: Optional[str] = None

    @property
    def running(self) -> bool:
        return self.process is not None and self.process.returncode is None

    async def start(self):
        if self.running:
            raise RuntimeError("Simulation is already running")
        self.log_buffer = []
        self._user_requested_stop = False

        ok, message = await _ensure_stack_up()
        await self._broadcast({"type": "log", "level": "INFO", "text": message})
        if not ok:
            await self._broadcast({
                "type": "finished",
                "exit_code": -1,
                "user_requested": False,
            })
            await self._broadcast({"type": "status", "running": False})
            raise RuntimeError(message)

        self._current_run_id = scenario_manager.record_run_start()
        entity_streamer.reload_projection()

        self.process = await asyncio.create_subprocess_exec(
            "docker", "exec", MIDDLEWARE_CONTAINER, *MIDDLEWARE_CMD,
            cwd=str(ROOT_DIR),
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        asyncio.create_task(self._read_output())
        entity_streamer.start()

    async def _read_output(self):
        process = self.process
        async for raw_line in process.stdout:
            line = raw_line.decode(errors="replace").rstrip("\n")
            if not line:
                continue
            match = LOG_LINE_RE.match(line)
            if match:
                entry = {"type": "log", "level": match.group(1), "text": match.group(2)}
            else:
                entry = {"type": "log", "level": "INFO", "text": line}
            await self._broadcast(entry)
        returncode = await process.wait()
        await self._broadcast({"type": "log", "level": "INFO", "text": f"Simulation process exited with code {returncode}"})
        if self.process is process:
            self.process = None

        if self._current_run_id is not None:
            status = "stopped" if self._user_requested_stop else ("finished" if returncode == 0 else "failed")
            scenario_manager.record_run_end(self._current_run_id, status, returncode)
            self._current_run_id = None

        # Stop the entity poller so it doesn't spam RPC errors after the
        # federate containers idle out with no scenario loaded.
        await entity_streamer.stop()
        await self._broadcast({
            "type": "finished",
            "exit_code": returncode,
            "user_requested": self._user_requested_stop,
        })
        await self._broadcast({"type": "status", "running": self.running})

    async def _broadcast(self, message: dict):
        if message.get("type") == "log":
            self.log_buffer.append(message)
            if len(self.log_buffer) > MAX_LOG_LINES:
                self.log_buffer.pop(0)
        dead = []
        for ws in list(self.subscribers):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.subscribers.discard(ws)

    async def stop(self):
        if not self.running:
            return
        self._user_requested_stop = True

        # SIGTERM the middleware inside the container, then SIGKILL if it
        # doesn't exit within 10s. `docker exec ... pkill` matches by
        # cmdline substring so it hits both the poetry launcher and the
        # underlying python process.
        try:
            await asyncio.create_subprocess_exec(
                "docker", "exec", MIDDLEWARE_CONTAINER,
                "pkill", "-TERM", "-f", "run_middleware.py",
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
        except FileNotFoundError:
            pass

        try:
            await asyncio.wait_for(self.process.wait(), timeout=10)
        except asyncio.TimeoutError:
            try:
                await asyncio.create_subprocess_exec(
                    "docker", "exec", MIDDLEWARE_CONTAINER,
                    "pkill", "-KILL", "-f", "run_middleware.py",
                    stdout=asyncio.subprocess.DEVNULL,
                    stderr=asyncio.subprocess.DEVNULL,
                )
            except FileNotFoundError:
                pass
            try:
                self.process.kill()
            except ProcessLookupError:
                pass
            await self.process.wait()


simulation = SimulationProcess()


def _load_sumo_projection() -> dict:
    """Extract UTM projection + boundary metadata from erlangen.net.xml.

    Returned dict has the exact shape the frontend needs to draw a map:
      proj:  proj4 string (goes into pyproj.Transformer)
      offset:      (x, y) subtracted from TraCI positions before projection
      conv_bbox:   (x_min, y_min, x_max, y_max) SUMO scene in projected units
      orig_bbox:   (lon_min, lat_min, lon_max, lat_max) same corners in WGS84
      center:      (lat, lon) of the SUMO scene centre — dashboard map centre
    """
    try:
        tree = ET.parse(SUMO_NET_PATH)
        loc = tree.getroot().find("location")
        proj = loc.get("projParameter") or FALLBACK_SUMO_PROJ
        off_x, off_y = [float(v) for v in (loc.get("netOffset") or "0,0").split(",")]
        conv = tuple(float(v) for v in (loc.get("convBoundary") or "").split(","))
        orig = tuple(float(v) for v in (loc.get("origBoundary") or "").split(","))
        if len(conv) != 4:
            conv = FALLBACK_SUMO_CONV_BOUNDARY
        if len(orig) != 4:
            orig = FALLBACK_SUMO_ORIG_BOUNDARY
    except (OSError, ET.ParseError, ValueError, AttributeError):
        proj = FALLBACK_SUMO_PROJ
        off_x, off_y = FALLBACK_SUMO_NET_OFFSET
        conv = FALLBACK_SUMO_CONV_BOUNDARY
        orig = FALLBACK_SUMO_ORIG_BOUNDARY

    center_lon = (orig[0] + orig[2]) / 2
    center_lat = (orig[1] + orig[3]) / 2
    return {
        "proj": proj,
        "offset": (off_x, off_y),
        "conv_bbox": conv,
        "orig_bbox": orig,
        "center": (center_lat, center_lon),
    }


def _parse_wall_clock_utc(value: str) -> Optional[str]:
    """Convert space_veins' `YYYY-MM-DD-HH-mm-ss` UTC epoch to ISO 8601.

    Returns None if the value isn't in the expected six-part shape so the
    frontend can fall back to real wall-clock time for satellite propagation.
    """
    parts = value.strip().strip('"').split("-")
    if len(parts) != 6:
        return None
    y, mo, d, h, mi, s = parts
    try:
        return f"{int(y):04d}-{int(mo):02d}-{int(d):02d}T{int(h):02d}:{int(mi):02d}:{int(s):02d}Z"
    except ValueError:
        return None


def _resolve_tle_path(filename: str) -> Optional[Path]:
    """Locate a TLE file by name, checking common space_veins scenario dirs."""
    if not filename:
        return None
    candidate = Path(filename)
    if candidate.is_absolute() and candidate.exists():
        return candidate
    for base in SPACE_VEINS_TLE_SEARCH_DIRS:
        p = base / filename
        if p.exists():
            return p
    return None


def _parse_tle_file(path: Path) -> list[dict]:
    """Parse a TLE file into `[{id, name, line1, line2}]` triplets.

    Accepts both the 3-line form (name, line1, line2) shipped with the
    space_veins demosat.txt file and the bare 2-line form (line1, line2).
    """
    sats: list[dict] = []
    try:
        raw = path.read_text().splitlines()
    except OSError:
        return sats
    lines = [ln.rstrip() for ln in raw if ln.strip()]
    i = 0
    while i < len(lines):
        if (
            i + 2 < len(lines)
            and not lines[i].startswith(("1 ", "2 "))
            and lines[i + 1].startswith("1 ")
            and lines[i + 2].startswith("2 ")
        ):
            name = lines[i].strip()
            sat_id = lines[i + 1].split()[1] if len(lines[i + 1].split()) > 1 else name
            sats.append({"id": sat_id, "name": name, "line1": lines[i + 1], "line2": lines[i + 2]})
            i += 3
        elif (
            i + 1 < len(lines)
            and lines[i].startswith("1 ")
            and lines[i + 1].startswith("2 ")
        ):
            sat_id = lines[i].split()[1] if len(lines[i].split()) > 1 else f"SAT{i}"
            sats.append({"id": sat_id, "name": sat_id, "line1": lines[i], "line2": lines[i + 1]})
            i += 2
        else:
            i += 1
    return sats


def _load_satellite_scenario() -> dict:
    """Read the space_veins omnetpp.ini + referenced TLE file.

    Returns `{epoch_utc, satellites, source}` where epoch_utc is the ISO 8601
    UTC time corresponding to SimTime=0 in the space_veins module (parsed from
    `*.satelliteInserter.wall_clock_sim_start_time_utc`), satellites is a list
    of `{id, name, line1, line2}` triplets from the TLE file the ini points
    at, and source is the resolved TLE path (for debugging in /api/satellites).
    """
    result: dict = {"epoch_utc": None, "satellites": [], "source": None}
    if not SPACE_VEINS_INI_PATH.exists():
        return result
    tle_filename: Optional[str] = None
    epoch_raw: Optional[str] = None
    try:
        for line in SPACE_VEINS_INI_PATH.read_text().splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            if "pathToTleFile" in stripped and "=" in stripped:
                _, _, rhs = stripped.partition("=")
                tle_filename = rhs.strip().strip('"')
            elif "wall_clock_sim_start_time_utc" in stripped and "=" in stripped:
                _, _, rhs = stripped.partition("=")
                epoch_raw = rhs.strip().strip('"')
    except OSError:
        return result

    if epoch_raw:
        result["epoch_utc"] = _parse_wall_clock_utc(epoch_raw)
    if tle_filename:
        tle_path = _resolve_tle_path(tle_filename)
        if tle_path is not None:
            result["satellites"] = _parse_tle_file(tle_path)
            result["source"] = str(tle_path.relative_to(ROOT_DIR)) if tle_path.is_relative_to(ROOT_DIR) else str(tle_path)
    return result


class EntityStreamer:
    """Polls the SUMO and AirMobiSim translators for live positions and
    broadcasts them to `/ws/entities` subscribers.

    Runs only while a simulation is active. Positions arrive from the
    federates in projected/local metres and are converted to WGS84 before
    being pushed to the browser so the map can plot them directly.

    Concurrency note: GetManagedHosts on both translators is a wrapped read
    of an internal dict, guarded by the translator's own try/except. If a
    TraCI subscription mutates the dict mid-iteration we get back an empty
    VehicleList for that tick, which the map handles gracefully by keeping
    the last snapshot.
    """

    STAGE_TIMEOUT = 0.5  # seconds per federate poll

    def __init__(self):
        self._task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()
        self.subscribers: set[WebSocket] = set()

        self.reload_projection()

        self._sumo_channel: Optional[grpc.aio.Channel] = None
        self._airmobisim_channel: Optional[grpc.aio.Channel] = None
        self._sumo_stub: Optional[coSim_pb2_grpc.CoSimStub] = None
        self._airmobisim_stub: Optional[coSim_pb2_grpc.CoSimStub] = None

        self._latest = {"t": 0.0, "vehicles": [], "uavs": []}
        self._t0: Optional[float] = None

    def reload_projection(self):
        proj_meta = _load_sumo_projection()
        self.map_center = proj_meta["center"]
        self.orig_bbox = proj_meta["orig_bbox"]
        self._sumo_offset = proj_meta["offset"]
        off_x, off_y = self._sumo_offset
        self._airmobisim_anchor = (
            proj_meta["conv_bbox"][0] - off_x,
            proj_meta["conv_bbox"][1] - off_y,
        )
        # Transformer is thread-safe and cheap to reuse across polls.
        self._transformer = Transformer.from_crs(
            proj_meta["proj"], "EPSG:4326", always_xy=True,
        )

    def start(self):
        if self._task is not None and not self._task.done():
            return
        self._stop_event = asyncio.Event()
        self._task = asyncio.create_task(self._run())

    async def stop(self):
        self._stop_event.set()
        if self._task is not None:
            try:
                await asyncio.wait_for(self._task, timeout=2)
            except asyncio.TimeoutError:
                self._task.cancel()
            self._task = None
        await self._close_channels()
        self._latest = {"t": 0.0, "vehicles": [], "uavs": []}
        # Notify subscribers that the stream is empty so the map can clear.
        await self._broadcast(self._latest)

    async def subscribe(self, ws: WebSocket):
        self.subscribers.add(ws)
        # Replay the current snapshot so a client connecting mid-run sees
        # entities immediately instead of an empty map for up to 250 ms.
        try:
            await ws.send_json(self._latest)
        except Exception:
            self.subscribers.discard(ws)

    def unsubscribe(self, ws: WebSocket):
        self.subscribers.discard(ws)

    @property
    def latest(self) -> dict:
        return self._latest

    async def _open_channels(self):
        # Keep the channels lightweight; we only issue one small RPC per tick.
        opts = [
            ("grpc.max_receive_message_length", 16 * 1024 * 1024),
            ("grpc.keepalive_time_ms", 30000),
        ]
        self._sumo_channel = grpc.aio.insecure_channel(SUMO_GRPC_ENDPOINT, options=opts)
        self._airmobisim_channel = grpc.aio.insecure_channel(AIRMOBISIM_GRPC_ENDPOINT, options=opts)
        self._sumo_stub = coSim_pb2_grpc.CoSimStub(self._sumo_channel)
        self._airmobisim_stub = coSim_pb2_grpc.CoSimStub(self._airmobisim_channel)

    async def _close_channels(self):
        for channel in (self._sumo_channel, self._airmobisim_channel):
            if channel is not None:
                try:
                    await channel.close()
                except Exception:
                    pass
        self._sumo_channel = None
        self._airmobisim_channel = None
        self._sumo_stub = None
        self._airmobisim_stub = None

    async def _poll_sumo(self) -> list[dict]:
        if self._sumo_stub is None:
            return []
        try:
            reply = await asyncio.wait_for(
                self._sumo_stub.GetManagedHosts(Empty()), timeout=self.STAGE_TIMEOUT,
            )
        except (asyncio.TimeoutError, grpc.RpcError, Exception):
            return []

        off_x, off_y = self._sumo_offset
        vehicles: list[dict] = []
        for v in reply.vehicles:
            try:
                lon, lat = self._transformer.transform(v.px - off_x, v.py - off_y)
            except Exception:
                continue
            vehicles.append({
                "id": v.objectId,
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "speed": round(v.speed, 2),
                "angle": round(v.angle, 1),
            })
        return vehicles

    async def _poll_airmobisim(self) -> list[dict]:
        if self._airmobisim_stub is None:
            return []
        try:
            reply = await asyncio.wait_for(
                self._airmobisim_stub.GetManagedHosts(Empty()), timeout=self.STAGE_TIMEOUT,
            )
        except (asyncio.TimeoutError, grpc.RpcError, Exception):
            return []

        anchor_x, anchor_y = self._airmobisim_anchor
        uavs: list[dict] = []
        for v in reply.vehicles:
            try:
                lon, lat = self._transformer.transform(v.px + anchor_x, v.py + anchor_y)
            except Exception:
                continue
            uavs.append({
                "id": v.objectId,
                "lat": round(lat, 6),
                "lon": round(lon, 6),
                "alt": round(v.pz, 1),
                "speed": round(v.speed, 2),
            })
        return uavs

    async def _run(self):
        await self._open_channels()
        self._t0 = time.monotonic()
        while not self._stop_event.is_set():
            tick_started = time.monotonic()
            vehicles, uavs = await asyncio.gather(
                self._poll_sumo(),
                self._poll_airmobisim(),
                return_exceptions=False,
            )
            snapshot = {
                "t": round(tick_started - (self._t0 or tick_started), 2),
                "vehicles": vehicles,
                "uavs": uavs,
            }
            self._latest = snapshot
            await self._broadcast(snapshot)

            elapsed = time.monotonic() - tick_started
            wait_for = max(0.0, ENTITY_STREAM_INTERVAL - elapsed)
            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=wait_for)
            except asyncio.TimeoutError:
                continue

    async def _broadcast(self, message: dict):
        dead = []
        for ws in list(self.subscribers):
            try:
                await ws.send_json(message)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.subscribers.discard(ws)


entity_streamer = EntityStreamer()


class DockerMetricsCollector:
    """Keeps a live `docker stats` stream running and caches the latest
    reading per container, so HTTP polls never pay the ~1-2s sampling
    latency that `docker stats --no-stream` incurs per invocation.

    `docker stats <names>` resolves names to container IDs once at launch.
    If a container is later removed and recreated with the same name (e.g.
    `docker compose down && up`, or a single-service restart), the running
    stream silently stops reporting it without exiting or erroring — so we
    can't just wait for it to fail. Instead the stream is torn down and
    re-launched every REFRESH_INTERVAL seconds, which re-resolves names
    against current containers and bounds how stale a reading can get.
    """

    REFRESH_INTERVAL = 20

    def __init__(self, containers: list[str]):
        self.containers = containers
        self.latest: dict[str, dict] = {name: dict(EMPTY_METRICS) for name in containers}
        self._net = NetRateTracker()

    async def run_forever(self):
        while True:
            started = time.monotonic()
            try:
                await self._stream_once()
            except Exception:
                pass
            if time.monotonic() - started < 2:
                # Failed almost immediately (docker unavailable, bad args, ...) —
                # back off and clear stale readings rather than spinning.
                for name in self.containers:
                    self.latest[name] = dict(EMPTY_METRICS)
                await asyncio.sleep(3)

    async def _stream_once(self):
        process = await asyncio.create_subprocess_exec(
            "docker", "stats", "--format", "{{json .}}", *self.containers,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
        )
        try:
            try:
                await asyncio.wait_for(self._consume(process), timeout=self.REFRESH_INTERVAL)
            except asyncio.TimeoutError:
                pass
        finally:
            if process.returncode is None:
                process.kill()
            await process.wait()

    async def _consume(self, process):
        async for raw_line in process.stdout:
            line = _ANSI_RE.sub("", raw_line.decode(errors="replace")).strip()
            if not line:
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError:
                continue
            self._ingest(row)

    def _ingest(self, row: dict):
        name = row.get("Name")
        if name not in self.latest:
            return
        mem_used, _mem_limit = (row.get("MemUsage", "0B / 0B").split(" / ") + ["0B"])[:2]
        rx, tx = (row.get("NetIO", "0B / 0B").split(" / ") + ["0B"])[:2]
        net_kbps = self._net.update(name, _parse_size(rx) + _parse_size(tx))

        self.latest[name] = {
            "available": True,
            "cpu_percent": _parse_percent(row.get("CPUPerc", "0%")),
            "mem_percent": _parse_percent(row.get("MemPerc", "0%")),
            "mem_used_mb": _parse_size(mem_used) / (1024 ** 2),
            "net_kbps": net_kbps,
        }


docker_metrics = DockerMetricsCollector(list(FEDERATE_CONTAINERS.values()))


def load_config() -> dict:
    with CONFIG_PATH.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def save_config(config: dict):
    with CONFIG_PATH.open("w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=4)
        fh.write("\n")


def get_space_veins_info() -> dict:
    """Satellite count, V2S elevation mask, and per-link bitrates.

    The satellite count uses the same TLE file the space_veins federate
    actually loads (`*.satelliteInserter.pathToTleFile` in omnetpp.ini) so
    the entities panel, /api/satellites, and the 3D globe all stay in sync
    on which satellites the simulation is really modelling.
    """
    info = {"satelliteCount": 0, "minElevationAngleV2S": None, "radioTransmitterBitrate": []}

    scenario = _load_satellite_scenario()
    info["satelliteCount"] = len(scenario.get("satellites", []))

    try:
        text = SPACE_VEINS_INI_PATH.read_text(encoding="utf-8")
    except OSError:
        return info

    match = re.search(r"^\*\.\S*minElevationAngleV2S\s*=\s*(\S+)", text, re.MULTILINE)
    if match:
        info["minElevationAngleV2S"] = match.group(1)

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"^(\S+\.radio\.transmitter\.bitrate)\s*=\s*(\S+)", stripped)
        if match:
            info["radioTransmitterBitrate"].append({"target": match.group(1), "value": match.group(2)})
    return info


def get_airmobisim_info() -> dict:
    """Mobility model flags plus UAV count/parameters from simulation.config.

    The `uav:` key holds a YAML-style list (entries start with `- `); each
    entry is one UAV, so the number of entries is the UAV count. We only need
    this one fixed shape, so a small hand-rolled scan avoids a PyYAML dependency.
    """
    info = {"uavCount": 0, "linearMobility": None, "splineMobility": None, "uavs": []}
    try:
        text = AIRMOBISIM_CONFIG_PATH.read_text(encoding="utf-8")
    except OSError:
        return info

    for key in ("linearMobility", "splineMobility"):
        match = re.search(rf"^\s*{key}:\s*(\S+)", text, re.MULTILINE)
        if match:
            info[key] = match.group(1)

    uav_lines = []
    in_block = False
    for line in text.splitlines():
        if re.match(r"^uav:\s*$", line):
            in_block = True
            continue
        if not in_block:
            continue
        if line.strip() and not line[0].isspace():
            break
        uav_lines.append(line)

    entries = []
    current = None
    for line in uav_lines:
        stripped = line.strip()
        if not stripped:
            continue
        match = re.match(r"^-\s*(\w+):\s*(.+)$", stripped)
        if match:
            current = {match.group(1): match.group(2)}
            entries.append(current)
            continue
        match = re.match(r"^(\w+):\s*(.+)$", stripped)
        if match and current is not None:
            current[match.group(1)] = match.group(2)

    info["uavCount"] = len(entries)
    info["uavs"] = entries
    return info


def _count_vehicles_in_route(text: str) -> int:
    """Count vehicles declared in a SUMO route file (vehicles, trips, flows)."""
    count = len(re.findall(r"<vehicle\b", text))
    count += len(re.findall(r"<trip\b", text))

    for match in re.finditer(r"<flow\b[^>]*\bnumber\s*=\s*[\"'](\d+)[\"']", text):
        count += int(match.group(1))

    for match in re.finditer(r"<flow\b([^/>]*)/?>", text):
        attrs = match.group(1)
        if re.search(r"\bnumber\s*=", attrs):
            continue
        begin = 0
        begin_match = re.search(r'\bbegin\s*=\s*["\']?(\d+)', attrs)
        if begin_match:
            begin = int(begin_match.group(1))
        end_match = re.search(r'\bend\s*=\s*["\']?(\d+)', attrs)
        period_match = re.search(r'\bperiod\s*=\s*["\']?([\d.]+)', attrs)
        if end_match and period_match:
            period = float(period_match.group(1))
            if period > 0:
                count += int((int(end_match.group(1)) - begin) / period)
    return count


def get_sumo_info() -> dict:
    """Vehicle count from the route file referenced by erlangen.sumo.cfg.

    The launchd config starts SUMO with erlangen.sumo.cfg, which points at
    erlangen.rou.xml.  Each <vehicle>/<trip> is one car; <flow number="N">
    inserts N vehicles (e.g. flow0 number=100 → 100 cars total).
    """
    info = {"vehicleCount": 0, "routeFile": None, "configFile": "erlangen.sumo.cfg"}
    route_files: list[str] = []
    try:
        cfg_text = SUMO_CFG_PATH.read_text(encoding="utf-8")
        match = re.search(r'<route-files\s+value="([^"]+)"', cfg_text)
        if match:
            route_files = [name.strip() for name in match.group(1).split(",") if name.strip()]
    except OSError:
        route_files = ["erlangen.rou.xml"]

    if not route_files:
        route_files = ["erlangen.rou.xml"]

    total = 0
    for route_file in route_files:
        try:
            text = (SUMO_CFG_DIR / route_file).read_text(encoding="utf-8")
        except OSError:
            continue
        total += _count_vehicles_in_route(text)
        info["routeFile"] = route_file

    info["vehicleCount"] = total
    return info


def get_sumo5g_info() -> dict:
    """Base station (gNB) count and mobility position from the veins_server
    OMNeT++ scenario, keyed by module instance name (e.g. "gnb")."""
    info = {"gnbCount": 0, "mobility": {}}
    try:
        text = VEINS_SERVER_INI_PATH.read_text(encoding="utf-8")
    except OSError:
        return info

    positions: dict[str, dict] = {}
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        match = re.match(r"^\*\.(gnb\S*?)\.mobility\.(x|y|z)\s*=\s*(\S+)", stripped)
        if match:
            name, axis, value = match.groups()
            positions.setdefault(name, {})[axis] = value

    info["gnbCount"] = len(positions)
    info["mobility"] = positions
    return info


@app.get("/api/entities")
def get_entities():
    space_veins = get_space_veins_info()
    airmobisim = get_airmobisim_info()
    sumo = get_sumo_info()
    sumo5g = get_sumo5g_info()
    return {
        "entities": [
            {"type": "Vehicle", "count": sumo["vehicleCount"], "color": "#7c5cff"},
            {"type": "UAV", "count": airmobisim["uavCount"], "color": "#0000ff"},
            {"type": "Satellite", "count": space_veins["satelliteCount"], "color": "#D81B60"},
            {"type": "Base station", "count": sumo5g["gnbCount"], "color": "#f5c84a"},
        ],
        "details": {
            "space_veins": space_veins,
            "airmobisim": airmobisim,
            "sumo": sumo,
            "sumo5g": sumo5g,
        },
    }


@app.get("/api/federates")
def get_federates():
    config = load_config()
    return [{"name": f["name"], "active": f.get("active", False)} for f in config.get("federates", [])]


@app.post("/api/federates/{name}")
def set_federate_active(name: str, body: ToggleRequest):
    config = load_config()
    federate = next((f for f in config.get("federates", []) if f["name"] == name), None)
    if federate is None:
        raise HTTPException(status_code=404, detail=f"Unknown federate '{name}'")
    federate["active"] = body.active
    save_config(config)
    return {"name": name, "active": federate["active"]}


@app.get("/api/simulation/status")
def get_status():
    return {"running": simulation.running}


@app.post("/api/simulation/start")
async def start_simulation():
    if simulation.running:
        raise HTTPException(status_code=409, detail="Simulation is already running")
    try:
        await simulation.start()
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    return {"running": True}


@app.post("/api/simulation/stop")
async def stop_simulation():
    if not simulation.running:
        raise HTTPException(status_code=409, detail="Simulation is not running")
    await simulation.stop()
    return {"running": False}


@app.get("/api/metrics")
def get_metrics():
    metrics: dict[str, dict] = {}
    for container, federate in CONTAINER_FEDERATES.items():
        metrics[federate] = docker_metrics.latest.get(container, EMPTY_METRICS)
    return metrics


@app.on_event("startup")
async def start_metrics_collectors():
    asyncio.create_task(docker_metrics.run_forever())


@app.websocket("/ws/logs")
async def logs_socket(websocket: WebSocket):
    await websocket.accept()
    simulation.subscribers.add(websocket)
    try:
        for entry in simulation.log_buffer:
            await websocket.send_json(entry)
        await websocket.send_json({"type": "status", "running": simulation.running})
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        simulation.subscribers.discard(websocket)


@app.get("/api/map/info")
def get_map_info():
    """Map centre + scene bounding box the frontend needs to initialise Leaflet.

    Values come from erlangen.net.xml so any scenario swap picks them up
    without frontend edits.
    """
    lat, lon = entity_streamer.map_center
    lon_min, lat_min, lon_max, lat_max = entity_streamer.orig_bbox
    return {
        "center": {"lat": lat, "lon": lon},
        "bounds": {
            "sw": {"lat": lat_min, "lon": lon_min},
            "ne": {"lat": lat_max, "lon": lon_max},
        },
    }


@app.get("/api/satellites")
def get_satellites():
    """TLEs + scenario UTC epoch used by the 3D satellite globe.

    Read fresh on every request so a scenario swap or TLE edit is picked up
    without a backend restart (the file is small and only two disk reads).
    """
    return _load_satellite_scenario()


@app.get("/api/scenarios")
def list_scenarios():
    return [asdict(s) for s in scenario_manager.list_scenarios()]


@app.get("/api/scenarios/active")
def get_active_scenario():
    slug = scenario_manager.get_active_slug()
    if slug is None:
        return {"slug": None}
    for summary in scenario_manager.list_scenarios():
        if summary.slug == slug:
            return asdict(summary)
    return {"slug": slug}


@app.get("/api/simulation/runs")
def get_simulation_runs():
    return scenario_manager.list_runs()


@app.get("/api/scenarios/{slug}/history")
def get_scenario_history(slug: str):
    return {"slug": slug, "history": scenario_manager.list_history(slug)}


@app.post("/api/scenarios")
async def upload_scenario(
    country: str = Form(...),
    city: str = Form(...),
    net_file: UploadFile = File(...),
    poly_file: UploadFile = File(...),
    rou_file: UploadFile = File(...),
    sumo_cfg_file: UploadFile = File(...),
):
    files = {
        "net": scenario_manager.ScenarioFile("net", net_file.filename or "net.xml", await net_file.read()),
        "poly": scenario_manager.ScenarioFile("poly", poly_file.filename or "poly.xml", await poly_file.read()),
        "rou": scenario_manager.ScenarioFile("rou", rou_file.filename or "rou.xml", await rou_file.read()),
        "sumo_cfg": scenario_manager.ScenarioFile(
            "sumo_cfg", sumo_cfg_file.filename or "sumo.cfg", await sumo_cfg_file.read()
        ),
    }
    try:
        summary = scenario_manager.save_scenario(country, city, files)
    except scenario_manager.ScenarioValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return asdict(summary)


@app.post("/api/scenarios/{slug}/activate")
def activate_scenario(slug: str):
    if simulation.running:
        raise HTTPException(
            status_code=409,
            detail="Stop the simulation before activating a different scenario.",
        )
    try:
        result = scenario_manager.activate_scenario(slug)
    except scenario_manager.ScenarioValidationError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    entity_streamer.reload_projection()
    return asdict(result)


@app.post("/api/scenarios/{slug}/history/{timestamp}/restore")
def restore_scenario_history(slug: str, timestamp: str):
    try:
        summary = scenario_manager.restore_history(slug, timestamp)
    except scenario_manager.ScenarioValidationError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    return asdict(summary)


@app.websocket("/ws/entities")
async def entities_socket(websocket: WebSocket):
    await websocket.accept()
    await entity_streamer.subscribe(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        pass
    finally:
        entity_streamer.unsubscribe(websocket)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("dashboard_server:app", host="127.0.0.1", port=8000, reload=True)

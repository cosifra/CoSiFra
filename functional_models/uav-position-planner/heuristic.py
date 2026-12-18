# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Universite Bourgogne Europe (UBOU) - 6G-TWIN project
"""UAV-placement heuristic (the functional model's algorithm): per-call greedy
coverage maximisation with a satellite-feasibility filter, 3-D / dynamic
altitude.

Derived from uav-cosim/server/heuristic.py (see UAV_grpc_cosim.MD section 4).
Differences from that file, both needed so the FM can run at any point in time:

  1. compute_waypoints() takes `dt`, the simulated seconds since the previous
     execution. UAV motion limits scale with it instead of with the fixed
     20 s window. Candidates are still chosen within a planning horizon of at
     least `window_seconds`, then the UAV advances toward the chosen candidate
     as far as `dt` allows. For dt == window_seconds the result is identical
     to the original (the final clamp is the identity), for dt > window_seconds
     UAVs may reach farther, for dt < window_seconds they fly part of the way
     and the next call re-plans (receding horizon).
  2. If no satellite positions are supplied, the satellite-feasibility filter
     is skipped (every grid point is feasible) instead of rejecting every
     point.

Deliberately free of protobuf/grpc: the translator converts to/from the plain
dataclasses below.
"""

import math
from dataclasses import dataclass
from typing import List, Optional

from fm_config import FMConfig


@dataclass(frozen=True)
class Vec3:
    x: float
    y: float
    z: float

    def horizontal_distance(self, other: "Vec3") -> float:
        return math.hypot(self.x - other.x, self.y - other.y)

    def distance3d(self, other: "Vec3") -> float:
        return math.sqrt((self.x - other.x) ** 2 + (self.y - other.y) ** 2 + (self.z - other.z) ** 2)


@dataclass(frozen=True)
class VehicleState:
    id: str
    pos: Vec3
    demand_weight: float = 1.0


@dataclass(frozen=True)
class SatelliteState:
    id: str
    pos: Vec3


@dataclass(frozen=True)
class UavState:
    id: str
    pos: Vec3


@dataclass(frozen=True)
class NetworkStateData:
    sim_time: float
    window_index: int
    vehicles: List[VehicleState]
    satellites: List[SatelliteState]
    uavs: List[UavState]


@dataclass(frozen=True)
class WaypointResult:
    uav_id: str
    target: Vec3


def elevation_deg(candidate: Vec3, satellite: Vec3) -> float:
    """Elevation angle (degrees) from a candidate UAV point to a satellite,
    in the simulator's topocentric-at-SOP frame (z = up). Higher candidate.z
    gives a better (larger) elevation angle."""
    dx = satellite.x - candidate.x
    dy = satellite.y - candidate.y
    dz = satellite.z - candidate.z
    dist = math.sqrt(dx * dx + dy * dy + dz * dz)
    if dist == 0:
        return 90.0
    return math.degrees(math.asin(dz / dist))


def los(_a: Vec3, _b: Vec3) -> bool:
    """Line-of-sight test between two points in the sim frame.

    Always True, matching the scenario's default configuration (obstacleLoss
    disabled in omnetpp.ini). Single call site to change if obstruction is
    ever modelled."""
    return True


def covered(candidate: Vec3, vehicle: VehicleState, cfg: FMConfig) -> bool:
    return candidate.distance3d(vehicle.pos) <= cfg.r_vu and los(candidate, vehicle.pos)


def satellite_feasible(candidate: Vec3, satellites: List[SatelliteState], cfg: FMConfig) -> bool:
    return any(
        elevation_deg(candidate, s.pos) >= cfg.theta_elev and los(candidate, s.pos)
        for s in satellites
    )


def reachable_3d(from_pos: Vec3, candidate: Vec3, cfg: FMConfig, seconds: float) -> bool:
    horizontal_limit = cfg.v_max_horizontal * seconds
    vertical_limit = cfg.climb_rate * seconds
    return (
        from_pos.horizontal_distance(candidate) <= horizontal_limit
        and abs(candidate.z - from_pos.z) <= vertical_limit
    )


def build_candidate_grid(cfg: FMConfig) -> List[Vec3]:
    grid: List[Vec3] = []
    x = 0.0
    while x <= cfg.playground_size_x:
        y = 0.0
        while y <= cfg.playground_size_y:
            for h in cfg.altitude_levels:
                grid.append(Vec3(x, y, h))
            y += cfg.grid_xy_spacing
        x += cfg.grid_xy_spacing
    return grid


def _limit_move(from_pos: Vec3, goal: Vec3, seconds: float, cfg: FMConfig) -> Vec3:
    """Largest move from `from_pos` toward `goal` allowed in `seconds` under
    the split motion limits (horizontal speed, climb rate). Identity if `goal`
    is already within reach."""
    horizontal_limit = cfg.v_max_horizontal * seconds
    vertical_limit = cfg.climb_rate * seconds

    dx = goal.x - from_pos.x
    dy = goal.y - from_pos.y
    horiz_dist = math.hypot(dx, dy)
    if horiz_dist > horizontal_limit and horiz_dist > 0:
        scale = horizontal_limit / horiz_dist
        new_x = from_pos.x + dx * scale
        new_y = from_pos.y + dy * scale
    else:
        new_x, new_y = goal.x, goal.y

    dz = goal.z - from_pos.z
    if abs(dz) > vertical_limit:
        new_z = from_pos.z + math.copysign(vertical_limit, dz)
    else:
        new_z = goal.z

    return Vec3(new_x, new_y, new_z)


def _nearest_candidate(from_pos: Vec3, candidates: List[Vec3]) -> Optional[Vec3]:
    if not candidates:
        return None
    return min(candidates, key=lambda c: from_pos.distance3d(c))


def compute_waypoints(
    state: NetworkStateData, cfg: FMConfig, dt: Optional[float] = None
) -> List[WaypointResult]:
    """Where each UAV should be `dt` seconds after the UAVs' current positions
    in `state`. `dt=None` means cfg.window_seconds (the original behaviour)."""
    step_s = cfg.window_seconds if dt is None else dt
    horizon_s = max(step_s, cfg.window_seconds)

    grid = build_candidate_grid(cfg)
    remaining_vehicles = list(state.vehicles)

    # 1. Satellite-side feasibility (shared by both UAVs). Without any
    # satellite positions there is nothing to filter against.
    if state.satellites:
        c_sat = [c for c in grid if satellite_feasible(c, state.satellites, cfg)]
    else:
        c_sat = grid

    # process the more-constrained UAV first (fewer reachable candidates)
    uavs_sorted = sorted(
        state.uavs,
        key=lambda u: len([c for c in c_sat if reachable_3d(u.pos, c, cfg, horizon_s)]),
    )

    plan: List[WaypointResult] = []
    for u in uavs_sorted:
        # 2. Reachability filter -> flyable trajectory by construction
        c_u = [c for c in c_sat if reachable_3d(u.pos, c, cfg, horizon_s)]

        if not c_u:
            # No reachable satellite-feasible candidate: head for the nearest
            # one (hold position if there is none at all).
            goal = _nearest_candidate(u.pos, c_sat) or u.pos
        else:
            # 3. Greedy coverage over remaining weighted vehicle demand
            def weighted_coverage(c: Vec3) -> float:
                return sum(v.demand_weight for v in remaining_vehicles if covered(c, v, cfg))

            goal = max(c_u, key=weighted_coverage)
            remaining_vehicles = [v for v in remaining_vehicles if not covered(goal, v, cfg)]

        plan.append(WaypointResult(uav_id=u.id, target=_limit_move(u.pos, goal, step_s, cfg)))

    return plan

# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Universite Bourgogne Europe (UBOU) - 6G-TWIN project
"""The UAV-placement functional model (FM) as a stateful object.

One instance == one simulation. It owns the UAVs' positions and the simulated
time of the last execution, so it can be executed at any point in time:
step(sim_time, ...) moves every UAV for the dt that elapsed since the previous
step (or since cfg.initial_sim_time), consuming the cars' positions and
producing the UAVs' new positions.

No protobuf/grpc in here; fm_protocol_translator.py does the conversion.
"""

import logging
import math
from dataclasses import dataclass
from typing import Dict, List, Mapping

from fm_config import FMConfig
from heuristic import (
    NetworkStateData,
    SatelliteState,
    UavState,
    Vec3,
    VehicleState,
    compute_waypoints,
)

log = logging.getLogger("fm")


@dataclass(frozen=True)
class UavSnapshot:
    id: str
    pos: Vec3
    speed: float  # m/s, mean 3-D speed over the most recent step


class TimeWentBackwards(ValueError):
    """sim_time is earlier than the previous execution."""


class UavPlacementFM:
    def __init__(self, cfg: FMConfig):
        self.cfg = cfg
        self._time = cfg.initial_sim_time
        self._steps = 0
        self._uavs: Dict[str, Vec3] = {u.id: Vec3(u.x, u.y, u.z) for u in cfg.uavs}
        self._speeds: Dict[str, float] = {u.id: 0.0 for u in cfg.uavs}

    @property
    def sim_time(self) -> float:
        return self._time

    @property
    def steps_executed(self) -> int:
        return self._steps

    def uavs(self) -> List[UavSnapshot]:
        return [UavSnapshot(uid, pos, self._speeds[uid]) for uid, pos in self._uavs.items()]

    def step(
        self,
        sim_time: float,
        cars: List[VehicleState],
        satellites: List[SatelliteState],
        reported_uavs: Mapping[str, Vec3],
    ) -> None:
        """Execute the FM at `sim_time`.

        reported_uavs: UAV positions as realised by the simulator, if it
        reports them; they replace the FM's own idea of where those UAVs are
        (an unknown id registers a new UAV). Without a report the FM continues
        from the positions it produced last.

        dt == 0 (same time as the previous execution) moves nothing."""
        if not math.isfinite(sim_time):
            raise ValueError(f"sim_time must be finite, got {sim_time!r}")
        if sim_time < self._time:
            raise TimeWentBackwards(
                f"sim_time {sim_time} is earlier than the previous execution at {self._time}"
            )
        dt = sim_time - self._time

        for uav_id, pos in reported_uavs.items():
            self._uavs[uav_id] = pos
            self._speeds.setdefault(uav_id, 0.0)

        if dt > 0:
            state = NetworkStateData(
                sim_time=sim_time,
                window_index=self._steps,
                vehicles=cars,
                satellites=satellites,
                uavs=[UavState(uid, pos) for uid, pos in self._uavs.items()],
            )
            for wp in compute_waypoints(state, self.cfg, dt):
                self._speeds[wp.uav_id] = self._uavs[wp.uav_id].distance3d(wp.target) / dt
                self._uavs[wp.uav_id] = wp.target
        else:
            self._speeds = {uid: 0.0 for uid in self._uavs}

        self._time = sim_time
        self._steps += 1
        log.info(
            "step %d: t=%.3f dt=%.3f cars=%d satellites=%d -> %s",
            self._steps, sim_time, dt, len(cars), len(satellites),
            {uid: (round(p.x, 1), round(p.y, 1), round(p.z, 1)) for uid, p in self._uavs.items()},
        )

# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
"""
env/obs_builder.py
===================
Builds the observation. THE single source of truth, used by training, by
evaluation, and by the gRPC inference engine alike.

That last point is not cosmetic: `route_engine._build_obs` had already drifted
from the training env and fed a hard-coded `0.5` in the SINR slot, so the
deployed service never consulted a Random Forest at all. One builder, imported
everywhere, makes that class of bug impossible.

The two defects being fixed
---------------------------
1. **The destination was absent.** The old observation was
   `one_hot(edge) ++ [dist, delta, n_out, sinr, visited, step]`. The goal
   appeared only as a scalar distance, so nothing identified WHICH goal was
   active. With a single fixed OD pair that is survivable (the one-hot alone
   suffices to memorise "at edge X, do A"); with many goals the same input must
   map to different correct actions, which is unlearnable. Here the goal is
   given explicitly: position, relative vector, and bearing.

2. **Coverage was retrospective.** `sinr_norm` was the SINR where the vehicle
   ALREADY WAS (`coverage_list[-1]`, in fact sampled one action earlier). To
   choose between branches on coverage grounds the agent must see the coverage
   OF THE BRANCHES. Here each candidate carries its own mean/min SINR rank,
   outage fraction and QoS rank, read from a precomputed per-edge table, so the
   cost is a table lookup rather than a model call.

The one-hot is deliberately gone
--------------------------------
2188 orthogonal inputs let PPO build a per-edge lookup table, which is exactly
the memorisation we are trying to prevent, and it makes the 6 real features
ignorable by comparison. It is replaced by the ego's normalised (x, y) — enough
to locate the vehicle, but forcing generalisation over space instead of
enumeration of it.

Scale invariance
----------------
Every coverage figure enters twice, with distinct jobs:
  * as a RANK within this map's own on-road distribution — scale-free, so a
    5-mast and a 20-mast map present the same distribution, which is what lets
    one policy serve both;
  * as an ABSOLUTE dB margin / outage flag against the physical 15 dB service
    threshold — because an outage is a property of the link, not of the map.

Layout (71 floats, all within [-1, 1])
--------------------------------------
  0- 1  ego x, y (normalised to map extent)
  2- 3  goal x, y
  4- 5  goal relative offset dx, dy (clipped to the map diagonal)
  6     straight-line distance to goal
  7- 8  bearing to goal, as sin and cos
  9     road distance to goal, normalised by the MAP DIAGONAL
 10     road distance as a fraction of the episode's initial distance
 11     episode progress (step / max_steps)
 12     out-degree of the current junction
 13     episode difficulty: shortest-path cost per 100 m (critic conditioning)
 14-18  coverage at the ego: sinr_rank, dB margin, outage flag, qos_rank, qos_z
 19-70  4 candidates x 13 features (see CANDIDATE_FEATURES)

Note on feature 9: normalising by the map diagonal rather than by the old env's
per-episode `self.max_dist` is itself a fix. Under the old scheme the same
physical distance produced different inputs on different OD pairs, so the
feature was not comparable across episodes.
"""

import math
import os
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

from coverage.coverage_map import OUTAGE_DB
from env.action_ordering import MAX_ACTIONS, heading_at_start

N_GLOBAL = 14
N_EGO_COV = 5
CANDIDATE_FEATURES = (
    "valid",
    "turn_to_goal_sin",
    "turn_to_goal_cos",
    "length",
    "dist_gain",
    "sinr_mean_rank",
    "sinr_min_rank",
    "sinr_min_margin",
    "outage_frac",
    "qos_mean_rank",
    "visited",
    # Corridor-scale coverage look-ahead. Measured on this network, the per-edge
    # coverage features above differ between the candidates at a junction by a
    # median of only 0.036 in rank, and by less than 0.10 at 76% of junctions —
    # locally the coverage choice is worth ~0.05 cost points against ~0.8 for
    # length, so it is effectively invisible. Looking 600 m along where each road
    # LEADS raises the median spread to 0.289 (8x) with 48% of junctions above
    # 0.30, because the real coverage gain comes from committing to a corridor
    # near a transmitter rather than from picking between two adjacent streets.
    # These come precomputed in the per-edge table, so they cost nothing per step.
    # NOTE: this changes only what the agent PERCEIVES. The reward still charges
    # the true per-edge cost, so the Dijkstra oracle remains the exact optimum of
    # the same objective and the regret metric stays valid.
    "ahead_mean_rank",
    "ahead_min_rank",
    # The two above follow a straight bearing and ignore the street layout. The
    # decision the oracle makes is topological, so these two ask the same
    # question along the ROADS: best coverage rank reachable within 3 and 5
    # junctions. Agreement with the oracle's actual move rises from 41.8% (ray)
    # to 49.5% (3 hops); see coverage_map.graph_lookahead_table.
    "graph_ahead_3",
    "graph_ahead_5",
)

# Checkpoints trained before the graph look-ahead was added expect a 71-dim
# observation (13 candidate features instead of 15). Setting ROUTE_OBS_LEGACY71=1
# drops the last two so those policies stay loadable; it changes nothing for
# runs trained with the current default.
if os.environ.get("ROUTE_OBS_LEGACY71") == "1":
    CANDIDATE_FEATURES = CANDIDATE_FEATURES[:-2]

N_PER_CANDIDATE = len(CANDIDATE_FEATURES)
OBS_DIM = N_GLOBAL + N_EGO_COV + MAX_ACTIONS * N_PER_CANDIDATE  # 14 + 5 + 4*15 = 79

# Normalisation constants
LENGTH_REF_M = 500.0     # a 500 m edge saturates the length feature
DIST_GAIN_REF_M = 300.0  # progress of 300 m saturates the gain feature
QOS_Z_CLIP = 3.0
DIFFICULTY_REF = 12.0    # cost per 100 m at which the difficulty feature saturates


def _clip(v: float, lo: float = -1.0, hi: float = 1.0) -> float:
    return float(min(max(v, lo), hi))


class RouteObsBuilder:
    """Builds observations for one SUMO network + one coverage map."""

    obs_dim = OBS_DIM
    n_actions = MAX_ACTIONS

    def __init__(self, net, x_min: float, y_min: float, x_max: float, y_max: float):
        self.net = net
        self.x_min, self.y_min = float(x_min), float(y_min)
        self.width = max(float(x_max) - float(x_min), 1.0)
        self.height = max(float(y_max) - float(y_min), 1.0)
        self.diagonal = math.hypot(self.width, self.height)
        self._mid_cache: Dict[str, Tuple[float, float]] = {}

    # ------------------------------------------------------------- geometry

    def edge_midpoint(self, edge_id: str) -> Tuple[float, float]:
        p = self._mid_cache.get(edge_id)
        if p is None:
            from coverage.edge_sampling import edge_shape, polyline_point_at_fraction
            shape = edge_shape(self.net.getEdge(edge_id))
            p = tuple(polyline_point_at_fraction(shape, 0.5)) if shape else (0.0, 0.0)
            self._mid_cache[edge_id] = p
        return p

    def _norm_xy(self, x: float, y: float) -> Tuple[float, float]:
        return ((x - self.x_min) / self.width, (y - self.y_min) / self.height)

    # ---------------------------------------------------------------- build

    def build(self,
              current_edge: str,
              goal_edge: str,
              coverage_map,
              candidates: Sequence[str],
              turn_angles: Sequence[float],
              true_out_degree: int,
              road_dist_current: float,
              road_dist_initial: float,
              road_dist_of: Dict[str, float],
              visited: set,
              step_count: int,
              max_steps: int,
              difficulty: float = 0.0,
              graph_ahead: Optional[Dict[str, Tuple[float, ...]]] = None) -> Dict[str, np.ndarray]:
        """Return {"observations": (OBS_DIM,), "action_mask": (MAX_ACTIONS,)}.

        `difficulty` is the episode's shortest-path cost expressed per 100 m of
        that path — how expensive the easy answer is here, in one number. The
        critic needs it: without some handle on episode difficulty it has to
        absorb the whole OD-to-OD spread into its prediction error, and that
        error is far larger than the coverage decision the actor is trying to be
        graded on. It says nothing about WHICH way to go, only how costly this
        neighbourhood is on average.
        """
        obs = np.zeros(OBS_DIM, dtype=np.float32)

        ex, ey = self.edge_midpoint(current_edge)
        gx, gy = self.edge_midpoint(goal_edge)

        # --- global / goal conditioning
        nex, ney = self._norm_xy(ex, ey)
        ngx, ngy = self._norm_xy(gx, gy)
        dx, dy = gx - ex, gy - ey
        bearing = math.atan2(dy, dx)
        obs[0], obs[1] = nex, ney
        obs[2], obs[3] = ngx, ngy
        obs[4] = _clip(dx / self.diagonal)
        obs[5] = _clip(dy / self.diagonal)
        obs[6] = _clip(math.hypot(dx, dy) / self.diagonal, 0.0, 1.0)
        obs[7] = math.sin(bearing)
        obs[8] = math.cos(bearing)
        obs[9] = _clip(road_dist_current / self.diagonal, 0.0, 1.0)
        obs[10] = _clip(road_dist_current / max(road_dist_initial, 1.0), 0.0, 2.0) / 2.0
        obs[11] = _clip(step_count / max(max_steps, 1), 0.0, 1.0)
        obs[12] = _clip(min(true_out_degree, MAX_ACTIONS) / float(MAX_ACTIONS), 0.0, 1.0)
        # Cost of the shortest path per 100 m of it. w_len contributes 1.0 and
        # the coverage terms typically a few more, so DIFFICULTY_REF keeps the
        # feature around mid-range instead of saturated.
        obs[13] = _clip(difficulty / DIFFICULTY_REF, 0.0, 1.0)

        # --- coverage where the vehicle is now
        ec = coverage_map.edge(current_edge)
        if ec is not None:
            obs[14] = _clip(coverage_map.sinr_rank(ec.mean_sinr), 0.0, 1.0)
            obs[15] = _clip((ec.mean_sinr - OUTAGE_DB) / 10.0)
            obs[16] = 1.0 if ec.min_sinr < OUTAGE_DB else 0.0
            obs[17] = _clip(coverage_map.qos_rank(ec.mean_qos), 0.0, 1.0)
            obs[18] = _clip(coverage_map.qos_z(ec.mean_qos) / QOS_Z_CLIP)

        # --- the branches actually on offer (this is the prospective signal)
        for k, cand in enumerate(candidates[:MAX_ACTIONS]):
            base = N_GLOBAL + N_EGO_COV + k * N_PER_CANDIDATE
            obs[base + 0] = 1.0

            # How well does this branch point at the goal? Expressed relative to
            # the bearing, so it is meaningful without knowing absolute compass
            # direction.
            try:
                rel = heading_at_start(self.net.getEdge(cand)) - bearing
            except Exception:
                rel = 0.0
            obs[base + 1] = math.sin(rel)
            obs[base + 2] = math.cos(rel)

            cec = coverage_map.edge(cand)
            length = cec.length_m if cec is not None else 0.0
            obs[base + 3] = _clip(length / LENGTH_REF_M, 0.0, 1.0)

            d_cand = road_dist_of.get(cand)
            if d_cand is not None and math.isfinite(d_cand):
                obs[base + 4] = _clip((road_dist_current - d_cand) / DIST_GAIN_REF_M)

            if cec is not None:
                obs[base + 5] = _clip(cec.mean_sinr_rank, 0.0, 1.0)
                obs[base + 6] = _clip(cec.min_sinr_rank, 0.0, 1.0)
                obs[base + 7] = _clip((cec.min_sinr - OUTAGE_DB) / 10.0)
                obs[base + 8] = _clip(cec.outage_frac, 0.0, 1.0)
                obs[base + 9] = _clip(cec.mean_qos_rank, 0.0, 1.0)

            obs[base + 10] = 1.0 if cand in visited else 0.0

            if cec is not None:
                obs[base + 11] = _clip(cec.ahead_mean_rank, 0.0, 1.0)
                obs[base + 12] = _clip(cec.ahead_min_rank, 0.0, 1.0)

            if N_PER_CANDIDATE > 13:
                g = graph_ahead.get(cand) if graph_ahead is not None else None
                if g is not None:
                    obs[base + 13] = _clip(g[0], 0.0, 1.0)
                    obs[base + 14] = _clip(g[1], 0.0, 1.0)
                else:
                    obs[base + 13] = obs[base + 14] = 0.5

        mask = np.zeros(MAX_ACTIONS, dtype=np.float32)
        mask[:min(len(candidates), MAX_ACTIONS)] = 1.0
        # An all-zero mask would make the categorical distribution undefined and
        # produce NaNs in PPO. A junction with no successors must terminate the
        # episode instead of being asked for an action.
        assert mask.sum() > 0, f"empty action mask at edge {current_edge}"

        return {"observations": obs, "action_mask": mask}

    # --------------------------------------------------------------- helpers

    @staticmethod
    def describe_slot(index: int) -> str:
        """Human-readable name of one observation slot (for diagnostics)."""
        if index < N_GLOBAL:
            return ("ego_x ego_y goal_x goal_y rel_dx rel_dy goal_dist "
                    "bearing_sin bearing_cos road_dist road_dist_ratio "
                    "step_n out_degree").split()[index]
        if index < N_GLOBAL + N_EGO_COV:
            return ["ego_sinr_rank", "ego_sinr_margin", "ego_outage",
                    "ego_qos_rank", "ego_qos_z"][index - N_GLOBAL]
        rel = index - N_GLOBAL - N_EGO_COV
        return f"cand{rel // N_PER_CANDIDATE}.{CANDIDATE_FEATURES[rel % N_PER_CANDIDATE]}"

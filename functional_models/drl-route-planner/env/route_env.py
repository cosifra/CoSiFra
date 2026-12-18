# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
"""
env/route_env.py
=================
The routing environment. Replaces BOTH `route_planner_env.py` and
`route_planner_env_multi.py` (which were byte-identical after line ~220; the
latter only added `route_set` sampling and a lower-peak-RAM model loader, both
folded in here).

Two randomisations, both essential
----------------------------------
* **origin/destination** — sampled per episode. Training on one fixed OD pair is
  what let the previous agent memorise a single corridor.
* **coverage map** — sampled per episode from a pool of cached maps with
  DIFFERENT transmitter counts. This is the mechanism that forces the agent to
  read the map instead of baking it into its weights. Without it, no observation
  design can prevent memorisation: if only one map is ever shown, its contents
  are a constant, and constants get absorbed into the network.

No SUMO process: a pure sumolib graph walk
------------------------------------------
The old env drove a real SUMO instance over TraCI and, each `step()`, called
`simulationStep()` repeatedly until the vehicle happened to cross into a new
edge. TraCI supplied exactly five things there: the edge list, the current edge,
the ego position (only ever used to query coverage), `getDistanceRoad`, and an
off-network signal. All five are available from sumolib, and `route_engine.py`
already computed distances that way with no TraCI at all.

Dropping it is close to semantics-preserving because
`sumo/Esch-Belval.train.sumocfg` already removed background traffic — the ego
vehicle was alone, so TraCI was contributing no interaction fidelity, just a
process, a port and a round-trip per step. What does change:

  * one `step()` is now exactly one edge, instead of "advance until the distance
    to goal changes". That removes a hidden variable-duration step and makes the
    MDP well defined.
  * within-edge position sampling is replaced by the 5-samples-per-edge table
    (mean / min / outage fraction), which is strictly more informative about
    coverage holes than one arbitrary in-transit sample.
  * "left the network" becomes "this junction has no successors".

`backend="traci"` is intentionally NOT implemented: it would need to reproduce
the old env's variable-duration step to be a meaningful comparison, and the old
env remains available for exactly that purpose.

Distances: one reverse Dijkstra per goal
----------------------------------------
Road distance to the goal is needed for every candidate at every step. Calling
`net.getShortestPath` for each would dominate the runtime, so instead a single
reverse Dijkstra from the goal yields distances for ALL edges at once, cached per
goal. That is milliseconds for ~2.2k edges and turns a per-step graph search into
a dict lookup.
"""

import heapq
import os
import sys
from typing import Dict, List, Optional, Sequence, Tuple

import gymnasium as gym
import numpy as np

sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from coverage.coverage_map import CoverageMap
from env.action_ordering import MAX_ACTIONS, canonical_candidates
from env.obs_builder import OBS_DIM, RouteObsBuilder
from env.reward import RewardWeights, edge_cost, step_reward
from models.action_mask_model import observation_space as mask_obs_space


class RouteEnv(gym.Env):
    """Goal-conditioned, map-randomised routing environment."""

    metadata = {"render_modes": []}

    def __init__(self, env_config: Optional[dict] = None):
        cfg = dict(env_config or {})
        self.cfg = cfg

        import sumolib
        self.net_file = cfg["sumo_net_file"]
        self.net = sumolib.net.readNet(self.net_file)

        # ---- graph (forward + reverse), non-internal edges only
        self.edges: List[str] = [e.getID() for e in self.net.getEdges()
                                 if not e.getID().startswith(":")]
        self.edge_set = set(self.edges)
        self.graph: Dict[str, List[str]] = {}
        self.rgraph: Dict[str, List[str]] = {e: [] for e in self.edges}
        self.length: Dict[str, float] = {}
        for e in self.edges:
            edge = self.net.getEdge(e)
            try:
                self.length[e] = float(edge.getLength())
            except Exception:
                self.length[e] = 1.0
            succ = [o.getID() for o in edge.getOutgoing()
                    if o.getID() in self.edge_set]
            self.graph[e] = succ
            for s in succ:
                self.rgraph[s].append(e)

        # ---- coverage map pool
        self.maps: List[CoverageMap] = self._load_maps(cfg)
        if not self.maps:
            raise ValueError("RouteEnv needs at least one coverage map")
        self.real_map_names = set(cfg.get("real_map_names", []))
        self.p_real = float(cfg.get("p_real", 0.0))

        # ---- objective
        w = cfg.get("reward_weights") or {}
        self.weights = RewardWeights(**w) if isinstance(w, dict) else w
        self.cov_scale = float(cfg.get("COVERAGE_WEIGHT_SCALE", 1.0))
        self.qos_scale = float(cfg.get("QOS_WEIGHT_SCALE", 1.0))
        self.out_scale = float(cfg.get("OUT_WEIGHT_SCALE", 1.0))
        # Per-episode reward normalisation. reward_scale = 0 restores the old
        # absolute scale, so a run can be reproduced bit for bit; any positive
        # value makes the shortest path cost exactly that much, whatever the OD.
        self.reward_scale = float(cfg.get("reward_scale", 100.0))
        self.shaping_scale = float(cfg.get("shaping_scale", 1.0))
        self.sp_cost = 1.0
        self.cost_norm = 1.0

        # ---- OD sampling
        self.route_set: List[Tuple[str, str]] = [
            (p["start"], p["end"]) if isinstance(p, dict) else tuple(p)
            for p in cfg.get("route_set", [])
        ]
        self.p_route_set = float(cfg.get("p_route_set", 1.0 if self.route_set else 0.0))
        self.od_dist_range = tuple(cfg.get("od_dist_range", (500.0, 4000.0)))
        self.max_episode_steps_cap = int(cfg.get("MAX_EPISODE_STEPS", 200))
        self.step_budget_factor = float(cfg.get("step_budget_factor", 3.0))
        self.min_episode_steps = int(cfg.get("min_episode_steps", 40))
        self.verbose = bool(cfg.get("verbose", False))

        # ---- spaces
        bounds = self._map_bounds()
        self.obs_builder = RouteObsBuilder(self.net, *bounds)
        self.action_space = gym.spaces.Discrete(MAX_ACTIONS)
        self.observation_space = mask_obs_space(OBS_DIM, MAX_ACTIONS)

        # ---- caches / episode state
        self._dist_cache: Dict[str, Dict[str, float]] = {}
        self._cand_cache: Dict[str, Tuple[List[str], List[float], int]] = {}
        self._graph_ahead_cache: Dict[object, Dict[str, Tuple[float, ...]]] = {}
        self._graph_ahead: Dict[str, Tuple[float, ...]] = {}
        self.branch_edges = [e for e in self.edges if len(self.graph[e]) >= 2]

        seed = cfg.get("seed")
        try:
            worker = env_config.worker_index  # type: ignore[attr-defined]
        except AttributeError:
            worker = 0
        self.np_random_local = np.random.default_rng(
            None if seed is None else int(seed) + int(worker) * 7919)

        self.map: Optional[CoverageMap] = None
        self.start_edge = self.goal_edge = ""
        self.current_edge = ""
        self.route: List[str] = []
        self.visited: set = set()
        self.step_count = 0
        self.max_episode_steps = self.max_episode_steps_cap
        self.dist_to_goal: Dict[str, float] = {}
        self.road_dist_initial = 1.0
        self.cum_reward = 0.0
        self.cum_cost = 0.0
        self._sinr_trace: List[float] = []
        self._qos_trace: List[float] = []
        self._outage_trace: List[float] = []

    # ------------------------------------------------------------------ setup

    def _load_maps(self, cfg) -> List[CoverageMap]:
        maps = cfg.get("maps")
        if maps:
            return list(maps)
        paths = cfg.get("map_paths") or []
        if isinstance(paths, str):
            import glob
            paths = sorted(glob.glob(paths))
        return [CoverageMap.from_npz(p) for p in paths]

    def _map_bounds(self) -> Tuple[float, float, float, float]:
        import xml.etree.ElementTree as ET
        loc = ET.parse(self.net_file).getroot().find("location")
        return tuple(float(v) for v in loc.get("convBoundary").split(","))

    # -------------------------------------------------------------- distances

    def _dist_table(self, goal: str) -> Dict[str, float]:
        """Road distance from every edge to `goal`, via one reverse Dijkstra."""
        cached = self._dist_cache.get(goal)
        if cached is not None:
            return cached

        dist = {goal: 0.0}
        pq = [(0.0, goal)]
        seen = set()
        while pq:
            d, node = heapq.heappop(pq)
            if node in seen:
                continue
            seen.add(node)
            for pred in self.rgraph.get(node, ()):
                nd = d + self.length.get(node, 1.0)
                if nd < dist.get(pred, float("inf")):
                    dist[pred] = nd
                    heapq.heappush(pq, (nd, pred))

        if len(self._dist_cache) > 512:      # bound memory under random ODs
            self._dist_cache.clear()
        self._dist_cache[goal] = dist
        return dist

    def _candidates(self, edge: str) -> Tuple[List[str], List[float], int]:
        c = self._cand_cache.get(edge)
        if c is None:
            c = canonical_candidates(self.net, edge, MAX_ACTIONS)
            self._cand_cache[edge] = c
        return c

    # ----------------------------------------------------------- OD sampling

    def _sample_od(self) -> Tuple[str, str]:
        rng = self.np_random_local
        if self.route_set and rng.random() < self.p_route_set:
            s, d = self.route_set[int(rng.integers(len(self.route_set)))]
            if s in self.edge_set and d in self.edge_set:
                return s, d

        lo, hi = self.od_dist_range
        for _ in range(200):
            goal = self.branch_edges[int(rng.integers(len(self.branch_edges)))]
            table = self._dist_table(goal)
            reachable = [e for e, d in table.items() if lo <= d <= hi and e != goal]
            if not reachable:
                continue
            start = reachable[int(rng.integers(len(reachable)))]
            if self._candidates(start)[0]:
                return start, goal

        # Fallback: whatever the route set offers, else any connected pair.
        if self.route_set:
            return self.route_set[0]
        for e in self.branch_edges:
            succ = self.graph[e]
            if succ:
                return e, succ[0]
        raise RuntimeError("could not sample any OD pair")

    def _sample_map(self) -> CoverageMap:
        rng = self.np_random_local
        if self.real_map_names and rng.random() < self.p_real:
            real = [m for m in self.maps if m.name in self.real_map_names]
            if real:
                return real[int(rng.integers(len(real)))]
        pool = [m for m in self.maps if m.name not in self.real_map_names] or self.maps
        return pool[int(rng.integers(len(pool)))]

    # ---------------------------------------------------------------- gym API

    def reset(self, *, seed=None, options=None):
        super().reset(seed=seed)
        opts = options or {}

        self.map = opts.get("coverage_map") or self._sample_map()
        if "start_edge" in opts and "dest_edge" in opts:
            self.start_edge, self.goal_edge = opts["start_edge"], opts["dest_edge"]
        else:
            self.start_edge, self.goal_edge = self._sample_od()

        self.dist_to_goal = self._dist_table(self.goal_edge)
        self.current_edge = self.start_edge
        self.route = [self.start_edge]
        self.visited = {self.start_edge}
        self.step_count = 0
        self.cum_reward = 0.0
        self.cum_cost = 0.0
        self._sinr_trace, self._qos_trace, self._outage_trace = [], [], []

        d0 = self.dist_to_goal.get(self.start_edge, float("inf"))
        self.road_dist_initial = d0 if np.isfinite(d0) else self.obs_builder.diagonal

        # Per-episode difficulty baseline: what the plain shortest path costs
        # under the current objective. Everything cost-like is divided by it, so
        # a 400 m trip on a 20-mast map and a 4.5 km trip on a 3-mast map put
        # the same amount of signal in front of the learner. This is the plain
        # geometric shortest path, NOT the coverage optimum: the agent is told
        # the scale of the problem, never the solution to it.
        self._graph_ahead = self._graph_ahead_for(self.map)
        self.sp_cost = self._shortest_path_cost()
        self.cost_norm = (self.reward_scale / self.sp_cost) \
            if (self.reward_scale > 0.0 and self.sp_cost > 1e-6) else 1.0

        # Step budget scaled to the task, rather than a flat 160 for every OD.
        hops = max(1, int(self.road_dist_initial / max(np.mean(list(self.length.values())), 1.0)))
        self.max_episode_steps = int(np.clip(self.step_budget_factor * hops,
                                             self.min_episode_steps,
                                             self.max_episode_steps_cap))
        return self._obs(), self._info(terminal=False)

    def _graph_ahead_for(self, cmap):
        """Road-following look-ahead for this map, built once and cached.

        Keyed by map name because an episode may switch maps; the table depends
        only on the map's edge ranks and the road graph, never on the episode.
        """
        key = getattr(cmap, "name", id(cmap))
        cached = self._graph_ahead_cache.get(key)
        if cached is None:
            from coverage.coverage_map import graph_lookahead_table
            cached = graph_lookahead_table(cmap, self.net)
            self._graph_ahead_cache[key] = cached
        return cached

    def _shortest_path_cost(self) -> float:
        """Cost of the geometric shortest path from start to goal.

        Reconstructed by walking downhill on `dist_to_goal`, which the reset has
        already built — so this costs a handful of dictionary lookups rather
        than a second Dijkstra per episode.
        """
        edge, total, seen = self.start_edge, 0.0, set()
        for _ in range(self.max_episode_steps_cap):
            if edge == self.goal_edge or edge in seen:
                break
            seen.add(edge)
            cands, _, _ = self._candidates(edge)
            if not cands:
                break
            nxt = min(cands, key=lambda c: self.dist_to_goal.get(c, float("inf")))
            if not np.isfinite(self.dist_to_goal.get(nxt, float("inf"))):
                break
            total += edge_cost(self.map.edge(nxt), self.weights, self.cov_scale,
                               self.qos_scale, self.out_scale)
            edge = nxt
        # A degenerate walk (goal unreachable downhill) would give a tiny
        # baseline and blow the normaliser up, so fall back on a length-based
        # estimate rather than trusting it.
        floor = self.weights.w_len * self.road_dist_initial / 100.0
        return max(total, floor, 1e-6)

    def step(self, action: int):
        assert self.map is not None, "reset() before step()"
        action = int(action)
        cands, turns, out_deg = self._candidates(self.current_edge)

        # Masking should make this impossible; assert rather than silently
        # substituting, which is what the old env did (and which mis-assigned
        # credit to an action that was never executed).
        assert cands, f"step() at dead end {self.current_edge}"
        assert 0 <= action < len(cands), (
            f"masked action violated: action={action}, {len(cands)} candidates "
            f"at {self.current_edge}"
        )

        prev_dist = self.dist_to_goal.get(self.current_edge, self.road_dist_initial)
        nxt = cands[action]
        revisited = nxt in self.visited

        self.current_edge = nxt
        self.route.append(nxt)
        self.visited.add(nxt)
        self.step_count += 1

        new_dist = self.dist_to_goal.get(nxt, prev_dist)
        if not np.isfinite(new_dist):
            new_dist = prev_dist

        ec = self.map.edge(nxt)
        if ec is not None:
            self._sinr_trace.append(ec.mean_sinr)
            self._qos_trace.append(ec.mean_qos)
            self._outage_trace.append(ec.outage_frac)

        goal_reached = (nxt == self.goal_edge)
        next_cands, _, _ = self._candidates(nxt)
        dead_end = (not next_cands) and not goal_reached
        truncated = (not goal_reached) and (not dead_end) and \
                    (self.step_count >= self.max_episode_steps)

        reward = step_reward(
            ec, prev_dist, new_dist, self.weights,
            goal_reached=goal_reached, revisited=revisited, dead_end=dead_end,
            cov_scale=self.cov_scale, qos_scale=self.qos_scale, out_scale=self.out_scale,
            cost_norm=self.cost_norm, shaping_scale=self.shaping_scale,
        )
        self.cum_reward += reward
        self.cum_cost += edge_cost(ec, self.weights, self.cov_scale,
                                   self.qos_scale, self.out_scale)

        terminated = goal_reached or dead_end
        obs = self._obs() if not terminated else self._obs(terminal=True)
        info = self._info(terminal=terminated or truncated,
                          goal_reached=goal_reached, dead_end=dead_end,
                          truncated=truncated)
        return obs, reward, terminated, truncated, info

    # ------------------------------------------------------------- internals

    def _obs(self, terminal: bool = False) -> Dict[str, np.ndarray]:
        cands, turns, out_deg = self._candidates(self.current_edge)
        if terminal or not cands:
            # Terminal observation is never acted upon; emit a zero vector with a
            # single legal slot so the mask stays well formed.
            obs = np.zeros(OBS_DIM, dtype=np.float32)
            mask = np.zeros(MAX_ACTIONS, dtype=np.float32)
            mask[0] = 1.0
            return {"observations": obs, "action_mask": mask}

        return self.obs_builder.build(
            current_edge=self.current_edge,
            goal_edge=self.goal_edge,
            coverage_map=self.map,
            candidates=cands,
            turn_angles=turns,
            true_out_degree=out_deg,
            difficulty=self.sp_cost / max(self.road_dist_initial / 100.0, 1e-6),
            graph_ahead=self._graph_ahead,
            road_dist_current=self.dist_to_goal.get(self.current_edge,
                                                    self.road_dist_initial),
            road_dist_initial=self.road_dist_initial,
            road_dist_of=self.dist_to_goal,
            visited=self.visited,
            step_count=self.step_count,
            max_steps=self.max_episode_steps,
        )

    def _info(self, terminal: bool, goal_reached: bool = False,
              dead_end: bool = False, truncated: bool = False) -> dict:
        if not terminal:
            return {}
        return {
            "goal_reached": int(goal_reached),
            "dead_end": int(dead_end),
            "truncated": int(truncated),
            "route_steps": self.step_count,
            "revisited_edges": max(0, len(self.route) - len(set(self.route))),
            "route_cost": float(self.cum_cost),
            "avg_sinr": float(np.mean(self._sinr_trace)) if self._sinr_trace else 0.0,
            "min_sinr": float(np.min(self._sinr_trace)) if self._sinr_trace else 0.0,
            "avg_qos": float(np.mean(self._qos_trace)) if self._qos_trace else 0.0,
            "mean_outage_frac": float(np.mean(self._outage_trace)) if self._outage_trace else 0.0,
            "map_name": self.map.name if self.map else "",
            "map_n_gnb": self.map.n_gnb if self.map else 0,
            # Echoed back so training can verify the curriculum actually reached
            # the environment instead of assuming it did.
            "coverage_scale": float(self.cov_scale),
            "qos_scale": float(self.qos_scale),
            "out_scale": float(self.out_scale),
        }

    # ----------------------------------------------------- curriculum hooks

    def set_curriculum(self, cov_scale: float, qos_scale: float, out_scale: float,
                       p_real: Optional[float] = None,
                       p_route_set: Optional[float] = None,
                       od_dist_range: Optional[Tuple[float, float]] = None,
                       shaping_scale: Optional[float] = None) -> None:
        self.cov_scale = float(cov_scale)
        self.qos_scale = float(qos_scale)
        self.out_scale = float(out_scale)
        if shaping_scale is not None:
            self.shaping_scale = float(shaping_scale)
        if p_real is not None:
            self.p_real = float(p_real)
        if p_route_set is not None:
            self.p_route_set = float(p_route_set)
        if od_dist_range is not None:
            self.od_dist_range = tuple(od_dist_range)

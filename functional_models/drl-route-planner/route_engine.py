# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
"""
route_engine.py
================
Inference engine behind the gRPC service: given a start edge and a destination
edge, return the route the trained policy chooses, respecting coverage and QoS.

What was wrong before
---------------------
The previous implementation built the observation itself, in `_build_obs`, and
that copy had drifted from the training environment. Most consequentially it
hard-coded

    0.5,   # the sinr_norm slot

so the deployed service never consulted a Random Forest at all: every route it
returned ignored coverage entirely. Worse, `0.5` was not even a neutral value —
under the training normalisation `clip((sinr+50)/100, 0, 1)` it corresponds to
0 dB, while real values sat around 0.74, so the policy was fed an input it had
never seen.

How that class of bug is now prevented
--------------------------------------
This engine does not build observations. It drives the SAME `RouteEnv` that
training uses, and `RouteEnv` builds observations through the same
`RouteObsBuilder`. There is one code path, so inference and training cannot
diverge again — no amount of future editing can reintroduce a private copy of
the observation layout.

A coverage map is now required
------------------------------
Because coverage genuinely enters the decision, the server has to be told WHICH
coverage map to serve. That is a cached `.npz` (about 250 KB), so startup is
immediate instead of unpickling gigabytes of Random Forest. When a new map is
baked from a new Simu5G run, point `--coverage-map` at it; nothing else changes.

The public interface is unchanged
---------------------------------
`DRLRouteEngine(checkpoint_path, max_steps=..., max_revisit_ratio=...,
max_detour_ratio=...)` with `.compute_optimal_route(start, dest) -> list[str]`,
so `grpc_service.py` and every existing gRPC client keep working as before.

Anti-loop fallback
------------------
Retained, but it should now rarely fire: action masking makes illegal moves
impossible and goal conditioning removes the main cause of wandering. If it
fires often, that is a signal about the checkpoint, not about the network.
"""

import json
import os
import sys
from typing import List, Optional

import numpy as np

repo_path = os.path.dirname(os.path.abspath(__file__))
if repo_path not in sys.path:
    sys.path.append(repo_path)

# Registers the custom action-masking model under its catalog name. This import
# MUST happen before Policy.from_checkpoint, or restoring the checkpoint fails
# with an unknown custom_model.
import models.action_mask_model  # noqa: F401

from coverage.coverage_map import CoverageMap
from env.reward import RewardWeights
from env.route_env import RouteEnv

DEFAULT_NET = os.path.join("sumo", "Esch-Belval.net.xml")
DEFAULT_COVERAGE_MAP = os.path.join("coverage_cache", "giuseppe17_train25.npz")

# Keys of RewardWeights that train_route_generalist.py records in run_meta.json.
_WEIGHT_KEYS = ("r_goal", "w_len", "w_cov", "w_qos", "p_out", "p_loop", "p_dead", "gamma")


def _weights_from_run_meta(checkpoint_path: str) -> Optional[dict]:
    """Recover the objective weights the checkpoint was trained with.

    Two observation features - the episode difficulty and the candidate cost -
    are computed from these weights, so serving a policy under the dataclass
    defaults (w_cov=1.5, p_out=8.0) instead of the trained ones (10.0 / 20.0)
    silently changes the routes: they diverge from the rollouts the KPIs were
    measured on. run_meta.json is written next to every exported checkpoint, so
    the correct values travel with the policy instead of living in a shell
    history somewhere.
    """
    for candidate in (os.path.join(checkpoint_path, "run_meta.json"),
                      os.path.join(os.path.dirname(checkpoint_path), "run_meta.json")):
        if not os.path.exists(candidate):
            continue
        try:
            with open(candidate, encoding="utf-8") as fh:
                args = json.load(fh).get("args", {})
        except Exception as err:
            print(f"[DRLRouteEngine] WARNING: unreadable {candidate}: {err}")
            return None
        base = RewardWeights().as_dict()
        weights = {k: (args[k] if args.get(k) is not None else base[k]) for k in _WEIGHT_KEYS}
        print(f"[DRLRouteEngine] Objective weights from {os.path.basename(candidate)}: "
              + ", ".join(f"{k}={weights[k]}" for k in ("w_len", "w_cov", "w_qos", "p_out")))
        return weights
    print("[DRLRouteEngine] WARNING: no run_meta.json beside the checkpoint; "
          "falling back to RewardWeights() defaults. Routes may differ from the "
          "evaluated ones if the policy was trained with other weights.")
    return None


class DRLRouteEngine:
    def __init__(
        self,
        checkpoint_path: str,
        max_steps: int = 300,
        max_revisit_ratio: float = 0.35,
        max_detour_ratio: float = 3.0,
        coverage_map: Optional[str] = None,
        net_file: Optional[str] = None,
        reward_weights: Optional[dict] = None,
    ):
        print("[DRLRouteEngine] Initializing...")
        print(f"[DRLRouteEngine] Checkpoint: {checkpoint_path}")

        def _abs(p):
            return p if os.path.isabs(p) else os.path.join(repo_path, p)

        map_path = _abs(coverage_map or DEFAULT_COVERAGE_MAP)
        net_path = _abs(net_file or DEFAULT_NET)
        if not os.path.exists(map_path):
            raise FileNotFoundError(
                f"coverage map not found: {map_path}\n"
                "Bake one first, e.g.:\n"
                "  python tools/build_coverage_cache.py real --name native "
                "--cp-model <sinr.pkl> --qos-model <qos.pkl>"
            )

        self.coverage_map = CoverageMap.from_npz(map_path)
        print(f"[DRLRouteEngine] Coverage map: {self.coverage_map.name} "
              f"({os.path.getsize(map_path)/1024:.0f} KB, "
              f"n_gnb={self.coverage_map.n_gnb or 'unknown'}, "
              f"offset={self.coverage_map.calibration_offset_db:+.1f} dB)")

        self.max_steps = max(1, int(max_steps))
        self.max_revisit_ratio = float(max_revisit_ratio)
        self.max_detour_ratio = float(max_detour_ratio)

        # The very same environment used for training: one observation code path.
        self.env = RouteEnv({
            "sumo_net_file": net_path,
            "maps": [self.coverage_map],
            "reward_weights": (reward_weights
                               or _weights_from_run_meta(_abs(checkpoint_path))
                               or RewardWeights().as_dict()),
            "MAX_EPISODE_STEPS": self.max_steps,
            "seed": 0,
        })
        self.edge_set = self.env.edge_set

        print("[DRLRouteEngine] Restoring policy...")
        import ray
        from ray.rllib.policy.policy import Policy

        ray.init(ignore_reinit_error=True, log_to_driver=False)
        self.policy = Policy.from_checkpoint(_abs(checkpoint_path))
        self._check_obs_width()
        print(f"[DRLRouteEngine] Ready. inference controls: max_steps={self.max_steps}, "
              f"max_revisit_ratio={self.max_revisit_ratio}, "
              f"max_detour_ratio={self.max_detour_ratio}")

    def _check_obs_width(self) -> None:
        """Refuse to serve a policy whose input width is not the one we build.

        Without this the mismatch only shows up as "mat1 and mat2 shapes cannot
        be multiplied" once per request, and the server answers every call with
        a one-edge route. The usual cause is the graph look-ahead: policies
        trained before it expect 71 features, the current builder emits 79, and
        ROUTE_OBS_LEGACY71=1 switches back.
        """
        from env.obs_builder import OBS_DIM

        # RLlib exposes the FLATTENED Box on `observation_space` (71 + 4 mask
        # entries = 75 here) and keeps the Dict the model consumes on
        # `original_space`. Reading the flat one would compare 75 against 71 and
        # fire on every checkpoint, so unwrap first.
        space = getattr(self.policy, "observation_space", None)
        space = getattr(space, "original_space", space)
        inner = getattr(space, "spaces", {}).get("observations") if space is not None else None
        expected = int(inner.shape[0]) if inner is not None and inner.shape else None
        if expected is None or expected == OBS_DIM:
            return
        raise RuntimeError(
            f"observation width mismatch: the checkpoint expects {expected} "
            f"features, this build produces {OBS_DIM}. Start the server with "
            f"--obs-dim {expected}, or set ROUTE_OBS_LEGACY71="
            f"{'1' if expected == 71 else '0'} before importing this module."
        )

    # ------------------------------------------------------------------ public

    def compute_optimal_route(self, start_edge_id: str, dest_edge_id: str) -> List[str]:
        print(f"[RouteEngine] > Request: '{start_edge_id}' => '{dest_edge_id}'")

        if start_edge_id not in self.edge_set:
            print(f"[RouteEngine] ERROR: unknown start edge '{start_edge_id}'")
            return []
        if dest_edge_id not in self.edge_set:
            print(f"[RouteEngine] ERROR: unknown destination edge '{dest_edge_id}'")
            return []
        if start_edge_id == dest_edge_id:
            return [start_edge_id]

        try:
            obs, _ = self.env.reset(options={
                "coverage_map": self.coverage_map,
                "start_edge": start_edge_id,
                "dest_edge": dest_edge_id,
            })
        except Exception as err:
            print(f"[RouteEngine] ERROR during reset: {err}")
            return []

        baseline = self._shortest_path_length(start_edge_id, dest_edge_id)
        reached = False

        for _ in range(self.max_steps):
            try:
                action, _state, _extra = self.policy.compute_single_action(
                    obs, explore=False)
            except Exception as err:
                print(f"[RouteEngine] inference error: {err}")
                break

            action = int(action[0]) if isinstance(action, (tuple, list, np.ndarray)) \
                else int(action)
            try:
                obs, _r, terminated, truncated, _info = self.env.step(action)
            except AssertionError as err:
                # The mask should make this unreachable; surface it rather than
                # silently substituting another edge (which is what the old
                # implementation did, mis-attributing the decision).
                print(f"[RouteEngine] masked-action violation: {err}")
                break
            except Exception as err:
                print(f"[RouteEngine] step error: {err}")
                break

            route = self.env.route
            if route and route[-1] == dest_edge_id:
                reached = True
                break

            if self._should_fallback(route, baseline):
                tail = self._shortest_path_edges(route[-1], dest_edge_id)
                if tail:
                    print(f"[RouteEngine] anti-loop fallback at {route[-1]}")
                    route.extend(tail[1:])
                    reached = route[-1] == dest_edge_id
                break

            if terminated or truncated:
                break

        route = list(self.env.route)
        stats = self._route_stats(route)
        print(f"[RouteEngine] < {len(route)} edges, "
              f"{'reached' if reached else 'DID NOT reach'} destination; "
              f"avg_sinr={stats['avg_sinr']:.2f} dB, min={stats['min_sinr']:.2f} dB, "
              f"outage_edges={stats['outage_edges']}")
        return route

    def route_report(self, route: List[str]) -> dict:
        """Coverage/QoS summary of a route, for diagnostics and demos."""
        return self._route_stats(route)

    # --------------------------------------------------------------- internals

    def _route_stats(self, route: List[str]) -> dict:
        recs = [self.coverage_map.edge(e) for e in route]
        recs = [r for r in recs if r is not None]
        if not recs:
            return {"avg_sinr": float("nan"), "min_sinr": float("nan"),
                    "avg_qos": float("nan"), "outage_edges": 0, "length_m": 0.0}
        return {
            "avg_sinr": float(np.mean([r.mean_sinr for r in recs])),
            "min_sinr": float(np.min([r.min_sinr for r in recs])),
            "avg_qos": float(np.mean([r.mean_qos for r in recs])),
            "outage_edges": int(sum(1 for r in recs if r.outage_frac > 0)),
            "length_m": float(sum(r.length_m for r in recs)),
        }

    def _shortest_path_edges(self, start: str, dest: str) -> List[str]:
        try:
            path, _ = self.env.net.getShortestPath(self.env.net.getEdge(start),
                                                   self.env.net.getEdge(dest))
            return [e.getID() for e in path] if path else []
        except Exception:
            return []

    def _shortest_path_length(self, start: str, dest: str) -> float:
        try:
            _, cost = self.env.net.getShortestPath(self.env.net.getEdge(start),
                                                   self.env.net.getEdge(dest))
            return float(cost) if cost else 1.0
        except Exception:
            return 1.0

    def _route_length_m(self, route: List[str]) -> float:
        return float(sum(self.env.length.get(e, 0.0) for e in route))

    def _should_fallback(self, route: List[str], baseline_m: float) -> bool:
        if not route:
            return False
        if self.max_revisit_ratio >= 0.0:
            revisits = len(route) - len(set(route))
            if revisits / max(len(route), 1) > self.max_revisit_ratio:
                return True
        if self.max_detour_ratio >= 0.0 and baseline_m > 0:
            if self._route_length_m(route) / baseline_m > self.max_detour_ratio:
                return True
        return False

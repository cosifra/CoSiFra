# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
"""
env/reward.py
==============
THE single definition of the routing objective. Both the learning environment
and the Dijkstra oracle import `edge_cost` from here, so it is impossible for
them to silently optimise different things.

What changed versus the old reward, and why
-------------------------------------------
The old `multi_objective_reward_system` (route_planner_env.py:250-281) paid a
per-step BONUS proportional to the absolute coverage level:

    + 5 * clip((sinr - 15)/10, -2, 2)      up to +10 per step
    + 10 * qos_zscore                      up to about +29 per step
    - 1.0                                  step penalty

so loitering in a well-covered area was strictly profitable, and only the
loop penalty stopped the agent from exploiting it. Worse, an objective built
from unbounded per-step bonuses has no computable optimum, so there was nothing
to measure a policy against.

Here coverage becomes a per-step COST instead:

    edge_cost(e) = w_len * length(e)/100
                 + w_cov * (1 - min_sinr_rank(e))
                 + w_qos * (1 - mean_qos_rank(e))
                 + P_out * outage_frac(e)

Every term is >= 0, so the objective is a well-posed coverage-penalised
shortest path: "reach the goal while spending as little time as possible on
badly covered road". That has an exact optimum, computable by Dijkstra, which
is what makes the regret metric G meaningful.

Progress toward the goal is handled by potential-based shaping instead of a
raw distance-delta term:

    Phi(s) = -w_len * road_dist(s) / 100
    shaping = gamma * Phi(s') - Phi(s)

By Ng et al. (1999) this provably does not change the optimal policy — it only
makes the credit assignment easier. The old `15 * (prev_dist - cur_dist)/100`
term was NOT potential-based (no discounting of the successor potential), so it
could and did distort the optimum.

Relative vs absolute, kept separate on purpose
----------------------------------------------
* `w_cov` / `w_qos` act on RANKS, which are scale-free and therefore comparable
  across maps with different transmitter counts (see coverage/coverage_map.py).
* `P_out` acts on `outage_frac`, an ABSOLUTE quantity measured against the
  physical threshold OUTAGE_DB = 15 dB. This is the one term that must not be
  ranked: being below the service threshold is a fact about the radio link, not
  a fact about how this map compares to itself.

Curriculum
----------
`cov_scale`, `qos_scale` and `out_scale` are ramped from 0 to 1 early in
training so the agent first learns to reach the goal at all, then learns to do
it through good coverage. `w_len` and `r_goal` are never ramped: changing them
would move the target the agent is chasing.
"""

from dataclasses import dataclass, asdict
from typing import Optional

from coverage.coverage_map import OUTAGE_DB, EdgeCoverage


@dataclass
class RewardWeights:
    """Objective weights. Defaults are the trained configuration."""
    r_goal: float = 200.0     # terminal bonus for reaching the destination
    w_len: float = 1.0        # cost per 100 m travelled
    w_cov: float = 1.5        # cost for poor SINR rank (relative channel)
    w_qos: float = 0.5        # cost for poor QoS rank (relative channel)
    p_out: float = 8.0        # cost per unit outage fraction (absolute channel)
    p_loop: float = 5.0       # penalty for re-entering an already visited edge
    p_dead: float = 50.0      # penalty for ending on a dead end
    gamma: float = 0.995      # must match the PPO discount for correct shaping

    def as_dict(self):
        return asdict(self)


def edge_cost(ec: Optional[EdgeCoverage],
              w: RewardWeights,
              cov_scale: float = 1.0,
              qos_scale: float = 1.0,
              out_scale: float = 1.0,
              fallback_length_m: float = 100.0) -> float:
    """Non-negative cost of traversing one edge. Shared with the oracle.

    An unknown edge is charged length only: neither free (which would attract
    the agent to gaps in the table) nor forbidden (which would disconnect the
    graph).
    """
    if ec is None:
        return w.w_len * fallback_length_m / 100.0

    # Every term is per 100 METRES, not per edge. This matters: charging coverage
    # per edge while charging length per metre makes the two incommensurable, and
    # covering the same ground with 10 long edges then costs a tenth of what 40
    # short edges cost under identical radio conditions. The objective would
    # reward using few long arcs rather than good coverage — and it did: with
    # w_cov=10 the agent cut episodes from 131 to 40 edges while letting the
    # outage fraction rise 500x, and the oracle's apparent coverage advantage was
    # partly just edge-count minimisation (its routes had 17% longer edges than
    # the shortest path).
    #
    # Weighting by length makes the quantity physically meaningful: DISTANCE
    # TRAVELLED through poorly covered ground, which is what "minimise time spent
    # on badly covered road" was always supposed to mean, and it makes the units
    # of all four terms agree.
    per_100m = ec.length_m / 100.0
    cost = w.w_len * per_100m
    if w.w_cov and cov_scale:
        cost += w.w_cov * cov_scale * (1.0 - ec.min_sinr_rank) * per_100m
    if w.w_qos and qos_scale:
        cost += w.w_qos * qos_scale * (1.0 - ec.mean_qos_rank) * per_100m
    if w.p_out and out_scale:
        cost += w.p_out * out_scale * ec.outage_frac * per_100m
    return float(cost)


def potential(road_dist_m: float, w: RewardWeights) -> float:
    """Phi(s) for potential-based shaping: closer to the goal is higher."""
    return -w.w_len * float(road_dist_m) / 100.0


def shaping_term(road_dist_before: float, road_dist_after: float,
                 w: RewardWeights) -> float:
    """gamma * Phi(s') - Phi(s). Provably policy-invariant (Ng et al., 1999)."""
    return w.gamma * potential(road_dist_after, w) - potential(road_dist_before, w)


def step_reward(ec: Optional[EdgeCoverage],
                road_dist_before: float,
                road_dist_after: float,
                w: RewardWeights,
                *,
                goal_reached: bool = False,
                revisited: bool = False,
                dead_end: bool = False,
                cov_scale: float = 1.0,
                qos_scale: float = 1.0,
                out_scale: float = 1.0,
                cost_norm: float = 1.0,
                shaping_scale: float = 1.0) -> float:
    """Full per-step reward for entering one edge.

    `cost_norm` rescales the two distance-like terms (edge cost and shaping) so
    that an episode's return no longer depends on how long the trip is or how
    dense the network is. Without it the return is dominated by the OD draw:
    measured on the trained configuration, returns ranged over ~616 points
    across episodes while the entire difference between the shortest path and
    the coverage optimum was worth ~7 — a 1% signal that PPO's advantage
    estimate cannot separate from the noise. With the per-episode baseline
    divided out, the same decision is worth tens of percent of the spread.
    The terminal bonuses stay absolute, because "arrived" is worth the same
    everywhere; they are meant to be tuned on the NORMALISED scale.

    `shaping_scale` fades the goal-distance potential. That term is the easiest
    signal in the whole reward and it says "go towards the goal", i.e. it
    describes the shortest path — useful to bootstrap reaching, harmful once
    the remaining thing to learn is which of two equally direct roads is better
    covered. Potential-based shaping leaves the optimum untouched (Ng et al.,
    1999) whatever the scale, so annealing it is safe.
    """
    r = -edge_cost(ec, w, cov_scale, qos_scale, out_scale) * cost_norm
    r += shaping_term(road_dist_before, road_dist_after, w) * cost_norm * shaping_scale
    if goal_reached:
        r += w.r_goal
    if revisited:
        r -= w.p_loop
    if dead_end:
        r -= w.p_dead
    return float(r)


def route_cost(route, coverage_map, w: RewardWeights,
               cov_scale: float = 1.0, qos_scale: float = 1.0,
               out_scale: float = 1.0) -> float:
    """Objective cost of a whole route. The start edge is free (see the oracle:
    cost is charged on the HEAD of each arc)."""
    total = 0.0
    for eid in route[1:]:
        total += edge_cost(coverage_map.edge(eid), w, cov_scale, qos_scale, out_scale)
    return total

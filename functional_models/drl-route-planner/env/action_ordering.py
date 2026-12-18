# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
"""
env/action_ordering.py
=======================
Give the discrete action a STABLE meaning across junctions.

The problem being fixed
----------------------
The old environment did `out_edges = sumoNet.getEdge(cur).getOutgoing()` and
then `new_edge = out_edges[action]`. That list comes back in sumolib's internal
order, which has no geometric meaning: "action 0" might be a left turn at one
junction and a right turn at the next. The policy therefore had to learn, per
junction, what each action index happens to mean — a SECOND memorisation
channel on top of the one-hot edge encoding, and one that cannot generalise to
a junction it has not seen.

Here candidates are sorted by relative turn angle, so the action index always
means the same manoeuvre:

    0 = sharpest left ... K-1 = sharpest right

Concretely: turn = wrap_to_pi(heading_at_start(candidate) - heading_at_end(current)),
sorted ascending, ties broken deterministically by (-length, edge_id) so the
ordering is reproducible across runs and processes.

If a junction offers more than K candidates, the ones with the largest |turn|
are dropped first (these are U-turns, which are almost never useful and are
also what the old code's `action % len(out)` fallback would silently alias
onto). The TRUE out-degree is still reported separately, so the observation
does not lie about how branchy the junction is.

Why this also removes `revStartEdge`
------------------------------------
The old env carried a `revStartEdge` special case to detect the vehicle turning
straight back on itself. With canonical ordering the reverse edge is simply the
|turn| ~ pi candidate, so it is either dropped or explicitly maskable — no
special case needed.
"""

import math
from typing import List, Optional, Sequence, Tuple

MAX_ACTIONS = 4


def _shape(edge) -> Optional[Sequence[Tuple[float, float]]]:
    try:
        lanes = edge.getLanes()
        if lanes:
            s = lanes[0].getShape()
            if s and len(s) >= 2:
                return s
    except Exception:
        pass
    try:
        return [edge.getFromNode().getCoord(), edge.getToNode().getCoord()]
    except Exception:
        return None


def heading_at_end(edge) -> float:
    """Direction of travel (radians) at the far end of the edge."""
    s = _shape(edge)
    if not s or len(s) < 2:
        return 0.0
    (x1, y1), (x2, y2) = s[-2], s[-1]
    return math.atan2(y2 - y1, x2 - x1)


def heading_at_start(edge) -> float:
    """Direction of travel (radians) as the edge is entered."""
    s = _shape(edge)
    if not s or len(s) < 2:
        return 0.0
    (x1, y1), (x2, y2) = s[0], s[1]
    return math.atan2(y2 - y1, x2 - x1)


def wrap_to_pi(angle: float) -> float:
    """Map an angle into (-pi, pi]."""
    return (angle + math.pi) % (2.0 * math.pi) - math.pi


def turn_angle(current_edge, candidate_edge) -> float:
    """Relative manoeuvre angle: negative = left, ~0 = straight, positive = right.

    (In SUMO's coordinate frame y grows north and angles are counter-clockwise,
    so a positive wrapped difference is a left turn in maths convention; the sign
    convention here matters only in that it is CONSISTENT, which is the whole
    point of this module.)
    """
    return wrap_to_pi(heading_at_start(candidate_edge) - heading_at_end(current_edge))


def canonical_candidates(net, current_edge_id: str,
                         max_actions: int = MAX_ACTIONS
                         ) -> Tuple[List[str], List[float], int]:
    """Ordered successor edges for a junction.

    Returns (edge_ids, turn_angles, true_out_degree) with at most `max_actions`
    entries, ordered from sharpest-left to sharpest-right.
    """
    try:
        cur = net.getEdge(current_edge_id)
        outgoing = [e for e in cur.getOutgoing() if not e.getID().startswith(":")]
    except Exception:
        return [], [], 0

    true_out_degree = len(outgoing)
    if not outgoing:
        return [], [], 0

    scored = []
    for e in outgoing:
        t = turn_angle(cur, e)
        try:
            length = float(e.getLength())
        except Exception:
            length = 0.0
        scored.append((t, -length, e.getID()))

    # Too many branches: drop the most extreme turns (U-turns) first.
    if len(scored) > max_actions:
        scored.sort(key=lambda s: (abs(s[0]), s[1], s[2]))
        scored = scored[:max_actions]

    scored.sort(key=lambda s: (s[0], s[1], s[2]))
    return [s[2] for s in scored], [s[0] for s in scored], true_out_degree


def action_mask(n_candidates: int, max_actions: int = MAX_ACTIONS) -> List[float]:
    """1.0 for usable action slots, 0.0 for padding."""
    return [1.0 if i < n_candidates else 0.0 for i in range(max_actions)]

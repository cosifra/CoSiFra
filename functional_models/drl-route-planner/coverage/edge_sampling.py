# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
"""
coverage/edge_sampling.py
==========================
Sample several points along a SUMO edge, so that per-edge coverage statistics
can carry a MINIMUM and an outage fraction, not just a mean.

Why more than one point per edge
--------------------------------
`generate_edge_metrics.py` originally sampled exactly one point per edge (the
lane-0 polyline midpoint, via `polyline_midpoint`). That is enough for a mean
but blind to a short coverage hole in the middle of a long edge — and an outage
is precisely a *minimum* phenomenon, not an average one. It is also what
recovers the intra-edge variability that is otherwise lost when the environment
stops advancing a vehicle within an edge via TraCI.

`polyline_midpoint` in `generate_edge_metrics.py` is the special case
`polyline_point_at_fraction(shape, 0.5)`; this module generalizes it and that
module now delegates here.

Sampling positions
------------------
For n samples we use the cell-centre fractions f_i = (i + 0.5) / n, i.e.
n=1 -> {0.5} (identical to the old behaviour) and n=5 -> {0.1,0.3,0.5,0.7,0.9}.
Endpoint fractions 0.0 and 1.0 are deliberately avoided: those points sit on
junctions shared with adjacent edges, so they would be double-counted and would
blur the boundary between one edge and the next.

Note on resolution: `CoveragePrediction` answers from a 20 m lookup grid, so on
an edge shorter than ~20 m several samples can land in the same cell and the
min will equal the mean. That is expected and harmless — the oracle must see
exactly the same coverage the environment sees, and the environment reads that
same grid.
"""

from typing import List, Optional, Sequence, Tuple

Point = Tuple[float, float]


def polyline_length(shape: Sequence[Point]) -> float:
    """Total length of a polyline."""
    if not shape or len(shape) < 2:
        return 0.0
    total = 0.0
    for i in range(1, len(shape)):
        x1, y1 = shape[i - 1]
        x2, y2 = shape[i]
        total += ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
    return total


def polyline_point_at_fraction(shape: Sequence[Point], fraction: float) -> Optional[Point]:
    """Point at `fraction` (0..1) of the way along a polyline, by arc length."""
    if not shape:
        return None
    if len(shape) == 1:
        return shape[0]

    fraction = min(max(float(fraction), 0.0), 1.0)

    segment_lengths: List[float] = []
    total = 0.0
    for i in range(1, len(shape)):
        x1, y1 = shape[i - 1]
        x2, y2 = shape[i]
        seg = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
        segment_lengths.append(seg)
        total += seg

    if total <= 0:
        return shape[len(shape) // 2]

    target = total * fraction
    walked = 0.0
    for i, seg_len in enumerate(segment_lengths):
        if walked + seg_len >= target and seg_len > 0:
            ratio = (target - walked) / seg_len
            x1, y1 = shape[i]
            x2, y2 = shape[i + 1]
            return (x1 + ratio * (x2 - x1), y1 + ratio * (y2 - y1))
        walked += seg_len

    return shape[-1]


def sample_fractions(n: int) -> List[float]:
    """Cell-centre fractions for n samples: (i + 0.5) / n."""
    n = max(1, int(n))
    return [(i + 0.5) / n for i in range(n)]


def edge_shape(edge) -> Optional[Sequence[Point]]:
    """Lane-0 shape of an edge, falling back to the from/to node segment."""
    try:
        lanes = edge.getLanes()
        if lanes:
            shape = lanes[0].getShape()
            if shape:
                return shape
    except Exception:
        pass
    try:
        return [edge.getFromNode().getCoord(), edge.getToNode().getCoord()]
    except Exception:
        return None


def sample_edge_points(edge, n: int = 5) -> List[Point]:
    """Return up to n points spread along the edge (empty list if unusable)."""
    shape = edge_shape(edge)
    if not shape:
        return []
    points: List[Point] = []
    for f in sample_fractions(n):
        p = polyline_point_at_fraction(shape, f)
        if p is not None:
            points.append(p)
    return points


def edge_length(edge) -> float:
    """Edge length in metres, preferring SUMO's own value."""
    try:
        return float(edge.getLength())
    except Exception:
        pass
    shape = edge_shape(edge)
    return polyline_length(shape) if shape else 0.0

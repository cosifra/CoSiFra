# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
"""
coverage/coverage_map.py
=========================
A coverage map as a small, self-contained, swappable object.

Purpose
-------
The DRL agent must ADAPT to whichever coverage map it is handed, so that adding
gNodeBs to Esch-Belval later needs no retraining. Two things make that possible
and both live here:

1. **Cheap maps.** `CoveragePrediction` loads 1.5-3.4 GB of pickled Random
   Forest only to precompute a 292x213 lookup grid and then `del` the models.
   That grid is ~250 KB. Caching it as `.npz` (grids + per-edge table + stats,
   still well under 1 MB) is what makes it feasible to hold DOZENS of maps in
   RAM at once — the prerequisite for per-episode map randomisation.

2. **Scale invariance.** Raw SINR in dB is not comparable across maps: adding
   transmitters shifts the whole distribution upward. So every coverage value
   the agent observes is ALSO exposed as a RANK within this map's own on-road
   distribution. A 5-gNB and a 20-gNB map then both present a ~uniform [0,1]
   rank, and "this edge is in the good 20% of this map" means the same thing on
   both. That is the invariance the zero-shot claim rests on.

Statistics are computed over ON-ROAD cells only
-----------------------------------------------
This is subtle and load-bearing. Most of the 62,196 grid cells are not on any
road, and adding gNodeBs changes the off-road tail differently from the on-road
body (open fields far from any street move a lot; a dense junction between two
masts barely moves). Percentiles taken over the full bounding box would
therefore NOT align across maps, and the invariance would silently fail. So we
rasterise the road network into the grid, dilate by one cell, and take all
statistics inside that mask.

Relative AND absolute, with distinct roles
------------------------------------------
Both are kept, because they answer different questions:
  * **rank** -> "is this better than the alternatives ON THIS MAP?" Scale-free,
    transfers across gNodeB counts, drives the shaping cost.
  * **dB margin / outage flag** -> "am I below the physical service threshold?"
    An outage is an absolute phenomenon, so `OUTAGE_DB = 15` stays a physical
    constant on calibrated dB and is NEVER ranked.

`calibration_offset_db`: moved from code to data
------------------------------------------------
`env/route_planner_env.py:204` adds a hard-coded `SINR_BIAS_CORRECTION = 9.0`
to every raw RF prediction. Rank is invariant to a monotone shift so that
constant is irrelevant to the relative channel — but it is NOT irrelevant to the
absolute outage test. So it becomes a per-map datum applied once at bake time,
rather than a global constant baked into the environment.
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

# Physical service threshold, on calibrated dB. Never ranked.
OUTAGE_DB = 15.0
DEFAULT_GRID_RESOLUTION = 20  # metres, matches CoveragePrediction.GRID_RESOLUTION

# Column layout of `edge_feat`.
EDGE_FEAT_COLUMNS = (
    "mean_sinr",       # 0  dB, calibrated
    "min_sinr",        # 1  dB
    "max_sinr",        # 2  dB
    "mean_qos",        # 3  raw QoS_Score units
    "min_qos",         # 4
    "outage_frac",     # 5  fraction of samples below OUTAGE_DB
    "length_m",        # 6
    "mean_sinr_rank",  # 7  [0,1] within this map's on-road distribution
    "min_sinr_rank",   # 8
    "mean_qos_rank",   # 9
    "ahead_mean_rank",  # 10  look-ahead: see build_edge_table
    "ahead_min_rank",   # 11
)
COL = {name: i for i, name in enumerate(EDGE_FEAT_COLUMNS)}

# Look-ahead geometry. LOOKAHEAD_M is deliberately much larger than an edge
# (~250 m here) because the phenomenon it must expose is corridor-scale.
LOOKAHEAD_M = 600.0
LOOKAHEAD_SAMPLES = 10


@dataclass
class EdgeCoverage:
    """Per-edge coverage summary, as consumed by the observation builder."""
    edge_id: str
    mean_sinr: float
    min_sinr: float
    max_sinr: float
    mean_qos: float
    min_qos: float
    outage_frac: float
    length_m: float
    mean_sinr_rank: float
    min_sinr_rank: float
    mean_qos_rank: float
    ahead_mean_rank: float
    ahead_min_rank: float


def _strictly_increasing(q: np.ndarray) -> np.ndarray:
    """Make a quantile vector strictly increasing so np.interp is well defined."""
    q = np.maximum.accumulate(np.asarray(q, dtype=np.float64))
    span = float(q[-1] - q[0])
    eps = max(1e-9, abs(span) * 1e-9) if span else 1e-9
    return q + eps * np.arange(q.size)


@dataclass
class MapStats:
    """On-road distribution summary used for scale-invariant normalisation."""
    sinr_q: np.ndarray   # (101,) percentiles 0..100 of on-road SINR
    qos_q: np.ndarray    # (101,) percentiles 0..100 of on-road QoS
    sinr_mean: float
    sinr_std: float
    qos_mean: float
    qos_std: float
    n_road_cells: int

    @staticmethod
    def from_grids(sinr_grid: np.ndarray, qos_grid: np.ndarray,
                   road_mask: np.ndarray) -> "MapStats":
        s = sinr_grid[road_mask].astype(np.float64)
        q = qos_grid[road_mask].astype(np.float64)
        if s.size == 0:
            raise ValueError("road_mask selects no cells — rasterisation failed")
        pct = np.arange(101)
        return MapStats(
            sinr_q=_strictly_increasing(np.percentile(s, pct)),
            qos_q=_strictly_increasing(np.percentile(q, pct)),
            sinr_mean=float(s.mean()), sinr_std=float(s.std() or 1.0),
            qos_mean=float(q.mean()), qos_std=float(q.std() or 1.0),
            n_road_cells=int(s.size),
        )


_RANK_Y = np.linspace(0.0, 1.0, 101)


class CoverageMap:
    """A coverage field over the map, plus its per-edge table and statistics."""

    def __init__(self, name: str, x_min: float, y_min: float, res: float,
                 sinr_grid: np.ndarray, qos_grid: np.ndarray, road_mask: np.ndarray,
                 calibration_offset_db: float = 0.0,
                 edge_ids: Optional[Sequence[str]] = None,
                 edge_feat: Optional[np.ndarray] = None,
                 stats: Optional[MapStats] = None,
                 gnb_positions: Optional[np.ndarray] = None,
                 n_gnb: Optional[int] = None):
        self.name = name
        self.x_min, self.y_min, self.res = float(x_min), float(y_min), float(res)
        self.sinr_grid = np.asarray(sinr_grid, dtype=np.float32)
        self.qos_grid = np.asarray(qos_grid, dtype=np.float32)
        self.road_mask = np.asarray(road_mask, dtype=bool)
        self.calibration_offset_db = float(calibration_offset_db)
        self.ny, self.nx = self.sinr_grid.shape
        self.stats = stats or MapStats.from_grids(self.sinr_grid, self.qos_grid, self.road_mask)
        self.edge_ids: List[str] = list(edge_ids) if edge_ids is not None else []
        self.edge_feat = (np.asarray(edge_feat, dtype=np.float32)
                          if edge_feat is not None
                          else np.zeros((0, len(EDGE_FEAT_COLUMNS)), dtype=np.float32))
        self._edge_index = {e: i for i, e in enumerate(self.edge_ids)}
        self.gnb_positions = (np.asarray(gnb_positions, dtype=np.float64)
                              if gnb_positions is not None else None)
        self.n_gnb = int(n_gnb) if n_gnb is not None else (
            0 if self.gnb_positions is None else int(len(self.gnb_positions)))

    # ------------------------------------------------------------ grid lookups

    def _indices(self, position: Tuple[float, float]) -> Tuple[int, int]:
        x, y = position
        xi = int((min(max(x, self.x_min), self.x_min + (self.nx - 1) * self.res)
                  - self.x_min) / self.res)
        yi = int((min(max(y, self.y_min), self.y_min + (self.ny - 1) * self.res)
                  - self.y_min) / self.res)
        return min(yi, self.ny - 1), min(xi, self.nx - 1)

    def sinr(self, position) -> float:
        yi, xi = self._indices(position)
        return float(self.sinr_grid[yi, xi])

    def qos(self, position) -> float:
        yi, xi = self._indices(position)
        return float(self.qos_grid[yi, xi])

    # Drop-in aliases so a CoverageMap can replace a CoveragePrediction.
    predict = sinr
    predict_qos = qos

    # --------------------------------------------------------- normalisation

    def sinr_rank(self, value) -> np.ndarray:
        """Rank of a (calibrated dB) SINR within this map's on-road spread."""
        return np.interp(value, self.stats.sinr_q, _RANK_Y)

    def qos_rank(self, value) -> np.ndarray:
        return np.interp(value, self.stats.qos_q, _RANK_Y)

    def qos_z(self, value) -> np.ndarray:
        return (np.asarray(value, dtype=np.float64) - self.stats.qos_mean) / self.stats.qos_std

    @staticmethod
    def sinr_margin(value) -> np.ndarray:
        """Absolute dB headroom over the physical outage threshold, clipped."""
        return np.clip((np.asarray(value, dtype=np.float64) - OUTAGE_DB) / 10.0, -1.0, 1.0)

    # ------------------------------------------------------------- edge table

    def has_edge(self, edge_id: str) -> bool:
        return edge_id in self._edge_index

    def edge(self, edge_id: str) -> Optional[EdgeCoverage]:
        i = self._edge_index.get(edge_id)
        if i is None:
            return None
        r = self.edge_feat[i]
        return EdgeCoverage(edge_id, *(float(r[COL[c]]) for c in EDGE_FEAT_COLUMNS))

    def edge_row(self, edge_id: str) -> Optional[np.ndarray]:
        """Raw feature row (fast path, avoids building an EdgeCoverage)."""
        i = self._edge_index.get(edge_id)
        return None if i is None else self.edge_feat[i]

    def lookahead_ranks(self, x: float, y: float, heading: float,
                        distance: float = LOOKAHEAD_M,
                        n: int = LOOKAHEAD_SAMPLES) -> Tuple[float, float]:
        """Mean and min coverage rank along a ray, as (mean_rank, min_rank).

        Samples the coverage FIELD in a direction, ignoring the road network on
        purpose: the question being answered is "if I keep heading that way, is
        the radio environment good?", which is a property of space, not of the
        graph. Off-map samples clamp to the boundary, which is harmless.
        """
        ts = np.linspace(distance / n, distance, n)
        xs = x + np.cos(heading) * ts
        ys = y + np.sin(heading) * ts
        vals = np.array([self.sinr((float(a), float(b))) for a, b in zip(xs, ys)])
        ranks = np.asarray(self.sinr_rank(vals), dtype=np.float64)
        return float(ranks.mean()), float(ranks.min())

    def build_edge_table(self, net, samples_per_edge: int = 5) -> None:
        """Populate edge_ids / edge_feat by sampling points along every edge.

        Besides per-edge statistics this precomputes a LOOK-AHEAD: from the far
        end of the edge, along the direction the edge is travelling, the mean and
        min coverage rank over the next LOOKAHEAD_M metres.

        Why: measured on this network, the four candidate roads at a junction
        differ in min_sinr_rank by a median of only 0.035, and at 76% of
        junctions by less than 0.10. Locally, the coverage choice is therefore
        almost meaningless — worth ~0.05 cost points against ~0.8 for length. The
        real coverage gain comes from committing to a CORRIDOR that runs near a
        transmitter instead of through a valley, which one-step-ahead information
        cannot express. This feature carries that corridor-scale signal, and
        because it depends only on (map, edge) it is baked here once and costs
        nothing per step.
        """
        from coverage.edge_sampling import edge_length, edge_shape, sample_edge_points

        ids: List[str] = []
        rows: List[List[float]] = []
        for edge in net.getEdges():
            eid = edge.getID()
            if eid.startswith(":"):
                continue
            pts = sample_edge_points(edge, samples_per_edge)
            if not pts:
                continue
            s = np.array([self.sinr(p) for p in pts], dtype=np.float64)
            q = np.array([self.qos(p) for p in pts], dtype=np.float64)

            # Direction of travel at the far end of this edge, computed inline to
            # keep the coverage package independent of env/.
            shape = edge_shape(edge)
            if shape and len(shape) >= 2:
                (x1, y1), (x2, y2) = shape[-2], shape[-1]
                heading = float(np.arctan2(y2 - y1, x2 - x1))
                ahead_mean, ahead_min = self.lookahead_ranks(
                    float(x2), float(y2), heading)
            else:
                ahead_mean = ahead_min = 0.5

            ids.append(eid)
            rows.append([
                float(s.mean()), float(s.min()), float(s.max()),
                float(q.mean()), float(q.min()),
                float((s < OUTAGE_DB).mean()),
                float(edge_length(edge)),
                float(self.sinr_rank(s.mean())),
                float(self.sinr_rank(s.min())),
                float(self.qos_rank(q.mean())),
                ahead_mean, ahead_min,
            ])

        self.edge_ids = ids
        self.edge_feat = np.asarray(rows, dtype=np.float32)
        self._edge_index = {e: i for i, e in enumerate(ids)}

    # ----------------------------------------------------------- construction

    @classmethod
    def from_pkl(cls, cp_path: str, qos_path: str, net_file: str, name: str,
                 calibration_offset_db: float = 9.0,
                 samples_per_edge: int = 5,
                 model_frame: str = "sumo") -> "CoverageMap":
        """Bake a map from the two Random Forest pickles.

        Reuses `CoveragePrediction` verbatim, so the resulting grid is exactly
        the one the DRL environment reads — the oracle and the agent must never
        disagree about what the coverage is.

        `model_frame` must match the frame the pickles were trained in; see
        CoveragePrediction.__init__. Models fitted on Simu5G `.vec` coordinates
        need "omnet", otherwise the road mask built below (SUMO geometry) is
        registered against a Y-mirrored SINR field.
        """
        import sumolib
        from coverage_prediction.CoveragePrediction import CoveragePrediction

        cp = CoveragePrediction(cp_path=cp_path, qos_path=qos_path, net_file=net_file,
                                model_frame=model_frame)
        sinr = np.asarray(cp.sinr_grid, dtype=np.float32) + float(calibration_offset_db)
        qos = np.asarray(cp.qos_grid, dtype=np.float32)

        net = sumolib.net.readNet(net_file)
        mask = build_road_mask(net, cp.x_min, cp.y_min, cp.GRID_RESOLUTION,
                               sinr.shape[1], sinr.shape[0])
        m = cls(name=name, x_min=cp.x_min, y_min=cp.y_min, res=cp.GRID_RESOLUTION,
                sinr_grid=sinr, qos_grid=qos, road_mask=mask,
                calibration_offset_db=calibration_offset_db)
        m.build_edge_table(net, samples_per_edge)
        return m

    # ---------------------------------------------------------------- caching

    def save_npz(self, path: str) -> None:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        np.savez_compressed(
            path,
            name=np.array(self.name),
            x_min=self.x_min, y_min=self.y_min, res=self.res,
            calibration_offset_db=self.calibration_offset_db,
            sinr_grid=self.sinr_grid, qos_grid=self.qos_grid,
            road_mask=self.road_mask,
            edge_ids=np.array(self.edge_ids, dtype=object).astype("U"),
            edge_feat=self.edge_feat,
            sinr_q=self.stats.sinr_q, qos_q=self.stats.qos_q,
            sinr_mean=self.stats.sinr_mean, sinr_std=self.stats.sinr_std,
            qos_mean=self.stats.qos_mean, qos_std=self.stats.qos_std,
            n_road_cells=self.stats.n_road_cells,
            gnb_positions=(self.gnb_positions if self.gnb_positions is not None
                           else np.zeros((0, 2))),
            n_gnb=self.n_gnb,
        )

    @classmethod
    def from_npz(cls, path: str) -> "CoverageMap":
        d = np.load(path, allow_pickle=False)
        feat = d["edge_feat"]
        if feat.ndim == 2 and feat.shape[1] != len(EDGE_FEAT_COLUMNS):
            raise ValueError(
                f"{os.path.basename(path)} has {feat.shape[1]} edge feature columns "
                f"but this code expects {len(EDGE_FEAT_COLUMNS)} "
                f"({', '.join(EDGE_FEAT_COLUMNS)}). The cache predates a feature "
                "change — re-bake it with tools/build_coverage_cache.py."
            )
        stats = MapStats(
            sinr_q=d["sinr_q"], qos_q=d["qos_q"],
            sinr_mean=float(d["sinr_mean"]), sinr_std=float(d["sinr_std"]),
            qos_mean=float(d["qos_mean"]), qos_std=float(d["qos_std"]),
            n_road_cells=int(d["n_road_cells"]),
        )
        gnb = d["gnb_positions"]
        return cls(
            name=str(d["name"]),
            x_min=float(d["x_min"]), y_min=float(d["y_min"]), res=float(d["res"]),
            sinr_grid=d["sinr_grid"], qos_grid=d["qos_grid"], road_mask=d["road_mask"],
            calibration_offset_db=float(d["calibration_offset_db"]),
            edge_ids=[str(e) for e in d["edge_ids"]],
            edge_feat=feat, stats=stats,
            gnb_positions=(gnb if len(gnb) else None),
            n_gnb=int(d["n_gnb"]),
        )

    # ------------------------------------------------------------- reporting

    def summary(self) -> Dict[str, float]:
        on = self.sinr_grid[self.road_mask]
        return {
            "name": self.name,
            "n_gnb": self.n_gnb,
            "grid": f"{self.nx}x{self.ny}",
            "res_m": self.res,
            "calibration_offset_db": self.calibration_offset_db,
            "n_road_cells": self.stats.n_road_cells,
            "road_frac": round(float(self.road_mask.mean()), 4),
            "sinr_onroad_mean": round(float(on.mean()), 2),
            "sinr_onroad_p05": round(float(np.percentile(on, 5)), 2),
            "sinr_onroad_p50": round(float(np.percentile(on, 50)), 2),
            "sinr_onroad_p95": round(float(np.percentile(on, 95)), 2),
            "outage_cells_frac": round(float((on < OUTAGE_DB).mean()), 4),
            "n_edges": len(self.edge_ids),
            "edges_with_outage": int((self.edge_feat[:, COL["outage_frac"]] > 0).sum())
            if len(self.edge_ids) else 0,
        }


# ---------------------------------------------------------------- road mask

def graph_lookahead_table(cmap, net, depths=(3, 5)) -> Dict[str, Tuple[float, ...]]:
    """Best coverage rank reachable from each edge within N hops ALONG THE ROADS.

    The look-ahead already baked into the edge table shoots a straight ray and
    ignores the graph on purpose. Measured against the moves the Dijkstra
    optimum actually makes, that ray agrees 41.8% of the time where guessing
    scores 34.9% — and stretching it from 300 m to 4 km does not move the
    number, because averaging over a wider circle washes the signal out again.
    Following the road network instead lifts agreement to 49.5% at 3 hops and
    48.2% at 5, so the useful structure is topological rather than spatial.

    Deeper is worse (10 hops 45.2%, 20 hops 42.5%): past a few junctions almost
    everything is reachable from almost everywhere and the maximum stops
    discriminating. Hence the shallow default. Scoring by coverage rank beats
    scoring by the objective's own cost (48.2% vs 45.2%), so rank is what gets
    stored.

    Computed once per map — a few hundred thousand dictionary hits — and reused
    for every step of every episode on that map.
    """
    succ: Dict[str, List[str]] = {}
    for eid in cmap.edge_ids:
        try:
            succ[eid] = [o.getID() for o in net.getEdge(eid).getOutgoing()
                         if o.getID() in cmap._edge_index]
        except Exception:
            succ[eid] = []

    max_d = max(depths)
    out: Dict[str, Tuple[float, ...]] = {}
    for eid in cmap.edge_ids:
        best = [-1.0] * len(depths)
        seen = {eid}
        frontier = [(eid, 0)]
        while frontier:
            e, h = frontier.pop()
            if h > 0:
                ec = cmap.edge(e)
                if ec is not None:
                    for i, d in enumerate(depths):
                        if h <= d and ec.mean_sinr_rank > best[i]:
                            best[i] = ec.mean_sinr_rank
            if h < max_d:
                for n in succ.get(e, ()):
                    if n not in seen:
                        seen.add(n)
                        frontier.append((n, h + 1))
        out[eid] = tuple(v if v >= 0.0 else 0.5 for v in best)
    return out


def build_road_mask(net, x_min: float, y_min: float, res: float,
                    nx: int, ny: int, dilate: int = 1) -> np.ndarray:
    """Rasterise the drivable network into the grid, then dilate by `dilate` cells.

    Only cells near a road matter for the coverage statistics: see the module
    docstring for why using the whole bounding box would break rank alignment
    across maps with different transmitter counts.
    """
    from coverage.edge_sampling import edge_shape, polyline_length

    mask = np.zeros((ny, nx), dtype=bool)
    step = res / 2.0  # sample densely enough that no cell is skipped
    for edge in net.getEdges():
        if edge.getID().startswith(":"):
            continue
        shape = edge_shape(edge)
        if not shape or len(shape) < 2:
            continue
        for i in range(1, len(shape)):
            x1, y1 = shape[i - 1]
            x2, y2 = shape[i]
            seg = ((x2 - x1) ** 2 + (y2 - y1) ** 2) ** 0.5
            n = max(2, int(seg / step) + 1)
            for t in np.linspace(0.0, 1.0, n):
                x = x1 + t * (x2 - x1)
                y = y1 + t * (y2 - y1)
                xi = int((x - x_min) / res)
                yi = int((y - y_min) / res)
                if 0 <= xi < nx and 0 <= yi < ny:
                    mask[yi, xi] = True

    if dilate > 0:
        try:
            from scipy.ndimage import binary_dilation
            mask = binary_dilation(mask, iterations=int(dilate))
        except Exception:
            pass
    return mask

# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
"""
coverage/synthetic_map.py
==========================
Generate synthetic coverage maps with a RANDOM NUMBER of gNodeBs at random
positions, in the same format as a map baked from the real Random Forests.

Why this exists
---------------
To make the agent adapt to a coverage map instead of memorising one, it has to
see MANY maps during training — and crucially maps with DIFFERENT TRANSMITTER
COUNTS, since the eventual goal is "add gNodeBs to Esch-Belval and it still
works". Producing each such map through the real pipeline would mean editing
omnetpp.ini, rerunning Simu5G, parsing .vec, and retraining a Random Forest
(hours, plus a multi-GB pickle). Here it takes a fraction of a second.

These maps are not meant to be radio-accurate. They exist to teach the *concept*
"prefer routes through well-covered areas, given whatever coverage field you are
shown". The real RF-derived maps remain the evaluation ground truth.

Model
-----
Per gNodeB i, over the whole grid:
    RSRP_i(dB) = tx_i - (A + 10*n*log10(max(d_i, 10))) + shadow_i
with a log-distance path loss (A, n randomised per map) and spatially
correlated log-normal shadowing (an independent smoothed Gaussian field per
transmitter, so shadowing is correlated in space but not across masts).
Then, treating the strongest as serving and the rest as interference:
    SINR = 10*log10( best_lin / (activity * sum(others_lin) + noise_lin) )

Two calibration details, both necessary
---------------------------------------
1. **Interference activity factor.** Summing ALL other transmitters at full
   buffer is the worst case and is far more pessimistic than what Simu5G
   actually reports: with TDD and a scheduler, interferers are not all active on
   the same resources. Without this factor the maps came out at a median of
   ~2-6 dB with 80-97% of cells in outage, against 23-28 dB and ~3% on the real
   RF maps. `activity` is randomised per map, which also usefully varies the
   noise-limited vs interference-limited regime.

2. **Median shift onto a realistic dB band.** After generation the on-road
   SINR is shifted (not scaled) so its median lands on a target drawn from
   `target_median_db_range`, chosen to bracket the two real maps (medians 23.1
   and 28.5 dB). A pure shift is deliberate:
     * it is monotone, so the RANK channel — and therefore everything the agent
       observes through `sinr_rank` — is mathematically unchanged by it;
     * it leaves the SPREAD as the physics produced it, which preserves the
       qualitative trend that more transmitters give more uniform coverage
       (fewer deep holes, so a higher p05 relative to the median).
   Only the absolute channel (outage flag, dB margin) is affected, and that is
   exactly the channel that needs a physically meaningful scale.

QoS mirrors the real model's character — a saturating function of SINR plus
noise, then z-scored on-road — so that it correlates strongly but imperfectly
with SINR, as the real QoS_Score does.

`calibration_offset_db` is 0.0 for synthetic maps: they are generated directly
on the calibrated dB scale, so no bias correction applies.

Self-verification hook
----------------------
`gnb_positions` is stored in the map, so `find_rf_gnb_peaks.py` can be pointed
at a synthetic map and checked against the ground truth it was built from — a
test of the peak-finding method itself, which was used to infer the layouts of
the two real Random Forests.
"""

from typing import Optional, Sequence, Tuple

import numpy as np

from coverage.coverage_map import CoverageMap, build_road_mask

DEFAULT_N_GNB_RANGE = (3, 20)


def _shadow_field(rng: np.random.Generator, ny: int, nx: int,
                  std_db: float, corr_m: float, res: float) -> np.ndarray:
    """Spatially correlated log-normal shadowing, renormalised to std_db."""
    raw = rng.normal(0.0, 1.0, size=(ny, nx))
    sigma = max(0.5, corr_m / max(res, 1e-6))
    try:
        from scipy.ndimage import gaussian_filter
        field = gaussian_filter(raw, sigma=sigma, mode="nearest")
    except Exception:
        field = raw
    s = float(field.std())
    if s > 1e-9:
        field = field / s
    return field * float(std_db)


def _sample_gnb_positions(rng: np.random.Generator, n: int,
                          x_min: float, y_min: float, res: float,
                          nx: int, ny: int, road_mask: np.ndarray,
                          max_dist_to_road_m: float = 400.0) -> np.ndarray:
    """Random positions, rejection-sampled to sit near the road network.

    A mast in the middle of empty countryside would contribute nothing to any
    route, which would silently make the effective transmitter count lower than
    requested.
    """
    road_yx = np.argwhere(road_mask)
    if road_yx.size == 0:
        raise ValueError("road_mask is empty")
    road_xy = np.column_stack([
        x_min + road_yx[:, 1] * res,
        y_min + road_yx[:, 0] * res,
    ])

    x_max = x_min + (nx - 1) * res
    y_max = y_min + (ny - 1) * res
    picked = []
    for _ in range(n * 500):
        if len(picked) >= n:
            break
        p = np.array([rng.uniform(x_min, x_max), rng.uniform(y_min, y_max)])
        d2 = ((road_xy - p) ** 2).sum(axis=1).min()
        if d2 <= max_dist_to_road_m ** 2:
            picked.append(p)
    while len(picked) < n:  # degenerate fallback: snap onto a road cell
        picked.append(road_xy[rng.integers(len(road_xy))].astype(float))
    return np.asarray(picked[:n], dtype=np.float64)


def generate_synthetic_map(
    net,
    bounds: Tuple[float, float, float, float],
    rng: np.random.Generator,
    name: str = "synthetic",
    n_gnb: Optional[int] = None,
    n_gnb_range: Tuple[int, int] = DEFAULT_N_GNB_RANGE,
    res: float = 20.0,
    tx_dbm_range: Tuple[float, float] = (40.0, 48.0),
    pl_exponent_range: Tuple[float, float] = (2.6, 3.6),
    pl_offset_range: Tuple[float, float] = (28.0, 38.0),
    shadow_std_range: Tuple[float, float] = (4.0, 8.0),
    shadow_corr_m: float = 80.0,
    noise_dbm: float = -104.0,
    activity_range: Tuple[float, float] = (0.03, 0.25),
    anchor_percentile: float = 5.0,
    target_anchor_db_range: Tuple[float, float] = (11.0, 20.0),
    qos_noise_std: float = 0.15,
    samples_per_edge: int = 5,
    road_mask: Optional[np.ndarray] = None,
    positions: Optional[np.ndarray] = None,
    fixed_shift_db: Optional[float] = None,
) -> CoverageMap:
    """Build one synthetic CoverageMap. Cheap enough to call per episode."""
    x_min, y_min, x_max, y_max = bounds
    # Match CoveragePrediction's one-cell margin so grids are interchangeable.
    x_min -= res
    y_min -= res
    x_max += res
    y_max += res

    xs = np.arange(x_min, x_max + res, res)
    ys = np.arange(y_min, y_max + res, res)
    nx, ny = len(xs), len(ys)
    xx, yy = np.meshgrid(xs, ys)

    if road_mask is None:
        road_mask = build_road_mask(net, x_min, y_min, res, nx, ny)

    # Explicit positions support the switch-off study: the same physical
    # deployment with a SUBSET powered on. Passing positions bypasses sampling so
    # that only which-masts-are-on varies between maps.
    if positions is not None:
        pos = np.asarray(positions, dtype=np.float64)
        n_gnb = len(pos)
    else:
        if n_gnb is None:
            lo, hi = n_gnb_range
            n_gnb = int(rng.integers(lo, hi + 1))
        n_gnb = max(1, int(n_gnb))
        pos = _sample_gnb_positions(rng, n_gnb, x_min, y_min, res, nx, ny, road_mask)

    pl_a = float(rng.uniform(*pl_offset_range))
    pl_n = float(rng.uniform(*pl_exponent_range))
    shadow_std = float(rng.uniform(*shadow_std_range))

    # Received power per transmitter, in linear units, over the whole grid.
    lin = np.empty((n_gnb, ny, nx), dtype=np.float64)
    for i in range(n_gnb):
        tx = float(rng.uniform(*tx_dbm_range))
        d = np.sqrt((xx - pos[i, 0]) ** 2 + (yy - pos[i, 1]) ** 2)
        pl = pl_a + 10.0 * pl_n * np.log10(np.maximum(d, 10.0))
        rsrp = tx - pl + _shadow_field(rng, ny, nx, shadow_std, shadow_corr_m, res)
        lin[i] = np.power(10.0, rsrp / 10.0)

    best = lin.max(axis=0)
    # Activity factor: not every interferer occupies the same resources at the
    # same time under TDD + scheduling. See the module docstring.
    activity = float(rng.uniform(*activity_range))
    interference = activity * (lin.sum(axis=0) - best)
    noise_lin = 10.0 ** (noise_dbm / 10.0)
    sinr = 10.0 * np.log10(np.maximum(best, 1e-300) /
                           np.maximum(interference + noise_lin, 1e-300))

    # Shift the on-road distribution onto a realistic band, anchoring on the LOW
    # TAIL (p05) rather than the median: it is the tail that decides how much of
    # the map is in outage, and outage is the signal the absolute channel must
    # learn. Anchoring on the median instead left 13 of 24 maps with exactly zero
    # outage, against 2.7-3.6% on the real maps. The target range (11-20 dB)
    # brackets the real maps' p05 of 15.5 and 16.8 dB, so the pool spans "some
    # real coverage holes" to "comfortably covered everywhere".
    # Still a pure shift: monotone, so the rank channel is unchanged.
    # `fixed_shift_db` bypasses the per-map anchoring. That is essential for the
    # switch-off study: re-anchoring each configuration would cancel exactly the
    # degradation that switching masts off is meant to create, so the shift must
    # be calibrated ONCE with everything on and then held constant.
    if fixed_shift_db is not None:
        sinr = sinr + float(fixed_shift_db)
    else:
        target_anchor = float(rng.uniform(*target_anchor_db_range))
        raw_anchor = float(np.percentile(sinr[road_mask], anchor_percentile))
        sinr = sinr + (target_anchor - raw_anchor)
    sinr = np.clip(sinr, -30.0, 60.0).astype(np.float32)

    # QoS: saturating in SINR plus noise, then z-scored on-road, mirroring the
    # real QoS_Score's construction (a standardised composite).
    qos = np.tanh((sinr - 12.0) / 8.0) + rng.normal(0.0, qos_noise_std, size=sinr.shape)
    on = qos[road_mask]
    qos = ((qos - float(on.mean())) / max(float(on.std()), 1e-9)).astype(np.float32)

    m = CoverageMap(
        name=name, x_min=x_min, y_min=y_min, res=res,
        sinr_grid=sinr, qos_grid=qos, road_mask=road_mask,
        calibration_offset_db=0.0,       # generated directly on calibrated dB
        gnb_positions=pos, n_gnb=n_gnb,
    )
    m.build_edge_table(net, samples_per_edge)
    return m


def generate_map_pool(net, bounds, seeds: Sequence[int],
                      n_gnb_range: Tuple[int, int] = DEFAULT_N_GNB_RANGE,
                      name_prefix: str = "synth",
                      res: float = 20.0,
                      samples_per_edge: int = 5,
                      n_gnb_list: Optional[Sequence[int]] = None):
    """Build a pool of synthetic maps, reusing one road mask for all of them."""
    x_min, y_min, x_max, y_max = bounds
    xs = np.arange(x_min - res, x_max + res + res, res)
    ys = np.arange(y_min - res, y_max + res + res, res)
    mask = build_road_mask(net, x_min - res, y_min - res, res, len(xs), len(ys))

    maps = []
    for k, seed in enumerate(seeds):
        rng = np.random.default_rng(int(seed))
        n = None if n_gnb_list is None else int(n_gnb_list[k % len(n_gnb_list)])
        maps.append(generate_synthetic_map(
            net, bounds, rng,
            name=f"{name_prefix}_{k:03d}",
            n_gnb=n, n_gnb_range=n_gnb_range, res=res,
            samples_per_edge=samples_per_edge, road_mask=mask,
        ))
    return maps

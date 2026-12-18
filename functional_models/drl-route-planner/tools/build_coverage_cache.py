# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
"""
tools/build_coverage_cache.py
==============================
Bake coverage maps into small `.npz` caches.

  * `real`  — from the two Random Forest pickles (loads GBs once, writes KBs).
  * `synth` — synthetic maps with a random number of gNodeBs, for training
              diversity; needs no Random Forest at all.

After this runs, nothing downstream (oracle, env, evaluation) ever needs to
touch a multi-GB pickle again.

Usage
-----
    python tools/build_coverage_cache.py real --name native \
        --cp-model "NEW TRAINING/New Coverage Prediction/gnodeb_random_forest_model_esch_belval_100.pkl" \
        --qos-model "NEW TRAINING/New RA/gnodeb_modello_qos_v3.pkl"

    python tools/build_coverage_cache.py synth --count 32 --n-gnb-min 3 --n-gnb-max 20
"""

import argparse
import json
import os
import sys
import time

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO_ROOT not in sys.path:
    sys.path.append(REPO_ROOT)

DEFAULT_NET = os.path.join("sumo", "Esch-Belval.net.xml")
DEFAULT_OUT_DIR = "coverage_cache"


def _abs(p):
    return p if os.path.isabs(p) else os.path.join(REPO_ROOT, p)


def _report(m, path, elapsed):
    s = m.summary()
    size_kb = os.path.getsize(path) / 1024.0
    print(f"  {s['name']:<14} n_gnb={s['n_gnb']:<3} grid={s['grid']:<9} "
          f"road={s['road_frac']:<7} SINR p05/p50/p95="
          f"{s['sinr_onroad_p05']:>6}/{s['sinr_onroad_p50']:>6}/{s['sinr_onroad_p95']:>6} dB "
          f"outage={s['outage_cells_frac']:<7} edges={s['n_edges']:<5} "
          f"-> {size_kb:7.1f} KB  ({elapsed:.1f}s)")


def cmd_real(args):
    from coverage.coverage_map import CoverageMap

    out_dir = _abs(args.out_dir)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{args.name}.npz")

    t0 = time.time()
    m = CoverageMap.from_pkl(
        cp_path=_abs(args.cp_model),
        qos_path=_abs(args.qos_model),
        net_file=_abs(args.net_file),
        name=args.name,
        calibration_offset_db=args.calibration_offset_db,
        samples_per_edge=args.samples_per_edge,
        model_frame=args.model_frame,
    )
    m.save_npz(path)
    print("\nBaked real map:")
    _report(m, path, time.time() - t0)
    print(f"\n{json.dumps(m.summary(), indent=2)}")


def cmd_synth(args):
    import numpy as np
    import sumolib
    from coverage.synthetic_map import generate_synthetic_map
    from coverage.coverage_map import build_road_mask

    net_file = _abs(args.net_file)
    net = sumolib.net.readNet(net_file)

    # Bounds from the SUMO net, exactly as CoveragePrediction reads them.
    import xml.etree.ElementTree as ET
    loc = ET.parse(net_file).getroot().find("location")
    bounds = tuple(float(v) for v in loc.get("convBoundary").split(","))
    print(f"[synth] bounds {bounds}")

    res = args.res
    xs = np.arange(bounds[0] - res, bounds[2] + 2 * res, res)
    ys = np.arange(bounds[1] - res, bounds[3] + 2 * res, res)
    print(f"[synth] rasterising road mask once ({len(xs)}x{len(ys)}) ...")
    mask = build_road_mask(net, bounds[0] - res, bounds[1] - res, res, len(xs), len(ys))
    print(f"[synth] road cells: {int(mask.sum())} / {mask.size} ({100.0*mask.mean():.1f}%)")

    out_dir = _abs(args.out_dir)
    os.makedirs(out_dir, exist_ok=True)

    print(f"\nBaking {args.count} synthetic maps, n_gnb in [{args.n_gnb_min}, {args.n_gnb_max}]:")
    made = []
    for k in range(args.count):
        seed = args.seed + k
        rng = np.random.default_rng(seed)
        # Sweep n_gnb deterministically across the range so the pool covers it
        # evenly rather than clustering by chance.
        if args.sweep_n_gnb:
            span = args.n_gnb_max - args.n_gnb_min
            n = args.n_gnb_min + (k * span) // max(1, args.count - 1) if args.count > 1 else args.n_gnb_min
        else:
            n = None
        t0 = time.time()
        m = generate_synthetic_map(
            net, bounds, rng, name=f"{args.name_prefix}_{k:03d}",
            n_gnb=n, n_gnb_range=(args.n_gnb_min, args.n_gnb_max),
            res=res, samples_per_edge=args.samples_per_edge, road_mask=mask,
            target_anchor_db_range=(args.target_anchor_min, args.target_anchor_max),
        )
        path = os.path.join(out_dir, f"{m.name}.npz")
        m.save_npz(path)
        _report(m, path, time.time() - t0)
        made.append({"name": m.name, "n_gnb": m.n_gnb, "seed": seed, "path": path})

    index = os.path.join(out_dir, f"{args.name_prefix}_index.json")
    with open(index, "w") as f:
        json.dump({"maps": made, "n_gnb_range": [args.n_gnb_min, args.n_gnb_max],
                   "seed_base": args.seed}, f, indent=2)
    print(f"\n[synth] wrote index {index}")


def cmd_synth_positions(args):
    import numpy as np
    import sumolib
    from coverage.synthetic_map import generate_synthetic_map
    from coverage.coverage_map import build_road_mask

    net_file = _abs(args.net_file)
    net = sumolib.net.readNet(net_file)

    import xml.etree.ElementTree as ET
    loc = ET.parse(net_file).getroot().find("location")
    bounds = tuple(float(v) for v in loc.get("convBoundary").split(","))

    with open(_abs(args.positions_file)) as f:
        layout = json.load(f)
    pos = np.array([[g["x"], g["y"]] for g in layout["gnb"]], dtype=np.float64)
    print(f"[synth-positions] loaded {len(pos)} positions from {args.positions_file} "
          f"(source: {layout.get('source', '?')})")

    res = args.res
    xs = np.arange(bounds[0] - res, bounds[2] + 2 * res, res)
    ys = np.arange(bounds[1] - res, bounds[3] + 2 * res, res)
    mask = build_road_mask(net, bounds[0] - res, bounds[1] - res, res, len(xs), len(ys))

    phys = {}
    if args.pl_exponent is not None:
        phys["pl_exponent_range"] = (args.pl_exponent, args.pl_exponent)
    if args.tx_dbm is not None:
        phys["tx_dbm_range"] = (args.tx_dbm, args.tx_dbm)
    if args.activity is not None:
        phys["activity_range"] = (args.activity, args.activity)

    # Calibrate the anchor ONCE with a probe pass, same principle as
    # measure_switchoff_margin.py: a fixed_shift_db so the field lands on a
    # realistic p05, without letting the per-map auto-anchor hide the effect
    # of the physics parameters (see coverage/synthetic_map.py docstring).
    rng = np.random.default_rng(args.seed)
    probe = generate_synthetic_map(net, bounds, rng, name="probe", positions=pos,
                                   res=res, road_mask=mask, samples_per_edge=1,
                                   fixed_shift_db=0.0, **phys)
    raw_p05 = float(np.percentile(probe.sinr_grid[probe.road_mask], 5))
    shift = args.target_p05_db - raw_p05
    print(f"[synth-positions] calibration: raw p05 {raw_p05:.2f} dB -> shift {shift:+.2f} dB "
          f"(target {args.target_p05_db:.1f} dB)")

    m = generate_synthetic_map(net, bounds, np.random.default_rng(args.seed), name=args.name,
                               positions=pos, res=res, road_mask=mask,
                               samples_per_edge=args.samples_per_edge,
                               fixed_shift_db=shift, **phys)

    out_dir = _abs(args.out_dir)
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, f"{args.name}.npz")
    m.save_npz(path)
    print("\nBaked map from explicit positions:")
    _report(m, path, 0.0)
    print(f"\n{json.dumps(m.summary(), indent=2)}")


def main():
    p = argparse.ArgumentParser(description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--net-file", default=DEFAULT_NET)
    p.add_argument("--out-dir", default=DEFAULT_OUT_DIR)
    p.add_argument("--samples-per-edge", type=int, default=5)
    sub = p.add_subparsers(dest="cmd", required=True)

    pr = sub.add_parser("real", help="bake a map from the RF pickles")
    pr.add_argument("--name", required=True)
    pr.add_argument("--cp-model", required=True)
    pr.add_argument("--qos-model", required=True)
    pr.add_argument("--calibration-offset-db", type=float, default=9.0,
                    help="Matches SINR_BIAS_CORRECTION in the training env (9.0).")
    pr.add_argument("--model-frame", choices=["sumo", "omnet"], default="sumo",
                    help="Coordinate frame the RF pickles were TRAINED in. Use "
                         "'omnet' for any model fitted on Simu5G .vec coordinates "
                         "(everything from RF_NEW_TRAIN) — those are mirrored on Y "
                         "relative to the SUMO network, and baking them as 'sumo' "
                         "gives every road edge the SINR of its mirror image.")
    pr.set_defaults(func=cmd_real)

    ps = sub.add_parser("synth", help="bake a pool of synthetic maps")
    ps.add_argument("--count", type=int, default=32)
    ps.add_argument("--n-gnb-min", type=int, default=3)
    ps.add_argument("--n-gnb-max", type=int, default=20)
    ps.add_argument("--sweep-n-gnb", action="store_true", default=True,
                    help="Cover the n_gnb range evenly instead of sampling it randomly.")
    ps.add_argument("--res", type=float, default=20.0)
    ps.add_argument("--seed", type=int, default=20260804)
    ps.add_argument("--name-prefix", default="synth")
    # On-road p05 each map is anchored to. The default pool spans 11-20 dB,
    # which never shows the agent a heavily outage-limited network: the real
    # CBR-UL maps sit near -5 dB p05 with ~64% of road cells in outage, far
    # outside it. Widen this to train across that regime too.
    ps.add_argument("--target-anchor-min", type=float, default=11.0)
    ps.add_argument("--target-anchor-max", type=float, default=20.0)
    ps.set_defaults(func=cmd_synth)

    pp = sub.add_parser("synth-positions",
                        help="bake ONE synthetic map from explicit real gNodeB positions")
    pp.add_argument("--positions-file", required=True,
                    help="JSON with a top-level 'gnb' list of {x, y} objects.")
    pp.add_argument("--name", required=True)
    pp.add_argument("--res", type=float, default=20.0)
    pp.add_argument("--seed", type=int, default=20260804)
    pp.add_argument("--target-p05-db", type=float, default=16.0,
                    help="Calibrate the field to this on-road p05, matching 'native'.")
    pp.add_argument("--pl-exponent", type=float, default=None,
                    help="Path-loss exponent. Urban NLOS is roughly 3.5-4; the default "
                         "generator range (2.6-3.6) can be too optimistic for a "
                         "provisional real layout.")
    pp.add_argument("--tx-dbm", type=float, default=None)
    pp.add_argument("--activity", type=float, default=None)
    pp.set_defaults(func=cmd_synth_positions)

    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

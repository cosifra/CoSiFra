# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Politecnico di Bari - 6G-TWIN project
import joblib
import numpy as np
import xml.etree.ElementTree as ET
from pathlib import Path

# the model raises some warnings that are not relevant to the user
import warnings
warnings.filterwarnings('ignore', category=UserWarning, message=".*does not have valid feature names.*")


class CoveragePrediction:
    # Grid resolution in meters. Smaller = more accurate but slower to precompute.
    GRID_RESOLUTION = 20  # meters

    def __init__(self,
                 cp_path: str = "coverage_prediction/random_forest_model_esch_belval_100.pkl",
                 qos_path: str = "coverage_prediction/modello_qos_v3.pkl",
                 map_bounds: tuple = None,
                 net_file: str = None,
                 model_frame: str = "sumo"):
        """
        Loads models and precomputes a lookup grid for the entire map.
        At training time, each predict() is O(1) array lookup instead of
        traversing 200 Random Forest trees.

        :param map_bounds: (x_min, y_min, x_max, y_max) in SUMO coordinates.
                           If provided, overrides net_file-derived bounds.
        :param net_file: SUMO .net.xml file used to read location/@convBoundary.
        :param model_frame: coordinate frame the Random Forests were TRAINED in.

            "sumo"  — the models take SUMO coordinates directly (legacy default,
                      kept so existing callers are untouched).

            "omnet" — the models were trained on coordinates read out of a
                      Simu5G `.vec` (`coordinateX/Y`), which Veins records in
                      OMNeT++ space. That space is the SUMO one MIRRORED ON Y
                      about the network boundary:

                          y_omnet = (y_min + y_max) - y_sumo

                      Every RF trained by RF_NEW_TRAIN/train_cp_rf_*.py is in
                      this frame, and so are the gNodeB `mobility.initialX/Y`
                      values in the .ini. Verified 2026-08-07 by replaying a
                      single-vehicle run against the exact route it was given:
                      median trajectory-to-route distance was 11.9 m under the
                      flip versus 402.4 m without it.

            This class's public surface (`predict`, `_get_indices`) always
            speaks SUMO coordinates, because that is what the road mask, the
            edge table and the routes use. `model_frame` only says how to
            interrogate the pickles while precomputing the grid — get it wrong
            and every road edge silently receives the SINR of its mirror image.
        """
        print("   [CP] Caricamento modelli SINR e QoS...")
        cp_model = joblib.load(str(Path(cp_path)))
        qos_model = joblib.load(str(Path(qos_path)))

        # Use all CPUs only for the one-time grid precomputation
        if hasattr(cp_model, 'n_jobs'):
            cp_model.n_jobs = -1
        if hasattr(qos_model, 'n_jobs'):
            qos_model.n_jobs = -1

        if map_bounds is None:
            if net_file is None:
                raise ValueError(
                    "CoveragePrediction map bounds cannot be determined: provide "
                    "map_bounds or net_file with location/@convBoundary."
                )
            map_bounds = self._read_conv_boundary(net_file)

        if model_frame not in ("sumo", "omnet"):
            raise ValueError(f"model_frame must be 'sumo' or 'omnet', got {model_frame!r}")

        # Mirror axis for the OMNeT<->SUMO conversion, taken from the UNPADDED
        # network bounds (padding below must not shift where the mirror sits).
        self.model_frame = model_frame
        self.y_mirror = map_bounds[1] + map_bounds[3] if model_frame == "omnet" else None

        x_min, y_min, x_max, y_max = map_bounds
        res = self.GRID_RESOLUTION
        x_min -= res
        y_min -= res
        x_max += res
        y_max += res

        xs = np.arange(x_min, x_max + res, res)
        ys = np.arange(y_min, y_max + res, res)

        self.x_min = x_min
        self.y_min = y_min
        self.x_max = x_max
        self.y_max = y_max
        self.xs = xs
        self.ys = ys

        # Build flat array of all (x, y) grid points for batch prediction.
        # The grid itself is indexed in SUMO space; when the models live in
        # OMNeT space we mirror Y on the way INTO the model, so that grid cell
        # (SUMO x, y) ends up holding the SINR the model predicts for the same
        # physical spot rather than for its mirror image.
        xx, yy = np.meshgrid(xs, ys)
        if model_frame == "omnet":
            query_y = self.y_mirror - yy
            print(f"   [CP] models are in OMNeT frame: querying with "
                  f"y -> {self.y_mirror:.2f} - y")
        else:
            query_y = yy
        grid_points = np.column_stack([xx.ravel(), query_y.ravel()])

        n_pts = len(grid_points)
        print(f"   [CP] Precomputing coverage grid ({len(xs)}x{len(ys)} = {n_pts:,} points at {res}m resolution)...")

        sinr_values = cp_model.predict(grid_points)
        qos_values  = qos_model.predict(grid_points)

        # Reshape into 2D lookup tables: index as [y_idx, x_idx]
        self.sinr_grid = sinr_values.reshape(len(ys), len(xs))
        self.qos_grid  = qos_values.reshape(len(ys), len(xs))

        print(f"   [CP] Grid precomputed! Lookups ora sono O(1) per step.")
        self._print_sanity_check_points()

        # Free the large models from memory — they are no longer needed
        del cp_model, qos_model

    def _read_conv_boundary(self, net_file):
        """Read SUMO network location/@convBoundary as x_min,y_min,x_max,y_max."""
        try:
            root = ET.parse(str(Path(net_file))).getroot()
            location = root.find("location")
        except Exception as err:
            raise ValueError(f"Unable to read SUMO net file '{net_file}': {err}") from err

        if location is None:
            raise ValueError(f"SUMO net file '{net_file}' has no <location> element.")

        raw_boundary = location.get("convBoundary")
        if not raw_boundary:
            raise ValueError(f"SUMO net file '{net_file}' has no location/@convBoundary.")

        parts = [part.strip() for part in raw_boundary.split(",")]
        if len(parts) != 4:
            raise ValueError(
                f"Invalid convBoundary in '{net_file}': expected 4 comma-separated values, got '{raw_boundary}'."
            )

        try:
            bounds = tuple(float(part) for part in parts)
        except ValueError as err:
            raise ValueError(f"Invalid numeric convBoundary in '{net_file}': '{raw_boundary}'.") from err

        print(f"   [CP] Parsed convBoundary from {net_file}: {raw_boundary}")
        return bounds

    def _print_sanity_check_points(self):
        """Print a few SINR samples to make map/grid alignment visible."""
        check_points = [
            ("gNB0", (4239.46, 1886.37)),
            ("gNB1", (2400.00, 3150.00)),
            ("gNB2", (2715.32, 548.35)),
            ("gNB3", (1165.40, 2713.32)),
            ("gNB4", (4000.00, 3150.00)),
            ("far_corner", (self.x_max, self.y_max)),
        ]
        print("   [CP] SINR sanity check samples:")
        for label, point in check_points:
            print(f"   [CP]   {label} {point}: {self.predict(point):.2f} dB")

    def _get_indices(self, position):
        """Convert SUMO (x, y) coordinates to grid indices."""
        x, y = position
        x = float(np.clip(x, self.x_min, self.x_max))
        y = float(np.clip(y, self.y_min, self.y_max))
        xi = int((x - self.x_min) / self.GRID_RESOLUTION)
        yi = int((y - self.y_min) / self.GRID_RESOLUTION)
        xi = min(xi, len(self.xs) - 1)
        yi = min(yi, len(self.ys) - 1)
        return yi, xi

    def predict(self, position):
        """Returns SINR at position via O(1) grid lookup."""
        yi, xi = self._get_indices(position)
        return float(self.sinr_grid[yi, xi])

    def predict_qos(self, position):
        """Returns QoS at position via O(1) grid lookup."""
        yi, xi = self._get_indices(position)
        return float(self.qos_grid[yi, xi])

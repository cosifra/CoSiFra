# SPDX-License-Identifier: GPL-2.0-or-later
# Copyright (C) 2026 Universite Bourgogne Europe (UBOU) - 6G-TWIN project
"""Configuration of the UAV-placement functional model.

The default configuration is fm_config.yaml next to this file. A client can
override it in the Start RPC by sending a zip (Config.configFile) that holds a
YAML file; the keys it contains are overlaid on the defaults, so a config that
only says `R_vu: 800` is valid. Unknown keys are rejected: a silently ignored
typo in R_vu would produce quietly wrong placements.

R_vu / theta_elev / playground_size_* describe the simulated scenario and must
match it (omnetpp.ini: terrestrial communicationRange, minElevationAngleD2S,
playgroundSizeX/Y).
"""

import io
import math
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Mapping

import yaml

DEFAULT_CONFIG_PATH = Path(__file__).resolve().parent / "fm_config.yaml"

# Name looked up first inside a config zip; failing that, the zip may contain
# exactly one other .yaml/.yml file.
CONFIG_FILE_NAME = "fm_config.yaml"
MAX_CONFIG_BYTES = 1024 * 1024


class ConfigError(ValueError):
    """The configuration is unusable (reported to the client as INVALID_ARGUMENT)."""


@dataclass(frozen=True)
class UavInit:
    id: str
    x: float
    y: float
    z: float


@dataclass(frozen=True)
class FMConfig:
    r_vu: float
    theta_elev: float
    playground_size_x: float
    playground_size_y: float
    grid_xy_spacing: float
    altitude_levels: List[float]
    v_max_horizontal: float
    climb_rate: float
    window_seconds: float
    initial_sim_time: float
    uavs: List[UavInit]

    @staticmethod
    def from_dict(raw: Mapping[str, Any]) -> "FMConfig":
        known = {
            "R_vu", "theta_elev", "playground_size_x", "playground_size_y",
            "grid_xy_spacing", "altitude_levels", "v_max_horizontal", "climb_rate",
            "window_seconds", "initial_sim_time", "uavs",
        }
        unknown = sorted(set(raw) - known)
        if unknown:
            raise ConfigError(f"unknown config key(s): {', '.join(map(str, unknown))}")
        missing = sorted(known - set(raw))
        if missing:
            raise ConfigError(f"missing config key(s): {', '.join(missing)}")

        def number(key: str, *, positive: bool = True) -> float:
            value = raw[key]
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ConfigError(f"{key} must be a finite number, got {value!r}")
            if positive and value <= 0:
                raise ConfigError(f"{key} must be > 0, got {value!r}")
            return float(value)

        altitudes = raw["altitude_levels"]
        if not isinstance(altitudes, list) or not altitudes:
            raise ConfigError("altitude_levels must be a non-empty list")
        altitude_levels = []
        for h in altitudes:
            if isinstance(h, bool) or not isinstance(h, (int, float)) or not math.isfinite(h):
                raise ConfigError(f"altitude_levels entries must be finite numbers, got {h!r}")
            altitude_levels.append(float(h))

        uav_entries = raw["uavs"]
        if not isinstance(uav_entries, list) or not uav_entries:
            raise ConfigError("uavs must be a non-empty list of {id, x, y, z}")
        uavs: List[UavInit] = []
        for entry in uav_entries:
            if not isinstance(entry, dict) or set(entry) != {"id", "x", "y", "z"}:
                raise ConfigError(f"each uavs entry needs exactly id, x, y, z -- got {entry!r}")
            coords = [entry["x"], entry["y"], entry["z"]]
            if not all(isinstance(c, (int, float)) and not isinstance(c, bool) and math.isfinite(c) for c in coords):
                raise ConfigError(f"uavs entry {entry.get('id')!r} needs finite numeric x, y, z")
            uavs.append(UavInit(str(entry["id"]), float(entry["x"]), float(entry["y"]), float(entry["z"])))
        if len({u.id for u in uavs}) != len(uavs):
            raise ConfigError("uavs ids must be unique")

        return FMConfig(
            r_vu=number("R_vu"),
            theta_elev=number("theta_elev", positive=False),
            playground_size_x=number("playground_size_x"),
            playground_size_y=number("playground_size_y"),
            grid_xy_spacing=number("grid_xy_spacing"),
            altitude_levels=altitude_levels,
            v_max_horizontal=number("v_max_horizontal"),
            climb_rate=number("climb_rate"),
            window_seconds=number("window_seconds"),
            initial_sim_time=number("initial_sim_time", positive=False),
            uavs=uavs,
        )


def _parse_yaml(text: bytes | str, origin: str) -> Dict[str, Any]:
    try:
        raw = yaml.safe_load(text)
    except yaml.YAMLError as e:
        raise ConfigError(f"{origin} is not valid YAML: {e}") from e
    if not isinstance(raw, dict):
        raise ConfigError(f"{origin} must contain a YAML mapping at the top level")
    return raw


def load_default_raw(path: Path | str = DEFAULT_CONFIG_PATH) -> Dict[str, Any]:
    with open(path, "rb") as f:
        return _parse_yaml(f.read(), str(path))


def raw_from_zip(data: bytes) -> Dict[str, Any]:
    """Parse the YAML config held in a Start-RPC config zip."""
    try:
        zf = zipfile.ZipFile(io.BytesIO(data))
    except zipfile.BadZipFile as e:
        raise ConfigError(f"configFile is not a valid zip archive: {e}") from e

    with zf:
        yamls = [
            info for info in zf.infolist()
            if not info.is_dir() and info.filename.lower().endswith((".yaml", ".yml"))
        ]
        preferred = [i for i in yamls if i.filename.replace("\\", "/").split("/")[-1] == CONFIG_FILE_NAME]
        if len(preferred) == 1:
            chosen = preferred[0]
        elif len(yamls) == 1:
            chosen = yamls[0]
        elif not yamls:
            raise ConfigError("configFile zip contains no .yaml/.yml file")
        else:
            raise ConfigError(
                f"configFile zip contains several YAML files and none unambiguously named "
                f"{CONFIG_FILE_NAME}: {[i.filename for i in yamls]}"
            )
        if chosen.file_size > MAX_CONFIG_BYTES:
            raise ConfigError(f"{chosen.filename} is larger than {MAX_CONFIG_BYTES} bytes")
        return _parse_yaml(zf.read(chosen), chosen.filename)


def build_config(default_raw: Mapping[str, Any], override_raw: Mapping[str, Any] | None = None) -> FMConfig:
    merged = dict(default_raw)
    if override_raw:
        merged.update(override_raw)
    return FMConfig.from_dict(merged)

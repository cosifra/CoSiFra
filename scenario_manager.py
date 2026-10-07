#!/usr/bin/env python3
import json
import re
import shutil
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT_DIR = Path(__file__).resolve().parent
SCENARIOS_DIR = ROOT_DIR / "scenarios"
ACTIVE_FILE = SCENARIOS_DIR / "active.json"

TARGET_DIRS = [
    ROOT_DIR / "example" / "simpleCoSimulation" / "sumo-config",
    ROOT_DIR / "lib" / "space_veins" / "examples" / "veins",
    ROOT_DIR / "lib" / "veins-simu5g" / "examples" / "co_simulation",
]

FIXED_NAMES = {
    "net": "erlangen.net.xml",
    "poly": "erlangen.poly.xml",
    "rou": "erlangen.rou.xml",
    "sumo_cfg": "erlangen.sumo.cfg",
}

LIBRARY_NAMES = {
    "net": "net.xml",
    "poly": "poly.xml",
    "rou": "rou.xml",
    "sumo_cfg": "sumo.cfg",
}

MAX_UPLOAD_BYTES = 200 * 1024 * 1024
SLUG_RE = re.compile(r"^[a-z0-9]+(?:[a-z0-9_-]*[a-z0-9])?\.[a-z0-9]+(?:[a-z0-9_-]*[a-z0-9])?$")


class ScenarioValidationError(ValueError):
    pass


@dataclass
class ScenarioFile:
    key: str
    filename: str
    content: bytes


@dataclass
class ScenarioSummary:
    slug: str
    country: str
    city: str
    created_at: str
    updated_at: str
    version_count: int
    active: bool = False


def _slugify(country: str, city: str) -> str:
    def clean(part: str) -> str:
        part = part.strip().lower()
        part = re.sub(r"[^a-z0-9]+", "-", part).strip("-")
        return part

    slug = f"{clean(country)}.{clean(city)}"
    if not SLUG_RE.match(slug):
        raise ScenarioValidationError(
            "Country and city must contain letters, numbers, spaces or hyphens only "
            "(e.g. 'Germany' / 'Erlangen')."
        )
    return slug


def _decode_text(key: str, content: bytes) -> str:
    try:
        return content.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise ScenarioValidationError(f"'{key}' file is not valid UTF-8 text: {exc}") from exc


def _parse_xml(key: str, text: str) -> ET.Element:
    try:
        return ET.fromstring(text)
    except ET.ParseError as exc:
        raise ScenarioValidationError(f"'{key}' file is not well-formed XML: {exc}") from exc


def _validate_net_xml(content: bytes) -> None:
    root = _parse_xml("net.xml", _decode_text("net.xml", content))
    if root.tag != "net":
        raise ScenarioValidationError(
            f"net.xml must be a SUMO network file with a <net> root element (found <{root.tag}>)."
        )
    location = root.find("location")
    if location is None:
        raise ScenarioValidationError(
            "net.xml has no <location> element. Re-export the network from SUMO's "
            "netconvert/netedit with geo-referencing enabled so the dashboard can "
            "centre the map on it."
        )
    required_attrs = ("netOffset", "convBoundary", "origBoundary", "projParameter")
    missing = [attr for attr in required_attrs if not location.get(attr)]
    if missing:
        raise ScenarioValidationError(
            f"net.xml's <location> element is missing required attribute(s): {', '.join(missing)}."
        )


def _validate_poly_xml(content: bytes) -> None:
    root = _parse_xml("poly.xml", _decode_text("poly.xml", content))
    if root.tag not in ("additional", "shapes"):
        raise ScenarioValidationError(
            "poly.xml must be a SUMO polygon/POI file with an <additional> or "
            f"<shapes> root element (found <{root.tag}>)."
        )


def _validate_rou_xml(content: bytes) -> None:
    root = _parse_xml("rou.xml", _decode_text("rou.xml", content))
    if root.tag != "routes":
        raise ScenarioValidationError(
            f"rou.xml must be a SUMO route file with a <routes> root element (found <{root.tag}>)."
        )


def _validate_sumo_cfg(content: bytes) -> None:
    root = _parse_xml("sumo.cfg", _decode_text("sumo.cfg", content))
    if root.tag != "configuration":
        raise ScenarioValidationError(
            f"sumo.cfg must be a SUMO configuration file with a <configuration> root element (found <{root.tag}>)."
        )


VALIDATORS = {
    "net": _validate_net_xml,
    "poly": _validate_poly_xml,
    "rou": _validate_rou_xml,
    "sumo_cfg": _validate_sumo_cfg,
}

REQUIRED_KEYS = ("net", "poly", "rou", "sumo_cfg")


def validate_upload(files: dict) -> None:
    missing = [key for key in REQUIRED_KEYS if key not in files]
    if missing:
        raise ScenarioValidationError(f"Missing required file(s): {', '.join(missing)}.")
    for key, scenario_file in files.items():
        if not scenario_file.content:
            raise ScenarioValidationError(f"'{key}' file is empty.")
        if len(scenario_file.content) > MAX_UPLOAD_BYTES:
            raise ScenarioValidationError(
                f"'{key}' file exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB upload limit."
            )
        VALIDATORS[key](scenario_file.content)


def _meta_path(slug: str) -> Path:
    return SCENARIOS_DIR / slug / "meta.json"


def _current_dir(slug: str) -> Path:
    return SCENARIOS_DIR / slug / "current"


def _history_dir(slug: str) -> Path:
    return SCENARIOS_DIR / slug / "history"


def _load_meta(slug: str) -> dict:
    path = _meta_path(slug)
    if not path.exists():
        raise ScenarioValidationError(f"Unknown scenario '{slug}'.")
    return json.loads(path.read_text(encoding="utf-8"))


def _save_meta(slug: str, meta: dict) -> None:
    _meta_path(slug).write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")


def get_active_slug() -> str | None:
    if not ACTIVE_FILE.exists():
        return None
    try:
        return json.loads(ACTIVE_FILE.read_text(encoding="utf-8")).get("slug")
    except (json.JSONDecodeError, OSError):
        return None


def _set_active_slug(slug: str) -> None:
    SCENARIOS_DIR.mkdir(parents=True, exist_ok=True)
    ACTIVE_FILE.write_text(json.dumps({"slug": slug}, indent=2) + "\n", encoding="utf-8")


def list_scenarios() -> list[ScenarioSummary]:
    if not SCENARIOS_DIR.exists():
        return []
    active = get_active_slug()
    summaries = []
    for entry in sorted(SCENARIOS_DIR.iterdir()):
        if not entry.is_dir() or not (entry / "meta.json").exists():
            continue
        meta = _load_meta(entry.name)
        history_count = sum(1 for _ in _history_dir(entry.name).iterdir()) if _history_dir(entry.name).exists() else 0
        summaries.append(
            ScenarioSummary(
                slug=entry.name,
                country=meta.get("country", ""),
                city=meta.get("city", ""),
                created_at=meta.get("created_at", ""),
                updated_at=meta.get("updated_at", ""),
                version_count=history_count + 1,
                active=(entry.name == active),
            )
        )
    return summaries


def save_scenario(country: str, city: str, files: dict) -> ScenarioSummary:
    validate_upload(files)
    slug = _slugify(country, city)

    scenario_dir = SCENARIOS_DIR / slug
    current_dir = _current_dir(slug)
    now = datetime.now()
    now_iso = now.isoformat(timespec="seconds")

    is_new = not scenario_dir.exists()

    if current_dir.exists() and any(current_dir.iterdir()):
        history_dir = _history_dir(slug) / now.strftime("%Y%m%d-%H%M%S")
        history_dir.mkdir(parents=True, exist_ok=True)
        for existing_file in current_dir.iterdir():
            shutil.move(str(existing_file), str(history_dir / existing_file.name))

    current_dir.mkdir(parents=True, exist_ok=True)
    for key, scenario_file in files.items():
        (current_dir / LIBRARY_NAMES[key]).write_bytes(scenario_file.content)

    meta = _load_meta(slug) if not is_new else {"created_at": now_iso}
    meta.update({
        "country": country.strip(),
        "city": city.strip(),
        "updated_at": now_iso,
        "original_filenames": {key: f.filename for key, f in files.items()},
    })
    meta.setdefault("created_at", now_iso)
    _save_meta(slug, meta)

    return ScenarioSummary(
        slug=slug,
        country=meta["country"],
        city=meta["city"],
        created_at=meta["created_at"],
        updated_at=meta["updated_at"],
        version_count=sum(1 for _ in _history_dir(slug).iterdir()) + 1 if _history_dir(slug).exists() else 1,
        active=(get_active_slug() == slug),
    )


def _rewrite_sumo_cfg(text: str) -> str:
    root = ET.fromstring(text)
    input_el = root.find("input")
    if input_el is None:
        input_el = ET.SubElement(root, "input")

    targets = {
        "net-file": FIXED_NAMES["net"],
        "route-files": FIXED_NAMES["rou"],
        "additional-files": FIXED_NAMES["poly"],
    }
    for tag, value in targets.items():
        el = input_el.find(tag)
        if el is None:
            el = ET.SubElement(input_el, tag)
        el.set("value", value)

    return ET.tostring(root, encoding="unicode", xml_declaration=False)


def list_history(slug: str) -> list[str]:
    history_dir = _history_dir(slug)
    if not history_dir.exists():
        return []
    return sorted((p.name for p in history_dir.iterdir() if p.is_dir()), reverse=True)


def restore_history(slug: str, timestamp: str) -> ScenarioSummary:
    snapshot_dir = _history_dir(slug) / timestamp
    if not snapshot_dir.is_dir():
        raise ScenarioValidationError(f"No history entry '{timestamp}' for scenario '{slug}'.")

    current_dir = _current_dir(slug)
    now = datetime.now()

    if current_dir.exists() and any(current_dir.iterdir()):
        backup_dir = _history_dir(slug) / now.strftime("%Y%m%d-%H%M%S")
        backup_dir.mkdir(parents=True, exist_ok=True)
        for existing_file in current_dir.iterdir():
            shutil.move(str(existing_file), str(backup_dir / existing_file.name))

    current_dir.mkdir(parents=True, exist_ok=True)
    for stored_file in snapshot_dir.iterdir():
        shutil.copy2(str(stored_file), str(current_dir / stored_file.name))

    meta = _load_meta(slug)
    meta["updated_at"] = now.isoformat(timespec="seconds")
    _save_meta(slug, meta)

    return ScenarioSummary(
        slug=slug,
        country=meta.get("country", ""),
        city=meta.get("city", ""),
        created_at=meta.get("created_at", ""),
        updated_at=meta["updated_at"],
        version_count=sum(1 for _ in _history_dir(slug).iterdir()) + 1,
        active=(get_active_slug() == slug),
    )


@dataclass
class ActivationResult:
    slug: str
    written_dirs: list = field(default_factory=list)


def activate_scenario(slug: str) -> ActivationResult:
    current_dir = _current_dir(slug)
    if not current_dir.exists():
        raise ScenarioValidationError(f"Unknown scenario '{slug}'.")

    missing = [key for key in REQUIRED_KEYS if not (current_dir / LIBRARY_NAMES[key]).exists()]
    if missing:
        raise ScenarioValidationError(
            f"Scenario '{slug}' is missing stored file(s): {', '.join(missing)}."
        )

    sumo_cfg_text = (current_dir / LIBRARY_NAMES["sumo_cfg"]).read_text(encoding="utf-8")
    rewritten_cfg = _rewrite_sumo_cfg(sumo_cfg_text)

    written_dirs = []
    for target_dir in TARGET_DIRS:
        if not target_dir.exists():
            continue
        (target_dir / FIXED_NAMES["net"]).write_bytes((current_dir / LIBRARY_NAMES["net"]).read_bytes())
        (target_dir / FIXED_NAMES["poly"]).write_bytes((current_dir / LIBRARY_NAMES["poly"]).read_bytes())
        (target_dir / FIXED_NAMES["rou"]).write_bytes((current_dir / LIBRARY_NAMES["rou"]).read_bytes())
        (target_dir / FIXED_NAMES["sumo_cfg"]).write_text(rewritten_cfg, encoding="utf-8")
        written_dirs.append(str(target_dir.relative_to(ROOT_DIR)))

    _set_active_slug(slug)
    return ActivationResult(slug=slug, written_dirs=written_dirs)


RUN_HISTORY_PATH = SCENARIOS_DIR / "run_history.json"
MAX_RUN_HISTORY = 50


def _load_run_history() -> list[dict]:
    if not RUN_HISTORY_PATH.exists():
        return []
    try:
        return json.loads(RUN_HISTORY_PATH.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return []


def _save_run_history(runs: list[dict]) -> None:
    SCENARIOS_DIR.mkdir(parents=True, exist_ok=True)
    RUN_HISTORY_PATH.write_text(json.dumps(runs, indent=2) + "\n", encoding="utf-8")


def _scenario_label(slug: str | None) -> str:
    if not slug:
        return "unknown scenario"
    try:
        meta = _load_meta(slug)
    except ScenarioValidationError:
        return slug
    label = ", ".join(part for part in (meta.get("city"), meta.get("country")) if part)
    return label or slug


def record_run_start() -> str:
    slug = get_active_slug()
    run_id = datetime.now().isoformat(timespec="seconds")
    runs = _load_run_history()
    runs.insert(0, {
        "id": run_id,
        "scenario_slug": slug,
        "scenario_label": _scenario_label(slug),
        "started_at": run_id,
        "ended_at": None,
        "status": "running",
        "exit_code": None,
    })
    _save_run_history(runs[:MAX_RUN_HISTORY])
    return run_id


def record_run_end(run_id: str, status: str, exit_code: int | None) -> None:
    runs = _load_run_history()
    for run in runs:
        if run.get("id") == run_id:
            run["ended_at"] = datetime.now().isoformat(timespec="seconds")
            run["status"] = status
            run["exit_code"] = exit_code
            break
    _save_run_history(runs)


def list_runs() -> list[dict]:
    return _load_run_history()

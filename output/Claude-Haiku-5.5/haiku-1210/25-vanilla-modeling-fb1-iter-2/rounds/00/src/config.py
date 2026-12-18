"""Project-wide paths, constants and JSON configuration helpers."""
import json
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
RAW_DATA_PATH = DATA_DIR / "epidemic_data.xlsx"

OUTPUT_DIR = PROJECT_ROOT / "output"
IMAGES_DIR = OUTPUT_DIR / "images"
FRAMES_DIR = IMAGES_DIR / "spatial_spread_frames"
PROCESSED_DATA_DIR = OUTPUT_DIR / "data"
RESULTS_DIR = OUTPUT_DIR / "results"
REPORTS_DIR = OUTPUT_DIR / "reports"

HUBEI_POPULATION = 58_500_000   # approximate population of Hubei Province
RANDOM_SEED = 42
DATA_TRAIN_FRACTION = 0.8       # share of the real-data series used for fitting in the holdout evaluation
INCUBATION_DAYS_FOR_EXPOSED_PROXY = 5
LOG_FILE_NAME = "run_log.txt"


def ensure_output_dirs():
    """Create every output directory used by the program."""
    for directory in (IMAGES_DIR, FRAMES_DIR, PROCESSED_DATA_DIR, RESULTS_DIR, REPORTS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def load_json_config(path):
    """Load a JSON configuration file that must contain a JSON object.

    Raises ValueError with a readable message if the file is unreadable or malformed.
    """
    path = Path(path)
    try:
        with path.open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read configuration file {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("configuration file must contain a JSON object")
    return data


def save_json_config(path, data):
    """Write a dictionary as pretty-printed JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=str)

"""Project paths and static settings used by the pipeline.

All output locations follow the output directory structure given in the PRD
(section 5.5). Paths are resolved relative to the project root, which is the
parent directory of ``src``.
"""

import os

SRC_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SRC_DIR)

DATA_DIR = os.path.join(PROJECT_ROOT, "data")
EPIDEMIC_DATA_FILE = os.path.join(DATA_DIR, "epidemic_data.xlsx")

CONFIG_DIR = os.path.join(PROJECT_ROOT, "config")
MODEL_CONFIG_FILE = os.path.join(CONFIG_DIR, "model_config.json")

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "output")
IMAGES_DIR = os.path.join(OUTPUT_DIR, "images")
SPATIAL_FRAMES_DIR = os.path.join(IMAGES_DIR, "spatial_spread_frames")
PROCESSED_DATA_DIR = os.path.join(OUTPUT_DIR, "data")
RESULTS_DIR = os.path.join(OUTPUT_DIR, "results")
REPORTS_DIR = os.path.join(OUTPUT_DIR, "reports")
BACKUP_DIR = os.path.join(OUTPUT_DIR, "backup")

# Hubei Province population used to normalise the real data.
HUBEI_POPULATION = 58500000
# Mean incubation window (days) used to proxy the exposed compartment.
INCUBATION_DAYS = 5
# Spatial frames are written every this many days.
FRAME_INTERVAL_DAYS = 10

OUTPUT_DIRECTORIES = (
    DATA_DIR,
    CONFIG_DIR,
    IMAGES_DIR,
    SPATIAL_FRAMES_DIR,
    PROCESSED_DATA_DIR,
    RESULTS_DIR,
    REPORTS_DIR,
    BACKUP_DIR,
)


def ensure_directories():
    """Create every project directory that the pipeline writes to."""
    for path in OUTPUT_DIRECTORIES:
        os.makedirs(path, exist_ok=True)

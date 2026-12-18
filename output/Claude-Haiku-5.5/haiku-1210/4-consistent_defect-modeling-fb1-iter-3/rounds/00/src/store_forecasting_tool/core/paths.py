"""Filesystem locations used by the package."""

from pathlib import Path

# <task root>/src
SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_CSV_PATH = DATA_DIR / "template.csv"

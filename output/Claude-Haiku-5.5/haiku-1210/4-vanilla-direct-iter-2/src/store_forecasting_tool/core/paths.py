"""Central location of project directories."""

from pathlib import Path

# .../<task root>/src/store_forecasting_tool/core/paths.py
PACKAGE_DIR: Path = Path(__file__).resolve().parents[1]
SRC_DIR: Path = Path(__file__).resolve().parents[2]
TASK_ROOT: Path = Path(__file__).resolve().parents[3]

DATA_DIR: Path = SRC_DIR / "data"
PROJECTS_DIR: Path = DATA_DIR / "projects"
TEMPLATE_CSV_PATH: Path = DATA_DIR / "template.csv"
EVALUATION_DIR: Path = TASK_ROOT / "evaluation"

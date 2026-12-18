"""Filesystem locations used by the tool."""

from pathlib import Path

# parents[0]=core, parents[1]=store_forecasting_tool, parents[2]=src
SRC_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = SRC_DIR / "data"
PROJECTS_DIR = DATA_DIR / "projects"
TEMPLATE_PATH = DATA_DIR / "template.csv"

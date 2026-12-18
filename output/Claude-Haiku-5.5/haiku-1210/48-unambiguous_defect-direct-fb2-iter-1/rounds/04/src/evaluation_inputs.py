"""Creates the evaluation input data files required by the PRD.

Running this module as a script (``python src/evaluation_inputs.py``) or calling
``ensure_disconnected_maze()`` writes ``evaluation/inputs/disconnected_maze.npy``
(relative to the project root) together with its JSON metadata file. The maze is
an 11x11 matrix with two separate open regions, so it fails connectivity checks.
"""

import os
from typing import Optional

import numpy as np

from config import PATH, WALL
from utils.data_manager import DataManager

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
INPUT_DIR = os.path.join(PROJECT_ROOT, "evaluation", "inputs")
DISCONNECTED_MAZE_PATH = os.path.join(INPUT_DIR, "disconnected_maze.npy")


def build_disconnected_maze() -> np.ndarray:
    """Return an 11x11 maze whose open cells form two disconnected regions."""
    maze = np.full((11, 11), WALL, dtype=np.uint8)
    # Region A: left column corridor from row 1 to row 5, with a branch.
    maze[1:6, 1] = PATH
    maze[1, 1:4] = PATH
    # Region B: right side corridor, not connected to region A.
    maze[5:10, 9] = PATH
    maze[9, 6:10] = PATH
    return maze


def ensure_disconnected_maze(path: Optional[str] = None) -> str:
    """Create the disconnected maze file if it is missing and return its path."""
    target = path or DISCONNECTED_MAZE_PATH
    if not os.path.isfile(target):
        result = DataManager().save_maze(
            build_disconnected_maze(),
            target,
            {"description": "two disconnected open regions", "purpose": "connectivity check testing"},
        )
        if not result["success"]:
            raise RuntimeError(f"cannot create {target}: {result['error']}")
    return target


if __name__ == "__main__":
    print(ensure_disconnected_maze())

"""Create the evaluation fixture evaluation/inputs/disconnected_maze.npy.

The fixture is a 0/1 maze whose open cells form two separate regions, used to
exercise the connectivity check in MazeValidator. Run this module directly from
the project root:

    python src/utils/make_eval_inputs.py
"""

import os

import numpy as np

from config import PASSAGE, WALL

FIXTURE_RELATIVE_PATH = os.path.join("evaluation", "inputs", "disconnected_maze.npy")


def build_disconnected_maze():
    """Return a 7x7 uint8 maze whose open passages form two disconnected regions."""
    maze = np.full((7, 7), WALL, dtype=np.uint8)
    # Region A: top-left corridor.
    maze[1, 1:4] = PASSAGE
    maze[1:4, 1] = PASSAGE
    # Region B: bottom-right corridor, separated from region A by walls.
    maze[5, 4:6] = PASSAGE
    maze[4:6, 5] = PASSAGE
    return maze


def write_fixture(project_root=None):
    """Write the disconnected maze fixture and return its absolute path."""
    if project_root is None:
        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
    path = os.path.join(project_root, FIXTURE_RELATIVE_PATH)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    np.save(path, build_disconnected_maze())
    return path


if __name__ == "__main__":
    print(write_fixture())

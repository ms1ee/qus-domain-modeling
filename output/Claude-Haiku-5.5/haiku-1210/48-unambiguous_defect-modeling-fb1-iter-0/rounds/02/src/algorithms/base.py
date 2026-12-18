"""Shared grid helpers used by generators, solvers, validators and analyzers."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from config import PATH, WALL

Node = Tuple[int, int]
NEIGHBOR_OFFSETS: Tuple[Node, ...] = ((-1, 0), (1, 0), (0, -1), (0, 1))


@dataclass
class SearchResult:
    """Outcome of a single path search.

    Attributes:
        path: Coordinate list in [row, column] format from start to end.
        nodes_explored: Number of nodes taken for expansion.
        search_time: Elapsed wall-clock time in seconds.
        path_length: Number of nodes in the path (0 when not found).
        found: Whether a path was found.
        algorithm: Name of the algorithm that produced the result.
    """

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False
    algorithm: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """Return the result as a plain dictionary."""
        return {
            "found_solution": self.found,
            "path": self.path,
            "explored_nodes_count": self.nodes_explored,
            "path_length": self.path_length,
            "search_time": self.search_time,
            "algorithm": self.algorithm,
        }


def parse_point(point: Any, name: str = "point") -> Node:
    """Convert a [row, column] pair into a tuple of Python ints.

    Raises:
        ValueError: If the value is not a pair of integers.
    """
    if point is None:
        raise ValueError(f"{name} must be provided as [row, column]")
    if isinstance(point, np.ndarray):
        point = point.tolist()
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{name} must be a [row, column] pair, got {point!r}")
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, (int, np.integer)):
            raise ValueError(f"{name} coordinates must be integers, got {value!r}")
        values.append(int(value))
    return (values[0], values[1])


def prepare_maze(maze_matrix: Any) -> np.ndarray:
    """Validate a maze matrix and return it as a uint8 array.

    Raises:
        ValueError: For None, empty, non-numeric, non 2-D or non 0/1 input.
    """
    if maze_matrix is None:
        raise ValueError("maze matrix is None")
    try:
        arr = np.asarray(maze_matrix)
    except (ValueError, TypeError) as exc:
        raise ValueError(f"maze matrix cannot be converted to an array: {exc}") from exc
    if arr.size == 0:
        raise ValueError("maze matrix is empty")
    if arr.dtype.kind not in ("b", "i", "u", "f"):
        raise ValueError(f"maze matrix must be numeric, got dtype {arr.dtype}")
    if arr.ndim != 2:
        raise ValueError(f"maze matrix must be 2-dimensional, got {arr.ndim} dimensions")
    if not np.isin(arr, (PATH, WALL)).all():
        raise ValueError("maze matrix may only contain 0 (path) and 1 (wall)")
    return arr.astype(np.uint8)


def in_bounds(grid: np.ndarray, node: Node) -> bool:
    """Return True if the node lies inside the grid."""
    return 0 <= node[0] < grid.shape[0] and 0 <= node[1] < grid.shape[1]


def prepare_search(
    maze_matrix: Any, start_point: Any, end_point: Any
) -> Tuple[np.ndarray, Node, Node]:
    """Validate maze and endpoints for a search.

    Returns:
        Tuple of (grid, start node, end node).

    Raises:
        ValueError: If the maze or either endpoint is invalid.
    """
    grid = prepare_maze(maze_matrix)
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    for name, node in (("start_point", start), ("end_point", end)):
        if not in_bounds(grid, node):
            raise ValueError(
                f"{name} {list(node)} is out of bounds for maze of shape {grid.shape}"
            )
        if grid[node] == WALL:
            raise ValueError(f"{name} {list(node)} is a wall")
    return grid, start, end


def neighbors(grid: np.ndarray, node: Node) -> List[Node]:
    """Return open 4-connected neighbours of a node."""
    result = []
    for dr, dc in NEIGHBOR_OFFSETS:
        nxt = (node[0] + dr, node[1] + dc)
        if in_bounds(grid, nxt) and grid[nxt] == PATH:
            result.append(nxt)
    return result


def reconstruct_path(parents: Dict[Node, Optional[Node]], end: Node) -> List[List[int]]:
    """Rebuild a start-to-end path from a parent map."""
    path: List[List[int]] = []
    node: Optional[Node] = end
    while node is not None:
        path.append([node[0], node[1]])
        node = parents[node]
    path.reverse()
    return path


def reachable_open_cells(grid: np.ndarray, start: Node) -> Set[Node]:
    """Return the set of open cells reachable from start (BFS)."""
    if not in_bounds(grid, start) or grid[start] != PATH:
        return set()
    seen = {start}
    queue = deque([start])
    while queue:
        node = queue.popleft()
        for nxt in neighbors(grid, node):
            if nxt not in seen:
                seen.add(nxt)
                queue.append(nxt)
    return seen


def open_cells_connected(grid: np.ndarray) -> bool:
    """Return True if there is at least one open cell and all open cells are connected."""
    open_count = int(np.count_nonzero(grid == PATH))
    if open_count == 0:
        return False
    first = np.argwhere(grid == PATH)[0]
    reach = reachable_open_cells(grid, (int(first[0]), int(first[1])))
    return len(reach) == open_count


def as_path_list(nodes: Sequence[Node]) -> List[List[int]]:
    """Convert a sequence of nodes into a list of [row, column] lists."""
    return [[int(n[0]), int(n[1])] for n in nodes]

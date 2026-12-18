"""Shared definitions for maze search algorithms."""

from dataclasses import dataclass, field
from typing import Any, Dict, List, Tuple

from maze_validator import check_in_bounds, parse_point, to_binary_array


@dataclass
class SearchResult:
    """Outcome of a single search run."""

    path: List[List[int]] = field(default_factory=list)
    nodes_explored: int = 0
    search_time: float = 0.0
    path_length: int = 0
    found: bool = False

    def to_dict(self) -> Dict[str, Any]:
        return {
            "found_solution": self.found,
            "path": self.path,
            "explored_nodes_count": self.nodes_explored,
            "path_length": self.path_length,
            "search_time": self.search_time,
        }


def validate_search_inputs(maze_matrix: Any, start_point: Any, end_point: Any):
    """Validate maze and endpoints; return (grid, start_tuple, end_tuple).

    Raises:
        ValueError / TypeError with descriptive messages on invalid input.
    """
    grid = to_binary_array(maze_matrix)
    rows, cols = grid.shape
    start = parse_point(start_point, "start_point")
    end = parse_point(end_point, "end_point")
    check_in_bounds(start, rows, cols, "start_point")
    check_in_bounds(end, rows, cols, "end_point")
    if grid[start] == 1:
        raise ValueError(f"start_point {list(start)} lies on a wall")
    if grid[end] == 1:
        raise ValueError(f"end_point {list(end)} lies on a wall")
    return grid, start, end


def reconstruct_path(parents: Dict[Tuple[int, int], Any], end: Tuple[int, int]) -> List[Tuple[int, int]]:
    """Rebuild a start-to-end path from a parent mapping."""
    path = []
    node = end
    while node is not None:
        path.append(node)
        node = parents[node]
    path.reverse()
    return path


def to_coordinate_list(nodes) -> List[List[int]]:
    """Convert tuple coordinates into [row, column] lists."""
    return [[int(row), int(col)] for row, col in nodes]

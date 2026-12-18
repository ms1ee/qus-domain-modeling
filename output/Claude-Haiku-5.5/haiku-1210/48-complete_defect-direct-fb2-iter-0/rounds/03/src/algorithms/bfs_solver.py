"""Breadth-first search path finder returning shortest paths."""
from __future__ import annotations

import time
from collections import deque
from typing import Any, Deque, Dict, List, Optional

from utils.grid import Coord, make_result, open_neighbors, prepare_search_inputs, reconstruct_path


def solve_bfs(maze_matrix: Any, start_point: Any, end_point: Any) -> Dict[str, Any]:
    """Find a shortest path (fewest steps) using breadth-first search with a queue.

    Returns:
        Dictionary with found_solution, path, explored_nodes_count, path_length
        and search_time.

    Raises:
        TypeError / ValueError: If the inputs are invalid.
    """
    maze, start, end = prepare_search_inputs(maze_matrix, start_point, end_point)
    grid = maze.tolist()

    t0 = time.perf_counter()
    parents: Dict[Coord, Optional[Coord]] = {start: None}
    queue: Deque[Coord] = deque([start])
    explored = 0
    path: List[Coord] = []

    while queue:
        node = queue.popleft()
        explored += 1
        if node == end:
            path = reconstruct_path(parents, end)
            break
        for nb in open_neighbors(grid, node):
            if nb not in parents:
                parents[nb] = node
                queue.append(nb)
    elapsed = time.perf_counter() - t0
    return make_result(path, explored, elapsed)

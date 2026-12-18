"""Performance comparison of pathfinding algorithms and maze complexity evaluation."""

from __future__ import annotations

import statistics
import tracemalloc
from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from algorithms.common import (
    ensure_binary,
    normalize_point,
    open_grid_of,
    open_neighbors,
    shortest_distance,
    to_maze_array,
    validate_search_inputs,
)
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")
THEORETICAL_SPACE = {
    "dfs": "O(V) worst case for the explicit stack and visited set",
    "bfs": "O(V) for the FIFO queue, parent map and visited set",
    "astar": "O(V) for the open heap, g-score map and closed set",
}


def _time_summary(values: Sequence[float]) -> Dict[str, float]:
    return {
        "mean": float(statistics.mean(values)),
        "median": float(statistics.median(values)),
        "min": float(min(values)),
        "max": float(max(values)),
        "stdev": float(statistics.stdev(values)) if len(values) > 1 else 0.0,
    }


def build_recommendations(
    names: List[str],
    time_stats: Dict[str, Dict[str, float]],
    explored: Dict[str, float],
    lengths: Dict[str, int],
    space: Dict[str, Dict[str, Any]],
) -> List[str]:
    """Create algorithm recommendations from measured performance data."""
    recommendations: List[str] = []
    shortest = min(lengths.values())
    optimal = [name for name in names if lengths[name] == shortest]
    recommendations.append(
        f"Shortest path on this maze has {shortest} steps; algorithms returning it: "
        f"{', '.join(optimal)}."
    )

    if "dfs" in lengths:
        if lengths["dfs"] > shortest:
            extra = (lengths["dfs"] - shortest) / shortest * 100.0 if shortest else 0.0
            recommendations.append(
                f"DFS path is {lengths['dfs']} steps, {extra:.0f}% longer than optimal; "
                "use DFS when any valid path is sufficient and memory is tight."
            )
        else:
            recommendations.append(
                "DFS happened to return an optimal-length path here, but this is not "
                "guaranteed; use BFS or A* when optimality matters."
            )

    if "bfs" in names:
        recommendations.append(
            "BFS guarantees the shortest path and is suitable for multi-path mazes."
        )

    if "bfs" in explored and "astar" in explored and explored["bfs"] > 0:
        ratio = explored["astar"] / explored["bfs"]
        if ratio <= 0.8:
            recommendations.append(
                f"A* expanded {ratio * 100:.0f}% of the nodes BFS expanded while returning "
                "an equally short path; A* is recommended for larger or complex mazes."
            )
        else:
            recommendations.append(
                f"A* expanded {ratio * 100:.0f}% of the nodes BFS expanded on this maze; "
                "the heuristic saves little here, so BFS remains a simple optimal choice."
            )

    fastest = min(time_stats, key=lambda n: time_stats[n]["mean"])
    recommendations.append(
        f"{fastest} had the lowest mean search time "
        f"({time_stats[fastest]['mean']:.6f} s) on this maze."
    )

    if optimal:
        best = min(optimal, key=lambda n: time_stats[n]["mean"])
        recommendations.append(
            f"Recommended for this maze: {best} (returns an optimal path and is the "
            "fastest among optimal algorithms)."
        )

    if space:
        lowest_memory = min(space, key=lambda n: space[n]["peak_memory_bytes"])
        recommendations.append(
            f"{lowest_memory} used the least peak memory "
            f"({space[lowest_memory]['peak_memory_bytes']} bytes); prefer it on "
            "memory-constrained systems."
        )
    return recommendations


class PerformanceAnalyzer:
    """Runs and compares pathfinding algorithms on a given maze."""

    def __init__(self, path_finder: Optional[PathFinder] = None) -> None:
        self.path_finder = path_finder if path_finder is not None else PathFinder()
        self.iterations: int = 0

    @staticmethod
    def _normalize_algorithms(algorithms: Any) -> List[str]:
        if algorithms is None:
            requested: List[Any] = list(SUPPORTED_ALGORITHMS)
        elif isinstance(algorithms, str):
            raise ValueError("algorithms must be a list of names, not a single string")
        else:
            try:
                requested = list(algorithms)
            except TypeError as exc:
                raise ValueError("algorithms must be an iterable of names") from exc
        names: List[str] = []
        for item in requested:
            name = item.strip().lower() if isinstance(item, str) else ""
            if name not in SUPPORTED_ALGORITHMS:
                raise ValueError(
                    f"unsupported algorithm {item!r}; choose from dfs, bfs, astar"
                )
            if name not in names:
                names.append(name)
        if len(names) < 2:
            raise ValueError("at least two distinct algorithms are required for comparison")
        return names

    @staticmethod
    def _validate_iterations(iterations: Any) -> int:
        if isinstance(iterations, bool):
            raise ValueError("iterations must be a positive integer")
        try:
            value = int(iterations)
        except (TypeError, ValueError) as exc:
            raise ValueError("iterations must be a positive integer") from exc
        if value != iterations or value < 1:
            raise ValueError("iterations must be a positive integer")
        return value

    def _measure_peak(self, name: str, arr: np.ndarray, start, end) -> int:
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            base, _ = tracemalloc.get_traced_memory()
            self.path_finder.solve(name, arr, list(start), list(end))
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if not was_tracing:
                tracemalloc.stop()
        return int(max(0, peak - base))

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "iterations": 0,
            "algorithms": [],
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
        }

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Any = None,
        iterations: Any = 5,
    ) -> Dict[str, Any]:
        """Compare algorithms and return a full performance report."""
        try:
            names = self._normalize_algorithms(algorithms)
            runs = self._validate_iterations(iterations)
            arr, start, end = validate_search_inputs(maze_matrix, start_point, end_point)
        except ValueError as exc:
            return self._error(str(exc))

        self.iterations = runs
        time_stats: Dict[str, Dict[str, float]] = {}
        explored: Dict[str, float] = {}
        lengths: Dict[str, int] = {}
        space: Dict[str, Dict[str, Any]] = {}

        for name in names:
            times: List[float] = []
            counts: List[int] = []
            length = -1
            for _ in range(runs):
                result = self.path_finder.solve(name, arr, list(start), list(end))
                if not result["found_solution"]:
                    return self._error(
                        f"{name} could not find a path from {list(start)} to {list(end)}: "
                        f"{result.get('error')}"
                    )
                times.append(result["search_time"])
                counts.append(result["explored_nodes_count"])
                length = result["path_length"]
            time_stats[name] = _time_summary(times)
            explored[name] = float(statistics.mean(counts))
            lengths[name] = int(length)
            space[name] = {
                "peak_memory_bytes": self._measure_peak(name, arr, start, end),
                "theoretical": THEORETICAL_SPACE[name],
            }

        return {
            "success": True,
            "error": None,
            "iterations": runs,
            "algorithms": names,
            "time_statistics": time_stats,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "space_complexity": space,
            "recommendations": build_recommendations(
                names, time_stats, explored, lengths, space
            ),
        }


class ComplexityEvaluator:
    """Scores maze complexity from its solution path and structure.

    complexity_score = 100 * path_length / open_cell_count (capped at 100), i.e.
    the percentage of corridor cells that lie on the solution path. Smaller mazes
    with the same proportion of solution path score higher. Branch points and
    dead ends are reported as statistics and are not part of the score.
    """

    EASY_THRESHOLD = 40.0
    MEDIUM_THRESHOLD = 20.0

    def __init__(self) -> None:
        self.scoring_rules: Dict[str, Any] = {
            "score_formula": "min(100, 100 * path_length / open_cell_count)",
            "easy_threshold": self.EASY_THRESHOLD,
            "medium_threshold": self.MEDIUM_THRESHOLD,
            "branch_point_definition": "path cell with 3 or more open neighbours",
            "dead_end_definition": "path cell with exactly 1 open neighbour, excluding start and end",
        }

    def _difficulty(self, score: float) -> str:
        if score >= self.EASY_THRESHOLD:
            return "Easy"
        if score >= self.MEDIUM_THRESHOLD:
            return "Medium"
        return "Hard"

    def evaluate(
        self, maze_matrix: Any, start_point: Any = None, end_point: Any = None
    ) -> Dict[str, Any]:
        """Evaluate a maze. Default endpoints are the first and last path cells."""
        try:
            arr = to_maze_array(maze_matrix)
            ensure_binary(arr)
            open_grid = open_grid_of(arr)
            open_cells = [
                (r, c) for r in range(arr.shape[0]) for c in range(arr.shape[1])
                if open_grid[r][c]
            ]
            if not open_cells:
                raise ValueError("maze has no path cells")
            start = (
                open_cells[0]
                if start_point is None
                else normalize_point(start_point, arr.shape, "start_point")
            )
            end = (
                open_cells[-1]
                if end_point is None
                else normalize_point(end_point, arr.shape, "end_point")
            )
            if not open_grid[start[0]][start[1]]:
                raise ValueError("start_point is a wall")
            if not open_grid[end[0]][end[1]]:
                raise ValueError("end_point is a wall")

            path_length = shortest_distance(open_grid, start, end)
            if path_length is None:
                raise ValueError("end_point is not reachable from start_point")

            branch_points = 0
            dead_ends = 0
            for cell in open_cells:
                degree = sum(1 for _ in open_neighbors(open_grid, cell))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1 and cell not in (start, end):
                    dead_ends += 1

            score = min(100.0, 100.0 * path_length / len(open_cells))
            return {
                "success": True,
                "error": None,
                "complexity_score": round(score, 2),
                "path_length": int(path_length),
                "branch_point_count": int(branch_points),
                "dead_end_count": int(dead_ends),
                "difficulty_level": self._difficulty(score),
                "open_cell_count": len(open_cells),
                "maze_shape": [int(arr.shape[0]), int(arr.shape[1])],
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
            }
        except ValueError as exc:
            return {
                "success": False,
                "error": str(exc),
                "complexity_score": 0.0,
                "path_length": 0,
                "branch_point_count": 0,
                "dead_end_count": 0,
                "difficulty_level": "Unknown",
            }

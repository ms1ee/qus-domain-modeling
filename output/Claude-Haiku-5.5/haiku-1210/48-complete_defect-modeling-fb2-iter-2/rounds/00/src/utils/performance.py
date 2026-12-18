"""Performance analysis: algorithm comparison and maze complexity evaluation."""

from collections import deque
from numbers import Integral
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from maze_validator import (
    check_in_bounds,
    iter_open_neighbors,
    parse_point,
    to_binary_array,
)
from path_finder import PathFinder, normalize_algorithm_name

DEFAULT_ALGORITHMS = ("dfs", "bfs", "astar")


def _validate_iterations(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, Integral):
        raise TypeError("iterations must be an integer")
    if value <= 0:
        raise ValueError(f"iterations must be positive, got {value}")
    return int(value)


def _farthest_open_cell(grid: np.ndarray, start: Tuple[int, int]) -> Tuple[int, int]:
    """Return the open cell farthest (in steps) from start."""
    seen = {start}
    queue = deque([start])
    last = start
    while queue:
        node = queue.popleft()
        last = node
        for neighbor in iter_open_neighbors(grid, node[0], node[1]):
            if neighbor not in seen:
                seen.add(neighbor)
                queue.append(neighbor)
    return last


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, iterations: int = 3):
        self.iterations = _validate_iterations(iterations)
        self.path_finder = PathFinder()

    # ------------------------------------------------------------------
    # Algorithm comparison
    # ------------------------------------------------------------------
    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Optional[List[str]] = None,
        iterations: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict with keys: success, iterations, statistics (list of dicts with
            algorithm_name, average_time, average_nodes_explored,
            average_path_length, found_solution), report (str),
            recommendations (list[str]), errors (list[str]).
        """
        try:
            runs = self.iterations if iterations is None else _validate_iterations(iterations)
        except (TypeError, ValueError) as exc:
            return self._failure(str(exc))

        if algorithms is None:
            algorithms = list(DEFAULT_ALGORITHMS)
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            return self._failure("algorithms must be a list of algorithm names")
        if len(algorithms) == 0:
            return self._failure("algorithms list must not be empty")

        errors: List[str] = []
        statistics: List[Dict[str, Any]] = []
        for name in algorithms:
            try:
                key = normalize_algorithm_name(name)
            except (TypeError, ValueError) as exc:
                errors.append(str(exc))
                continue

            times: List[float] = []
            nodes: List[int] = []
            lengths: List[int] = []
            found_all = True
            failed = False
            for _ in range(runs):
                outcome = self.path_finder.solve(key, maze_matrix, start_point, end_point)
                if outcome["error"]:
                    errors.append(f"{key}: {outcome['error']}")
                    failed = True
                    break
                times.append(float(outcome["search_time"]))
                nodes.append(int(outcome["explored_nodes_count"]))
                lengths.append(int(outcome["path_length"]))
                found_all = found_all and bool(outcome["found_solution"])
            if failed or not times:
                continue

            statistics.append({
                "algorithm_name": key,
                "average_time": sum(times) / len(times),
                "average_nodes_explored": sum(nodes) / len(nodes),
                "average_path_length": sum(lengths) / len(lengths),
                "found_solution": found_all,
            })

        if not statistics:
            return {
                "success": False,
                "iterations": runs,
                "statistics": [],
                "report": "",
                "recommendations": [],
                "errors": errors or ["no algorithms were compared"],
            }

        return {
            "success": True,
            "iterations": runs,
            "statistics": statistics,
            "report": self._format_report(statistics, runs),
            "recommendations": self._build_recommendations(statistics),
            "errors": errors,
        }

    @staticmethod
    def _failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "iterations": 0,
            "statistics": [],
            "report": "",
            "recommendations": [],
            "errors": [message],
        }

    @staticmethod
    def _format_report(statistics: List[Dict[str, Any]], runs: int) -> str:
        lines = [
            f"Algorithm performance comparison ({runs} iteration(s))",
            "-" * 72,
            f"{'Algorithm':<12}{'Avg time (s)':>16}{'Avg nodes':>14}{'Avg path':>14}{'Found':>10}",
        ]
        for stat in statistics:
            lines.append(
                f"{stat['algorithm_name']:<12}"
                f"{stat['average_time']:>16.6f}"
                f"{stat['average_nodes_explored']:>14.1f}"
                f"{stat['average_path_length']:>14.1f}"
                f"{str(stat['found_solution']):>10}"
            )
        return "\n".join(lines)

    @staticmethod
    def _build_recommendations(statistics: List[Dict[str, Any]]) -> List[str]:
        found = [s for s in statistics if s["found_solution"]]
        if not found:
            return ["No algorithm found a path; check that the start and end points are connected."]

        recommendations: List[str] = []
        fastest = min(found, key=lambda s: s["average_time"])
        recommendations.append(
            f"Fastest search: {fastest['algorithm_name']} "
            f"({fastest['average_time']:.6f} s on average)."
        )
        fewest = min(found, key=lambda s: s["average_nodes_explored"])
        recommendations.append(
            f"Fewest explored nodes: {fewest['algorithm_name']} "
            f"({fewest['average_nodes_explored']:.1f} nodes on average)."
        )

        shortest = min(s["average_path_length"] for s in found)
        optimal = [s["algorithm_name"] for s in found if s["average_path_length"] == shortest]
        recommendations.append(
            f"Shortest path length {shortest:.0f} achieved by: {', '.join(optimal)}."
        )

        by_name = {s["algorithm_name"]: s for s in found}
        if "dfs" in by_name and by_name["dfs"]["average_path_length"] > shortest:
            recommendations.append(
                "DFS does not guarantee the shortest path; use BFS or A* when optimality matters."
            )
        if "bfs" in by_name and "astar" in by_name:
            bfs_nodes = by_name["bfs"]["average_nodes_explored"]
            astar_nodes = by_name["astar"]["average_nodes_explored"]
            if bfs_nodes > 0:
                ratio = astar_nodes / bfs_nodes
                if ratio < 1.0:
                    recommendations.append(
                        f"A* explored {100 * (1 - ratio):.1f}% fewer nodes than BFS "
                        f"while returning a path of the same length; prefer A* for complex mazes."
                    )
                else:
                    recommendations.append(
                        "A* did not reduce exploration on this maze; BFS is an equally good choice."
                    )

        if "astar" in by_name and by_name["astar"]["average_path_length"] == shortest:
            recommendations.append("Overall suggestion: use A* for optimal and efficient pathfinding.")
        elif "bfs" in by_name and by_name["bfs"]["average_path_length"] == shortest:
            recommendations.append("Overall suggestion: use BFS for guaranteed shortest paths.")
        else:
            recommendations.append(
                f"Overall suggestion: use {fastest['algorithm_name']} if speed matters more than path optimality."
            )
        return recommendations

    # ------------------------------------------------------------------
    # Complexity evaluation
    # ------------------------------------------------------------------
    def evaluate_complexity(
        self,
        maze_matrix: Any,
        start_point: Optional[Any] = None,
        end_point: Optional[Any] = None,
    ) -> Dict[str, Any]:
        """Assess maze complexity.

        When start/end are omitted, the first open cell is used as start and the
        open cell farthest from it is used as end.

        Returns:
            dict with keys: success, complexity_score (float 0-100),
            branch_point_count, dead_end_count, path_length, difficulty_level,
            open_cell_count, path_found, start_point, end_point, error.
        """
        try:
            grid = to_binary_array(maze_matrix)
            rows, cols = grid.shape
            open_cells = np.argwhere(grid == 0)
            open_count = int(len(open_cells))
            if open_count == 0:
                raise ValueError("maze has no open cells")

            branch_count = 0
            dead_end_count = 0
            for row, col in open_cells:
                degree = sum(1 for _ in iter_open_neighbors(grid, int(row), int(col)))
                if degree >= 3:
                    branch_count += 1
                elif degree == 1:
                    dead_end_count += 1

            if start_point is None:
                start = (int(open_cells[0][0]), int(open_cells[0][1]))
            else:
                start = parse_point(start_point, "start_point")
                check_in_bounds(start, rows, cols, "start_point")
            if grid[start] == 1:
                raise ValueError(f"start_point {list(start)} lies on a wall")

            if end_point is None:
                end = _farthest_open_cell(grid, start)
            else:
                end = parse_point(end_point, "end_point")
                check_in_bounds(end, rows, cols, "end_point")

            outcome = self.path_finder.solve("bfs", grid, list(start), list(end))
            if outcome["error"]:
                raise ValueError(outcome["error"])
            path_found = bool(outcome["found_solution"])
            path_length = int(outcome["path_length"]) if path_found else 0
        except (TypeError, ValueError) as exc:
            return {
                "success": False,
                "complexity_score": 0.0,
                "branch_point_count": 0,
                "dead_end_count": 0,
                "path_length": 0,
                "difficulty_level": "unknown",
                "open_cell_count": 0,
                "path_found": False,
                "start_point": None,
                "end_point": None,
                "error": str(exc),
            }

        path_term = min(1.0, 2.0 * path_length / open_count) if path_found else 0.0
        branch_term = min(1.0, 5.0 * branch_count / open_count)
        dead_term = min(1.0, 5.0 * dead_end_count / open_count)
        score = round(100.0 * (0.4 * path_term + 0.3 * branch_term + 0.3 * dead_term), 2)

        if score < 30:
            difficulty = "Easy"
        elif score < 55:
            difficulty = "Medium"
        elif score < 75:
            difficulty = "Hard"
        else:
            difficulty = "Expert"

        return {
            "success": True,
            "complexity_score": float(score),
            "branch_point_count": branch_count,
            "dead_end_count": dead_end_count,
            "path_length": path_length,
            "difficulty_level": difficulty,
            "open_cell_count": open_count,
            "path_found": path_found,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "error": None,
        }

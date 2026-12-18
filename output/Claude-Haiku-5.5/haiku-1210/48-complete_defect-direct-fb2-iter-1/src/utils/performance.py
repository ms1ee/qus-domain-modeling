"""Algorithm performance comparison and maze complexity evaluation."""

import statistics
from typing import Any, Dict, List

import numpy as np

from algorithms.search_utils import farthest_cell, open_mask
from maze_validator import MazeValidator
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Benchmarks pathfinding algorithms and scores maze complexity."""

    def __init__(self) -> None:
        self._finder = PathFinder()
        self._validator = MazeValidator()

    def compare_algorithms(self, maze_matrix: Any, start_point: Any, end_point: Any,
                           algorithms: Any, iterations: Any) -> Dict[str, Any]:
        """Compare search algorithms on one maze.

        Args:
            maze_matrix: 2D maze matrix.
            start_point, end_point: [row, col] coordinates.
            algorithms: list of names among "dfs", "bfs", "astar".
            iterations: positive number of timed runs per algorithm.

        Returns:
            dict with success, error, results (per algorithm statistics),
            time_comparison, explored_comparison, path_length_comparison,
            fastest_algorithm, fewest_explored_algorithm, shortest_path_algorithm,
            and recommendations (list[str]).
        """
        report = self._empty_comparison()
        try:
            names = self._normalize_algorithms(algorithms)
            runs = self._normalize_iterations(iterations)
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            return report

        validation = self._validator.validate(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            report["error"] = "invalid input: " + validation["error_message"]
            return report

        for name in names:
            report["results"][name] = self._benchmark(name, maze_matrix, start_point, end_point, runs)
        self._summarize(report, names)
        report["success"] = True
        return report

    def evaluate_complexity(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Score the complexity of a maze.

        The score (0-100) combines the normalized shortest path length, the
        branch point ratio (open cells with 3+ open neighbours), and the dead
        end ratio (open cells with exactly one open neighbour).

        Returns:
            dict with success, error, complexity_score, difficulty_level,
            and statistics (path_length, branch_points, dead_ends, open_cells,
            start_point, end_point).
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": None,
            "difficulty_level": None,
            "statistics": {},
        }
        validation = self._validator.validate(maze_matrix, start_point, end_point)
        if not validation["valid"]:
            result["error"] = "invalid input: " + validation["error_message"]
            return result

        maze = np.asarray(maze_matrix).astype(np.uint8)
        open_arr = (maze == 0).astype(np.int64)
        open_cells = int(open_arr.sum())

        if validation["start_point"] is not None:
            start = tuple(validation["start_point"])
        else:
            idx = np.argwhere(open_arr == 1)[0]
            start = (int(idx[0]), int(idx[1]))
        if validation["end_point"] is not None:
            end = tuple(validation["end_point"])
        else:
            end, _ = farthest_cell(open_mask(maze), start)

        path_result = self._finder.solve("bfs", maze, list(start), list(end))
        if not path_result["found_solution"]:
            result["error"] = "start and end are not connected"
            return result
        path_length = path_result["path_length"]

        padded = np.pad(open_arr, 1)
        neighbor_counts = (padded[:-2, 1:-1] + padded[2:, 1:-1]
                           + padded[1:-1, :-2] + padded[1:-1, 2:])
        branch_points = int(np.count_nonzero((open_arr == 1) & (neighbor_counts >= 3)))
        dead_ends = int(np.count_nonzero((open_arr == 1) & (neighbor_counts == 1)))

        path_ratio = path_length / open_cells
        branch_ratio = branch_points / open_cells
        dead_ratio = dead_ends / open_cells
        raw = (0.5 * min(1.0, path_ratio * 3)
               + 0.3 * min(1.0, branch_ratio * 5)
               + 0.2 * min(1.0, dead_ratio * 5))
        score = round(max(0.0, min(100.0, 100.0 * raw)), 2)

        if score < 25:
            difficulty = "easy"
        elif score < 50:
            difficulty = "medium"
        elif score < 75:
            difficulty = "hard"
        else:
            difficulty = "expert"

        result.update({
            "success": True,
            "complexity_score": score,
            "difficulty_level": difficulty,
            "statistics": {
                "path_length": int(path_length),
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_cells,
                "start_point": list(start),
                "end_point": list(end),
            },
        })
        return result

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _empty_comparison() -> Dict[str, Any]:
        return {
            "success": False,
            "error": None,
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "fastest_algorithm": None,
            "fewest_explored_algorithm": None,
            "shortest_path_algorithm": None,
            "recommendations": [],
        }

    @staticmethod
    def _normalize_algorithms(algorithms: Any) -> List[str]:
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise TypeError("algorithms must be a non-empty list of 'dfs', 'bfs', 'astar'")
        names: List[str] = []
        for item in algorithms:
            name = item.strip().lower() if isinstance(item, str) else None
            if name not in PathFinder.ALGORITHMS:
                raise ValueError(f"unsupported algorithm {item!r}; choose from {list(PathFinder.ALGORITHMS)}")
            if name not in names:
                names.append(name)
        return names

    @staticmethod
    def _normalize_iterations(iterations: Any) -> int:
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        return int(iterations)

    def _benchmark(self, name: str, maze_matrix: Any, start_point: Any, end_point: Any, runs: int) -> Dict[str, Any]:
        times: List[float] = []
        explored: List[int] = []
        found_flags: List[bool] = []
        last: Dict[str, Any] = {}
        for _ in range(runs):
            last = self._finder.solve(name, maze_matrix, start_point, end_point)
            times.append(last["search_time"])
            explored.append(last["explored_nodes_count"])
            found_flags.append(last["found_solution"])
        found = all(found_flags)
        return {
            "algorithm": name,
            "iterations": runs,
            "found_solution": found,
            "avg_search_time": statistics.mean(times),
            "min_search_time": min(times),
            "max_search_time": max(times),
            "avg_explored_nodes": statistics.mean(explored),
            "path_length": last["path_length"] if found else 0,
            "path": last["path"],
        }

    @staticmethod
    def _summarize(report: Dict[str, Any], names: List[str]) -> None:
        results = report["results"]
        for name in names:
            stats = results[name]
            report["time_comparison"][name] = stats["avg_search_time"]
            report["explored_comparison"][name] = stats["avg_explored_nodes"]
            report["path_length_comparison"][name] = stats["path_length"]

        recs = report["recommendations"]
        found = [n for n in names if results[n]["found_solution"]]
        if not found:
            recs.append("No algorithm found a path; check that the start and end points are connected.")
            return
        if len(names) == 1:
            recs.append("Only one algorithm was compared; include 'bfs' and 'astar' for a meaningful comparison.")

        times = report["time_comparison"]
        explored = report["explored_comparison"]
        lengths = report["path_length_comparison"]
        fastest = min(found, key=lambda n: times[n])
        fewest = min(found, key=lambda n: explored[n])
        shortest = min(found, key=lambda n: (lengths[n], times[n]))
        report["fastest_algorithm"] = fastest
        report["fewest_explored_algorithm"] = fewest
        report["shortest_path_algorithm"] = shortest

        best_length = lengths[shortest]
        recs.append(f"Use {shortest.upper()} when the shortest path is required (length {best_length}).")
        recs.append(f"{fastest.upper()} had the lowest average search time ({times[fastest]:.6f} s).")

        if "bfs" in found and "astar" in found:
            bfs_explored = explored["bfs"]
            astar_explored = explored["astar"]
            if bfs_explored > 0:
                reduction = 1.0 - astar_explored / bfs_explored
                if reduction >= 0:
                    recs.append(f"A* explored {reduction:.0%} fewer nodes than BFS; prefer A* for complex mazes.")
                else:
                    recs.append("On this maze BFS explored fewer nodes than A*; the heuristic gave no advantage here.")

        if "dfs" in found and lengths["dfs"] > best_length:
            extra = lengths["dfs"] - best_length
            recs.append(
                f"DFS path is {extra} steps longer than the optimal path; use DFS only when any path is acceptable "
                "and memory is limited."
            )

        if len({lengths[n] for n in found}) == 1 and len(found) > 1:
            recs.append("All compared algorithms returned paths of the same length.")
        missing = [n for n in names if not results[n]["found_solution"]]
        if missing:
            recs.append(f"Algorithms that did not find a path: {', '.join(m.upper() for m in missing)}.")

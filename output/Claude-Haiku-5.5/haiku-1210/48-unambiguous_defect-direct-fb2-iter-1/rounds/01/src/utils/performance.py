"""Algorithm performance comparison and maze complexity evaluation."""

import math
from typing import Any, Dict, List

import numpy as np

from config import DEFAULT_ITERATIONS, LARGE_MAZE_OPEN_CELLS, PATH, SOLVING_ALGORITHMS, normalize_algorithm
from core_utils import bfs_distances, check_maze_matrix, count_regions, validate_endpoints
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self) -> None:
        self._finder = PathFinder()

    @staticmethod
    def _normalize_algorithms(algorithms: Any) -> List[str]:
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        result: List[str] = []
        for algo in algorithms:
            name = normalize_algorithm(algo)
            if name is None or name not in SOLVING_ALGORITHMS:
                raise ValueError(f"unsupported algorithm {algo!r}, choose from {SOLVING_ALGORITHMS}")
            if name not in result:
                result.append(name)
        return result

    @staticmethod
    def _normalize_iterations(iterations: Any) -> int:
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        return int(iterations)

    def compare_algorithms(self, maze_matrix: Any, start_point: Any, end_point: Any,
                           algorithms: Any, iterations: Any = DEFAULT_ITERATIONS) -> Dict[str, Any]:
        """Run each algorithm `iterations` times and build a comparison report.

        Returns dict with: success, error, results (per algorithm), time_comparison,
        explored_comparison, path_length_comparison, recommendations (list[str]).
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "results": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "recommendations": [],
        }
        try:
            maze = check_maze_matrix(maze_matrix)
            start, end = validate_endpoints(maze, start_point, end_point)
            algos = self._normalize_algorithms(algorithms)
            iters = self._normalize_iterations(iterations)
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            return report

        for algo in algos:
            times: List[float] = []
            last: Dict[str, Any] = {}
            for _ in range(iters):
                res = self._finder.solve(algo, maze, list(start), list(end))
                if res["error"]:
                    report["error"] = res["error"]
                    return report
                times.append(res["search_time"])
                last = res
            avg_time = float(sum(times) / len(times))
            report["results"][algo] = {
                "found_solution": last["found_solution"],
                "avg_search_time": avg_time,
                "min_search_time": float(min(times)),
                "max_search_time": float(max(times)),
                "explored_nodes_count": last["explored_nodes_count"],
                "path_length": last["path_length"],
                "iterations": iters,
            }
            report["time_comparison"][algo] = avg_time
            report["explored_comparison"][algo] = last["explored_nodes_count"]
            report["path_length_comparison"][algo] = last["path_length"]

        report["recommendations"] = self._recommend(report["results"], maze)
        report["success"] = True
        return report

    @staticmethod
    def _recommend(results: Dict[str, Any], maze: np.ndarray) -> List[str]:
        found = {a: r for a, r in results.items() if r["found_solution"]}
        if not found:
            return ["No algorithm found a path between start_point and end_point; "
                    "the maze may be disconnected or unsolvable."]
        recs: List[str] = []
        fastest = min(found, key=lambda a: found[a]["avg_search_time"])
        fewest = min(found, key=lambda a: found[a]["explored_nodes_count"])
        shortest = min(found, key=lambda a: found[a]["path_length"])
        recs.append(f"Fastest average search time: {fastest} "
                    f"({found[fastest]['avg_search_time']:.6f} s).")
        recs.append(f"Fewest explored nodes: {fewest} "
                    f"({found[fewest]['explored_nodes_count']} nodes).")
        recs.append(f"Shortest path length: {shortest} "
                    f"({found[shortest]['path_length']} cells).")

        if "astar" in found and "bfs" in found and found["bfs"]["explored_nodes_count"] > 0:
            ratio = 100.0 * found["astar"]["explored_nodes_count"] / found["bfs"]["explored_nodes_count"]
            if found["astar"]["path_length"] == found["bfs"]["path_length"]:
                recs.append(f"A* finds an optimal path of the same length as BFS while exploring "
                            f"{ratio:.1f}% of the nodes BFS explores.")
        if "dfs" in found and "bfs" in found and found["dfs"]["path_length"] > found["bfs"]["path_length"]:
            recs.append("DFS path is longer than the optimal path; use BFS or A* when path length matters.")

        open_cells = int(np.sum(maze == PATH))
        size_note = "large" if open_cells >= LARGE_MAZE_OPEN_CELLS else "small"
        if "astar" in found:
            recommended = "astar"
            reason = "optimal path with the fewest explored nodes among optimal solvers"
        else:
            recommended = shortest
            reason = "shortest path among the available algorithms"
        recs.append(f"Recommended algorithm: {recommended} ({reason}; {size_note} maze with "
                    f"{open_cells} open cells).")
        return recs

    def evaluate_complexity(self, maze_matrix: Any) -> Dict[str, Any]:
        """Evaluate structural complexity of a maze.

        Returns dict with: success, error, complexity_score (0-100), difficulty,
        statistics (path_length, branch_points, dead_ends, open_cells, regions, ...).
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty": None,
            "statistics": {},
        }
        try:
            maze = check_maze_matrix(maze_matrix)
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            return report

        open_mask = maze == PATH
        open_cells = int(open_mask.sum())
        if open_cells == 0:
            report["error"] = "maze contains no open paths"
            return report

        padded = np.pad(open_mask.astype(np.int32), 1)
        degree = (padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:])[open_mask]
        dead_ends = int(np.sum(degree == 1))
        branch_points = int(np.sum(degree >= 3))

        first = np.argwhere(open_mask)[0]
        start = (int(first[0]), int(first[1]))
        d1 = bfs_distances(maze, start)
        far = max(d1, key=d1.get)
        d2 = bfs_distances(maze, far)
        longest_cells = max(d2.values()) + 1

        regions = count_regions(maze)
        size_component = min(100.0, 100.0 * math.log10(max(open_cells, 1)) / 4.0)
        structure_component = min(100.0, (branch_points + dead_ends) / open_cells * 200.0)
        length_component = min(100.0, longest_cells / open_cells * 100.0)
        score = round(0.5 * size_component + 0.3 * structure_component + 0.2 * length_component, 2)

        if score < 25:
            difficulty = "Easy"
        elif score < 50:
            difficulty = "Medium"
        elif score < 75:
            difficulty = "Hard"
        else:
            difficulty = "Expert"

        report.update({
            "success": True,
            "complexity_score": float(score),
            "difficulty": difficulty,
            "statistics": {
                "rows": int(maze.shape[0]),
                "cols": int(maze.shape[1]),
                "open_cells": open_cells,
                "wall_cells": int(maze.size - open_cells),
                "open_ratio": round(open_cells / maze.size, 4),
                "path_length": longest_cells,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "regions": regions,
            },
        })
        return report

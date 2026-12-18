"""Performance comparison and maze complexity analysis."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.bfs_solver import solve_bfs
from maze_validator import MazeValidator
from path_finder import PathFinder
from config import DEFAULT_ITERATIONS, SUPPORTED_SOLVERS
from utils.coords import to_point


class PerformanceAnalyzer:
    """Compares solver performance and evaluates maze complexity."""

    def __init__(self) -> None:
        self._finder = PathFinder()

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Any = SUPPORTED_SOLVERS,
        iterations: int = DEFAULT_ITERATIONS,
    ) -> Dict[str, Any]:
        """Run each algorithm several times and compare results.

        Returns:
            dict with success, error, stats (per-algorithm statistics),
            time_comparison, explored_comparison, path_length_comparison,
            best (fastest/fewest explored/shortest) and recommendations (list[str]).
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "stats": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "best": {},
            "recommendations": [],
        }

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            report["error"] = "iterations must be a positive integer"
            return report
        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            report["error"] = "algorithms must be a non-empty list of algorithm names"
            return report

        names: List[str] = []
        for algorithm in algorithms:
            if not isinstance(algorithm, str):
                report["error"] = f"algorithm names must be strings, got {type(algorithm).__name__}"
                return report
            name = algorithm.strip().lower()
            if name not in SUPPORTED_SOLVERS:
                report["error"] = f"Unsupported algorithm '{algorithm}'. Supported: dfs, bfs, astar"
                return report
            if name not in names:
                names.append(name)

        validation = MazeValidator().validate(maze_matrix, start_point, end_point, require_connected=False)
        if not validation["valid"]:
            report["error"] = validation["message"]
            return report

        stats: Dict[str, Dict[str, Any]] = {}
        for name in names:
            times: List[float] = []
            explored: List[int] = []
            lengths: List[int] = []
            error: Optional[str] = None
            for _ in range(int(iterations)):
                run = self._finder.solve(name, maze_matrix, start_point, end_point)
                if run["error"]:
                    error = run["error"]
                    break
                times.append(run["search_time"])
                explored.append(run["explored_nodes_count"])
                if run["found_solution"]:
                    lengths.append(run["path_length"])

            if error is not None:
                stats[name] = {"algorithm": name, "success": False, "error": error}
                continue

            found = len(lengths) == int(iterations)
            stats[name] = {
                "algorithm": name,
                "success": True,
                "error": None,
                "found_solution": found,
                "iterations": int(iterations),
                "avg_time": float(np.mean(times)),
                "min_time": float(np.min(times)),
                "max_time": float(np.max(times)),
                "avg_explored_nodes": float(np.mean(explored)),
                "path_length": int(lengths[-1]) if found else 0,
            }

        report["stats"] = stats
        ok = {n: s for n, s in stats.items() if s["success"]}
        for name, s in ok.items():
            report["time_comparison"][name] = s["avg_time"]
            report["explored_comparison"][name] = s["avg_explored_nodes"]
            report["path_length_comparison"][name] = s["path_length"]

        found_stats = {n: s for n, s in ok.items() if s["found_solution"]}
        if found_stats:
            report["best"] = {
                "fastest": min(found_stats, key=lambda n: found_stats[n]["avg_time"]),
                "fewest_explored": min(found_stats, key=lambda n: found_stats[n]["avg_explored_nodes"]),
                "shortest_path": min(found_stats, key=lambda n: found_stats[n]["path_length"]),
            }

        report["recommendations"] = self._recommendations(ok, found_stats, int(iterations))
        report["success"] = len(ok) > 0
        if not ok:
            report["error"] = "all algorithms failed to run"
        return report

    @staticmethod
    def _recommendations(ok: Dict[str, Any], found: Dict[str, Any], iterations: int) -> List[str]:
        recs: List[str] = []
        if not found:
            recs.append("No algorithm found a path between the given points; verify the maze is connected.")
        else:
            fastest = min(found, key=lambda n: found[n]["avg_time"])
            recs.append(
                f"Fastest on average: {fastest} ({found[fastest]['avg_time']:.6f} s over {iterations} iterations)."
            )
        if "bfs" in found and "astar" in found:
            bfs, astar = found["bfs"], found["astar"]
            if bfs["avg_explored_nodes"] > 0 and astar["avg_explored_nodes"] < bfs["avg_explored_nodes"]:
                saving = 100.0 * (1 - astar["avg_explored_nodes"] / bfs["avg_explored_nodes"])
                recs.append(
                    f"A* explored {saving:.1f}% fewer nodes than BFS while returning a path of the "
                    f"same length ({astar['path_length']}); prefer A* for large or complex mazes."
                )
            else:
                recs.append("On this maze A* gave no exploration advantage over BFS; BFS is a simple optimal choice.")
            if bfs["path_length"] != astar["path_length"]:
                recs.append("Warning: BFS and A* path lengths differ; investigate the implementation.")
        if "dfs" in found and found:
            shortest = min(found[n]["path_length"] for n in found)
            dfs = found["dfs"]
            if dfs["path_length"] > shortest:
                recs.append(
                    f"DFS returned a path of length {dfs['path_length']}, longer than the optimal "
                    f"{shortest}; use BFS or A* when the shortest path matters."
                )
            else:
                recs.append("DFS found an optimal path here, but it is not guaranteed in general.")
            recs.append("DFS uses low memory and suits single-path scenarios where any solution is acceptable.")
        failed = [n for n, s in ok.items() if not s["found_solution"]]
        if failed:
            recs.append("Algorithms that did not find a path: " + ", ".join(failed) + ".")
        return recs

    def evaluate_complexity(
        self,
        maze_matrix: Any,
        start_point: Any = None,
        end_point: Any = None,
    ) -> Dict[str, Any]:
        """Evaluate maze complexity.

        If start/end are omitted, the first and last open cells (row-major) are used.

        Score (0-100) is a weighted heuristic:
          40% normalized path length (path / open cells, scaled by 4),
          30% normalized branch points (cells with >= 3 open neighbours, scaled by 4),
          30% normalized dead ends (cells with 1 open neighbour, scaled by 5).

        Difficulty: < 30 Easy, < 50 Medium, < 70 Hard, otherwise Expert.
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": None,
            "difficulty": None,
            "statistics": {},
        }
        validation = MazeValidator().validate(maze_matrix, require_connected=False)
        if not validation["valid"]:
            report["error"] = validation["message"]
            return report

        passable = maze_matrix == 0
        open_cells = int(np.count_nonzero(passable))
        if start_point is None or end_point is None:
            coords = np.argwhere(passable)
            start = tuple(int(x) for x in coords[0])
            end = tuple(int(x) for x in coords[-1])
        else:
            try:
                start = to_point(start_point, "start_point")
                end = to_point(end_point, "end_point")
            except (TypeError, ValueError) as exc:
                report["error"] = str(exc)
                return report

        solved = solve_bfs(maze_matrix, start, end)
        if not solved["found_solution"]:
            report["error"] = solved["error"] or "end point is unreachable from start point"
            return report
        path_length = solved["path_length"]

        padded = np.pad(passable.astype(np.int32), 1)
        neighbor_count = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_points = int(np.count_nonzero(passable & (neighbor_count >= 3)))
        dead_ends = int(np.count_nonzero(passable & (neighbor_count == 1)))

        denom = max(1, open_cells)
        path_term = min(1.0, 4.0 * path_length / denom)
        branch_term = min(1.0, 4.0 * branch_points / denom)
        dead_term = min(1.0, 5.0 * dead_ends / denom)
        score = round(100.0 * (0.4 * path_term + 0.3 * branch_term + 0.3 * dead_term), 2)

        if score < 30:
            difficulty = "Easy"
        elif score < 50:
            difficulty = "Medium"
        elif score < 70:
            difficulty = "Hard"
        else:
            difficulty = "Expert"

        report.update(
            {
                "success": True,
                "complexity_score": score,
                "difficulty": difficulty,
                "statistics": {
                    "path_length": path_length,
                    "branch_points": branch_points,
                    "dead_ends": dead_ends,
                    "open_cells": open_cells,
                    "total_cells": int(maze_matrix.size),
                    "start_point": [start[0], start[1]],
                    "end_point": [end[0], end[1]],
                },
            }
        )
        return report

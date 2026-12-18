"""Performance comparison and maze complexity evaluation."""

import statistics
import time
import tracemalloc
from typing import Any, Dict, List, Optional

import numpy as np

from config import DEFAULT_ITERATIONS, PATH, SUPPORTED_SOLVERS
from path_finder import PathFinder
from utils.grid import (bfs_distances, check_matrix, normalize_point, open_neighbors)


class PerformanceAnalyzer:
    """Benchmarks pathfinding algorithms and scores maze complexity."""

    SPACE_NOTATION = {
        "dfs": "O(V) explicit stack plus visited/parent maps",
        "bfs": "O(V) queue plus visited/parent maps",
        "astar": "O(V) priority heap plus g-score/closed maps",
    }

    def __init__(self) -> None:
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix: Any, start_point: Any, end_point: Any,
                           algorithms: Optional[List[str]] = None,
                           iterations: int = DEFAULT_ITERATIONS) -> Dict[str, Any]:
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "iterations": 0,
            "algorithms": {},
            "time_comparison": {},
            "explored_comparison": {},
            "path_length_comparison": {},
            "space_comparison": {},
            "recommendations": [],
        }
        try:
            error = check_matrix(maze_matrix)
            if error:
                raise ValueError(error)
            if algorithms is None:
                algorithms = list(SUPPORTED_SOLVERS)
            if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
                raise ValueError("algorithms must be a list of algorithm names")
            names: List[str] = []
            for algo in algorithms:
                key = str(algo).strip().lower()
                if key not in SUPPORTED_SOLVERS:
                    raise ValueError(f"unsupported algorithm '{algo}'; choose from {list(SUPPORTED_SOLVERS)}")
                if key not in names:
                    names.append(key)
            if not names:
                raise ValueError("at least one algorithm is required")
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
                raise ValueError(f"iterations must be a positive integer, got {iterations!r}")
            start = normalize_point(start_point, maze_matrix.shape, "start_point")
            end = normalize_point(end_point, maze_matrix.shape, "end_point")

            for name in names:
                report["algorithms"][name] = self._benchmark(name, maze_matrix, start, end, int(iterations))
            report["iterations"] = int(iterations)
            self._compare(report)
            report["success"] = True
        except (ValueError, TypeError) as exc:
            report["error"] = str(exc)
        return report

    def evaluate_complexity(self, maze_matrix: Any) -> Dict[str, Any]:
        """Score maze complexity from its longest path, branch points and dead ends.

        Path length is measured as the number of cells on the longest path
        (double BFS over the first open region).
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty_level": None,
            "statistics": {},
        }
        try:
            error = check_matrix(maze_matrix)
            if error:
                raise ValueError(error)
            maze = np.asarray(maze_matrix)
            open_list = [tuple(int(v) for v in p) for p in np.argwhere(maze == PATH)]
            if not open_list:
                raise ValueError("maze contains no open paths")

            first_dist = bfs_distances(maze, open_list[0])
            far_a = max(first_dist.items(), key=lambda kv: (kv[1], kv[0]))[0]
            far_dist = bfs_distances(maze, far_a)
            far_b = max(far_dist.items(), key=lambda kv: (kv[1], kv[0]))[0]
            path_cells = far_dist[far_b] + 1

            branch_points = 0
            dead_ends = 0
            for r, c in open_list:
                degree = sum(1 for _ in open_neighbors(maze, r, c))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            score = float(path_cells + 0.5 * (branch_points + dead_ends))
            if score < 60:
                level = "easy"
            elif score < 150:
                level = "medium"
            elif score < 300:
                level = "hard"
            else:
                level = "expert"

            result.update({
                "success": True,
                "complexity_score": round(score, 2),
                "difficulty_level": level,
                "statistics": {
                    "path_length": path_cells,
                    "branch_points": branch_points,
                    "dead_ends": dead_ends,
                    "open_cells": len(open_list),
                    "rows": int(maze.shape[0]),
                    "cols": int(maze.shape[1]),
                },
            })
        except (ValueError, TypeError) as exc:
            result["error"] = str(exc)
        return result

    def _benchmark(self, name: str, maze: np.ndarray, start: List[int], end: List[int],
                   iterations: int) -> Dict[str, Any]:
        times: List[float] = []
        explored: List[int] = []
        found_flags: List[bool] = []
        length = 0
        for _ in range(iterations):
            res = self._finder.solve(name, maze, start, end)
            if res["error"]:
                raise ValueError(res["error"])
            times.append(res["search_time"])
            explored.append(res["explored_nodes_count"])
            found_flags.append(res["found_solution"])
            length = res["path_length"]
        found = all(found_flags)
        return {
            "found_solution": found,
            "mean_time": statistics.fmean(times),
            "min_time": min(times),
            "max_time": max(times),
            "std_time": statistics.pstdev(times) if len(times) > 1 else 0.0,
            "mean_explored": statistics.fmean(explored),
            "path_length": length if found else 0,
            "peak_memory_bytes": self._peak_memory(name, maze, start, end),
            "space_complexity": self.SPACE_NOTATION[name],
        }

    def _peak_memory(self, name: str, maze: np.ndarray, start: List[int], end: List[int]) -> Optional[int]:
        if tracemalloc.is_tracing():
            return None
        tracemalloc.start()
        peak = 0
        try:
            self._finder.solve(name, maze, start, end)
        finally:
            _, peak = tracemalloc.get_traced_memory()
            tracemalloc.stop()
        return int(peak)

    def _compare(self, report: Dict[str, Any]) -> None:
        algos = report["algorithms"]
        for name, stats in algos.items():
            report["time_comparison"][name] = stats["mean_time"]
            report["explored_comparison"][name] = stats["mean_explored"]
            report["path_length_comparison"][name] = stats["path_length"]
            report["space_comparison"][name] = stats["peak_memory_bytes"]
        report["recommendations"] = self._recommend(algos)

    def _recommend(self, algos: Dict[str, Dict[str, Any]]) -> List[str]:
        recs: List[str] = []
        found = {n: s for n, s in algos.items() if s["found_solution"]}
        if not found:
            return ["No algorithm found a path between start and end; check maze connectivity with MazeValidator."]

        fastest = min(found, key=lambda n: found[n]["mean_time"])
        recs.append(f"Fastest on this maze: {fastest} "
                    f"({found[fastest]['mean_time'] * 1000:.3f} ms mean).")

        shortest = min(s["path_length"] for s in found.values())
        if "dfs" in found and found["dfs"]["path_length"] > shortest:
            recs.append(f"DFS returned a path of length {found['dfs']['path_length']} versus the shortest "
                        f"{shortest}; use BFS or A* when the shortest path is required. DFS suits finding "
                        f"any single path with low memory use.")

        if "bfs" in found and "astar" in found:
            bfs_s, astar_s = found["bfs"], found["astar"]
            if bfs_s["path_length"] == astar_s["path_length"]:
                recs.append("BFS and A* returned paths of identical length, confirming both found an optimal path.")
            if bfs_s["mean_explored"] > 0:
                ratio = astar_s["mean_explored"] / bfs_s["mean_explored"]
                if ratio < 0.8:
                    recs.append(f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; prefer A* for "
                                f"large or complex mazes.")
                else:
                    recs.append(f"A* explored {ratio * 100:.1f}% of the nodes BFS explored on this maze; "
                                f"BFS is competitive for small or open mazes, while A* scales better on "
                                f"complex ones.")

        if "bfs" in found:
            recs.append("BFS guarantees the shortest path in unweighted mazes and suits multi-path mazes.")
        if "astar" in found:
            recs.append("A* guarantees an optimal path with a Manhattan heuristic and suits complex mazes.")

        memory = {n: s["peak_memory_bytes"] for n, s in found.items() if s["peak_memory_bytes"] is not None}
        if memory:
            lowest = min(memory, key=lambda n: memory[n])
            recs.append(f"{lowest} used the least peak memory ({memory[lowest]} bytes).")
        return recs

"""Algorithm benchmarking and maze complexity evaluation."""

import numbers
import tracemalloc
from typing import Any, Dict, List, Optional, Sequence

from algorithms.common import (
    bfs_distances,
    normalize_algorithm,
    open_neighbors,
    prepare_maze,
    prepare_solver_input,
)
from config import (
    COMPLEXITY_HIGH_THRESHOLD,
    COMPLEXITY_MEDIUM_THRESHOLD,
    DEFAULT_ITERATIONS,
    PATH_VALUE,
    SOLVER_ALGORITHMS,
)
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    SPACE_COMPLEXITY: Dict[str, Dict[str, str]] = {
        "dfs": {
            "time": "O(V + E)",
            "space": "O(V) for visited set and stack (worst case); low in practice",
        },
        "bfs": {
            "time": "O(V + E)",
            "space": "O(V) for visited set and queue (frontier can be wide)",
        },
        "astar": {
            "time": "O(E log V) with a consistent heuristic",
            "space": "O(V) for open heap, g-scores and parents",
        },
    }

    def __init__(self, path_finder: Optional[PathFinder] = None):
        """Create an analyzer that uses the given (or a default) PathFinder."""
        self._finder = path_finder or PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms, iterations) -> Dict[str, Any]:
        """Benchmark several algorithms on one maze.

        Args:
            maze_matrix: 2D maze matrix (0 = path, 1 = wall).
            start_point: [row, column] start.
            end_point: [row, column] end.
            algorithms: list of algorithm names, e.g. ["dfs", "bfs", "astar"].
            iterations: number of timed runs per algorithm.

        Returns:
            dict containing success, error, time_performance, explored_nodes,
            path_length, space_complexity, peak_memory_bytes, results,
            recommended_algorithm and recommendations (list of str).
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "time_performance": {},
            "explored_nodes": {},
            "path_length": {},
            "space_complexity": {},
            "peak_memory_bytes": {},
            "results": {},
            "recommended_algorithm": None,
            "recommendations": [],
        }
        try:
            maze, start, end = prepare_solver_input(maze_matrix, start_point, end_point)
            names = self._normalize_algorithms(algorithms)
            runs = self._validate_iterations(iterations)

            results: Dict[str, Dict[str, Any]] = {}
            for name in names:
                results[name] = self._benchmark(name, maze, start, end, runs)
        except (TypeError, ValueError, RuntimeError) as exc:
            report["error"] = str(exc)
            return report

        for name, stats in results.items():
            report["time_performance"][name] = {
                "avg_search_time": stats["avg_search_time"],
                "min_search_time": stats["min_search_time"],
                "max_search_time": stats["max_search_time"],
            }
            report["explored_nodes"][name] = stats["avg_explored_nodes"]
            report["path_length"][name] = stats["path_length"]
            report["space_complexity"][name] = dict(self.SPACE_COMPLEXITY[name])
            report["peak_memory_bytes"][name] = stats["peak_memory_bytes"]

        report["results"] = results
        recommended, recommendations = self._build_recommendations(results, maze.size)
        report["recommended_algorithm"] = recommended
        report["recommendations"] = recommendations
        report["success"] = True
        return report

    def evaluate_complexity(self, maze_matrix) -> Dict[str, Any]:
        """Evaluate the complexity of a maze.

        The start is the first open cell in row-major order and the end is the
        open cell farthest from it. The complexity score is
        100 * path_length / total_cells, so smaller, relatively more direct
        mazes score higher. Branch points (>= 3 open neighbours) and dead ends
        (exactly 1 open neighbour) are reported as statistics only.

        Returns:
            dict with success, error, complexity_score, difficulty and statistics
            (path_length, branch_points, dead_ends, total_cells, open_cells, ...).
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "difficulty": None,
            "statistics": {},
        }
        try:
            maze = prepare_maze(maze_matrix)
            rows, cols = maze.shape
            open_cells = [
                (row, col)
                for row in range(rows)
                for col in range(cols)
                if maze[row, col] == PATH_VALUE
            ]
            if not open_cells:
                raise ValueError("maze contains no path cells")

            start = open_cells[0]
            dist = bfs_distances(maze, start)
            end = list(dist.keys())[-1]
            path_length = dist[end] + 1

            branch_points = 0
            dead_ends = 0
            for cell in open_cells:
                degree = sum(1 for _ in open_neighbors(maze, cell))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            total_cells = rows * cols
            score = round(100.0 * path_length / total_cells, 2)
            difficulty = self._difficulty_level(score)
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
            return result

        result.update({
            "success": True,
            "complexity_score": score,
            "difficulty": difficulty,
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "total_cells": total_cells,
                "open_cells": len(open_cells),
                "reachable_cells": len(dist),
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "shape": [rows, cols],
            },
        })
        return result

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _normalize_algorithms(algorithms) -> List[str]:
        """Normalize and de-duplicate the requested algorithm names."""
        if isinstance(algorithms, str) or not isinstance(algorithms, Sequence):
            raise TypeError("algorithms must be a list of algorithm names")
        if len(algorithms) == 0:
            raise ValueError("algorithms list must not be empty")
        names: List[str] = []
        for item in algorithms:
            name = normalize_algorithm(item, SOLVER_ALGORITHMS)
            if name not in names:
                names.append(name)
        return names

    @staticmethod
    def _validate_iterations(iterations) -> int:
        """Ensure the number of iterations is a positive integer."""
        if iterations is None:
            return DEFAULT_ITERATIONS
        if isinstance(iterations, bool) or not isinstance(iterations, numbers.Integral):
            raise TypeError("iterations must be a positive integer")
        if iterations <= 0:
            raise ValueError(f"iterations must be positive, got {iterations}")
        return int(iterations)

    def _benchmark(self, name, maze, start, end, runs: int) -> Dict[str, Any]:
        """Run one algorithm several times and collect statistics."""
        times: List[float] = []
        explored: List[int] = []
        last: Dict[str, Any] = {}
        for _ in range(runs):
            last = self._finder.solve(name, maze, start, end)
            if last.get("error"):
                raise ValueError(f"{name} failed: {last['error']}")
            times.append(last["search_time"])
            explored.append(last["explored_nodes_count"])

        peak_memory: Optional[int] = None
        if not tracemalloc.is_tracing():
            tracemalloc.start()
            try:
                self._finder.solve(name, maze, start, end)
                _, peak_memory = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()

        return {
            "found_solution": bool(last["found_solution"]),
            "avg_search_time": sum(times) / len(times),
            "min_search_time": min(times),
            "max_search_time": max(times),
            "avg_explored_nodes": sum(explored) / len(explored),
            "path_length": int(last["path_length"]),
            "peak_memory_bytes": peak_memory,
            "iterations": runs,
        }

    @staticmethod
    def _build_recommendations(results: Dict[str, Dict[str, Any]], maze_cells: int):
        """Derive algorithm recommendations from the measured performance data."""
        recommendations: List[str] = []
        found = {name: s for name, s in results.items() if s["found_solution"]}
        if not found:
            recommendations.append(
                "No algorithm found a path; verify that the start and end points are open "
                "and connected in the maze."
            )
            return None, recommendations

        min_length = min(s["path_length"] for s in found.values())
        optimal = [name for name, s in found.items() if s["path_length"] == min_length]
        recommended = min(optimal, key=lambda n: found[n]["avg_search_time"])

        fastest = min(found, key=lambda n: found[n]["avg_search_time"])
        recommendations.append(
            f"{fastest.upper()} had the lowest average search time "
            f"({found[fastest]['avg_search_time']:.6f} s) on this maze."
        )

        recommendations.append(
            f"Shortest path length is {min_length} cells, found by: "
            f"{', '.join(n.upper() for n in optimal)}. BFS guarantees the shortest path and is "
            f"suitable for multi-path mazes where optimality matters."
        )

        if "bfs" in found and "astar" in found:
            bfs_explored = found["bfs"]["avg_explored_nodes"]
            astar_explored = found["astar"]["avg_explored_nodes"]
            if bfs_explored > 0 and astar_explored < bfs_explored:
                saving = (1 - astar_explored / bfs_explored) * 100
                recommendations.append(
                    f"A* explored {saving:.1f}% fewer nodes than BFS while keeping the optimal "
                    f"path; A* is recommended for larger or more complex mazes."
                )
            else:
                recommendations.append(
                    "A* did not reduce explored nodes compared with BFS on this maze; for small "
                    "or simple mazes BFS or DFS may be sufficient."
                )

        if "dfs" in found:
            dfs_length = found["dfs"]["path_length"]
            if dfs_length > min_length:
                excess = (dfs_length / min_length - 1) * 100
                recommendations.append(
                    f"DFS path is {excess:.1f}% longer than the optimal path; DFS suits single-path "
                    f"scenarios where optimality is not required."
                )
            else:
                recommendations.append(
                    "DFS found an optimal-length path on this maze, but this is not guaranteed in general."
                )
            peaks = {n: s["peak_memory_bytes"] for n, s in found.items() if s["peak_memory_bytes"]}
            if "dfs" in peaks and peaks["dfs"] == min(peaks.values()):
                recommendations.append(
                    "DFS used the least peak memory, which makes it suitable for memory-constrained use."
                )

        if maze_cells >= 2500 and "astar" in found and "bfs" not in found:
            recommendations.append(
                "For large mazes prefer A* over DFS when a short path is needed."
            )

        recommendations.append(
            f"Recommended algorithm for this maze: {recommended.upper()}."
        )
        return recommended, recommendations

    @staticmethod
    def _difficulty_level(score: float) -> str:
        """Map a complexity score onto a qualitative level."""
        if score >= COMPLEXITY_HIGH_THRESHOLD:
            return "High"
        if score >= COMPLEXITY_MEDIUM_THRESHOLD:
            return "Medium"
        return "Low"

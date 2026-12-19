"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

import statistics
import tracemalloc

import numpy as np

from algorithms.astar_solver import AStarSolver
from algorithms.bfs_solver import BFSSolver
from algorithms.common import ensure_maze, is_plain_int, to_coord
from algorithms.dfs_solver import DFSSolver

SOLVER_CLASSES = {"dfs": DFSSolver, "bfs": BFSSolver, "astar": AStarSolver}
TIME_COMPLEXITY = {
    "dfs": "O(V + E)",
    "bfs": "O(V + E)",
    "astar": "O(E log V) with Manhattan heuristic",
}
SPACE_COMPLEXITY = {
    "dfs": "O(V): visited map plus stack",
    "bfs": "O(V): visited map plus queue",
    "astar": "O(V): g-score map, closed map and open heap",
}


class PerformanceAnalyzer:
    """Runs the pathfinding algorithms repeatedly and builds a comparison report."""

    def __init__(self, iterations: int = 3) -> None:
        self.iterations = iterations

    @staticmethod
    def _failure(message: str) -> dict:
        return {
            "success": False,
            "error": message,
            "time_statistics": {},
            "nodes_explored_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
        }

    @staticmethod
    def _normalize_algorithms(algorithms) -> list[str]:
        if algorithms is None:
            algorithms = ["dfs", "bfs", "astar"]
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        try:
            items = list(algorithms)
        except TypeError as exc:
            raise ValueError("algorithms must be a list of algorithm names") from exc
        if not items:
            raise ValueError("at least one algorithm must be specified")
        normalized: list[str] = []
        for item in items:
            if not isinstance(item, str) or item.strip().lower() not in SOLVER_CLASSES:
                raise ValueError(
                    f"unsupported algorithm {item!r}; choose from 'dfs', 'bfs', 'astar'"
                )
            key = item.strip().lower()
            if key not in normalized:
                normalized.append(key)
        return normalized

    @staticmethod
    def _peak_memory(solver_cls, arr, start, end) -> int:
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        tracemalloc.reset_peak()
        try:
            solver_cls().solve(arr, start, end)
            _current, peak = tracemalloc.get_traced_memory()
        finally:
            if not was_tracing:
                tracemalloc.stop()
        return int(peak)

    def compare_algorithms(
        self, maze_matrix, start_point, end_point, algorithms=None, iterations=None
    ) -> dict:
        """Compare algorithms on one maze.

        Returns time_statistics, nodes_explored_comparison, path_length_comparison,
        space_complexity and recommendations (list[str]) plus success/error keys.
        """
        try:
            arr = ensure_maze(maze_matrix)
            start = to_coord(start_point, "start_point")
            end = to_coord(end_point, "end_point")
            algos = self._normalize_algorithms(algorithms)
            runs = self.iterations if iterations is None else iterations
            if not is_plain_int(runs) or runs < 1:
                raise ValueError(f"iterations must be a positive integer, got {runs!r}")

            time_stats: dict = {}
            nodes_cmp: dict = {}
            length_cmp: dict = {}
            space: dict = {}
            found_map: dict = {}
            length_map: dict = {}
            nodes_map: dict = {}
            time_mean: dict = {}

            for algo in algos:
                solver_cls = SOLVER_CLASSES[algo]
                times, nodes, lengths = [], [], []
                found = False
                for _ in range(int(runs)):
                    res = solver_cls().solve(arr, start, end)
                    times.append(res.search_time)
                    nodes.append(res.nodes_explored)
                    lengths.append(res.path_length)
                    found = res.found

                time_stats[algo] = {
                    "mean": float(statistics.mean(times)),
                    "median": float(statistics.median(times)),
                    "min": float(min(times)),
                    "max": float(max(times)),
                    "stdev": float(statistics.stdev(times)) if len(times) > 1 else 0.0,
                    "unit": "seconds",
                }
                nodes_cmp[algo] = {
                    "mean": float(statistics.mean(nodes)),
                    "min": int(min(nodes)),
                    "max": int(max(nodes)),
                }
                length_cmp[algo] = {"path_length": int(lengths[-1]), "found": bool(found)}
                space[algo] = {
                    "time_complexity": TIME_COMPLEXITY[algo],
                    "space_complexity": SPACE_COMPLEXITY[algo],
                    "peak_memory_bytes": self._peak_memory(solver_cls, arr, start, end),
                }
                found_map[algo] = found
                length_map[algo] = int(lengths[-1])
                nodes_map[algo] = float(statistics.mean(nodes))
                time_mean[algo] = time_stats[algo]["mean"]

            recs = self._recommendations(algos, found_map, length_map, nodes_map, time_mean)
            return {
                "success": True,
                "error": None,
                "iterations": int(runs),
                "time_statistics": time_stats,
                "nodes_explored_comparison": nodes_cmp,
                "path_length_comparison": length_cmp,
                "space_complexity": space,
                "recommendations": recs,
            }
        except ValueError as exc:
            return self._failure(str(exc))
        except Exception as exc:
            return self._failure(f"Unexpected performance analysis error: {exc}")

    @staticmethod
    def _recommendations(algos, found_map, length_map, nodes_map, time_mean) -> list[str]:
        recs: list[str] = []
        found = [a for a in algos if found_map[a]]
        if not found:
            return [
                "No algorithm found a path between the given start and end points; "
                "verify that the maze is connected."
            ]
        shortest = min(length_map[a] for a in found)
        optimal = [a for a in found if length_map[a] == shortest]
        recs.append(f"Shortest path length observed: {shortest} cells.")

        if "dfs" in found and length_map["dfs"] > shortest:
            recs.append(
                f"DFS does not guarantee the shortest path (length {length_map['dfs']} "
                f"vs shortest {shortest}); use it only when any valid route is acceptable "
                "and memory is constrained."
            )
        if "bfs" in found:
            recs.append(
                "BFS guarantees the shortest path and suits multi-path mazes; prefer it "
                "when optimality is required and the maze is moderately sized."
            )
        if "astar" in found and "bfs" in found:
            astar_nodes, bfs_nodes = nodes_map["astar"], nodes_map["bfs"]
            if astar_nodes < bfs_nodes and bfs_nodes > 0:
                reduction = (1.0 - astar_nodes / bfs_nodes) * 100.0
                recs.append(
                    f"A* explored {reduction:.1f}% fewer nodes than BFS while returning a "
                    "path of the same optimal length; prefer A* for larger or more complex "
                    "mazes where search effort matters."
                )
            else:
                recs.append(
                    "A* did not reduce the explored nodes compared with BFS in this maze; "
                    "for small or simple mazes the heuristic overhead gives little benefit."
                )

        fastest = min(found, key=lambda a: time_mean[a])
        recs.append(
            f"Fastest average search time: {fastest.upper()} "
            f"({time_mean[fastest] * 1000:.3f} ms)."
        )
        fewest = min(found, key=lambda a: nodes_map[a])
        recs.append(
            f"Fewest nodes explored: {fewest.upper()} ({nodes_map[fewest]:.1f} nodes)."
        )
        if fastest in optimal:
            recs.append(
                f"{fastest.upper()} is both the fastest and an optimal solver in this run; "
                "it is the best choice for this maze."
            )
        else:
            recs.append(
                f"{fastest.upper()} is fastest but does not return a shortest path; choose "
                "BFS or A* when the shortest route is required."
            )
        return recs


class ComplexityEvaluator:
    """Scores maze complexity from branch points, dead ends and solution path length."""

    def __init__(self, maze_matrix=None) -> None:
        self.maze_matrix = maze_matrix

    @staticmethod
    def _degrees(open_mask: np.ndarray) -> np.ndarray:
        padded = np.pad(open_mask.astype(np.int32), 1)
        return (
            padded[:-2, 1:-1]
            + padded[2:, 1:-1]
            + padded[1:-1, :-2]
            + padded[1:-1, 2:]
        )

    @staticmethod
    def _difficulty(score: float) -> str:
        if score < 35.0:
            return "easy"
        if score < 65.0:
            return "medium"
        return "hard"

    def evaluate(self, maze_matrix=None, start_point=None, end_point=None) -> dict:
        """Return complexity_score, path_length, branch_points, dead_ends and difficulty_level.

        Branch points are open cells with 3 or more open neighbours; dead ends have
        exactly one. The path runs from start (default: first open cell) to end
        (default: last open cell). The score is in [0, 100].
        """
        try:
            source = maze_matrix if maze_matrix is not None else self.maze_matrix
            arr = ensure_maze(source)
            open_mask = arr == 0
            open_cells = int(np.count_nonzero(open_mask))
            if open_cells == 0:
                raise ValueError("maze has no open path cells")

            degree = self._degrees(open_mask)
            branch_points = int(np.count_nonzero(open_mask & (degree >= 3)))
            dead_ends = int(np.count_nonzero(open_mask & (degree == 1)))

            coords = np.argwhere(open_mask)
            if start_point is None:
                start = (int(coords[0][0]), int(coords[0][1]))
            else:
                start = to_coord(start_point, "start_point")
            if end_point is None:
                end = (int(coords[-1][0]), int(coords[-1][1]))
            else:
                end = to_coord(end_point, "end_point")

            result = BFSSolver().solve(arr, list(start), list(end))
            path_length = int(result.path_length)

            junction_ratio = (branch_points + dead_ends) / open_cells
            path_fraction = path_length / open_cells
            score = 100.0 * (
                0.4 * min(1.0, 4.0 * junction_ratio) + 0.6 * min(1.0, 2.0 * path_fraction)
            )
            score = round(float(score), 2)
            return {
                "success": True,
                "error": None,
                "complexity_score": score,
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "difficulty_level": self._difficulty(score),
                "open_cells": open_cells,
                "start_point": list(start),
                "end_point": list(end),
            }
        except ValueError as exc:
            return self._failure(str(exc))
        except Exception as exc:
            return self._failure(f"Unexpected complexity evaluation error: {exc}")

    @staticmethod
    def _failure(message: str) -> dict:
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "difficulty_level": None,
            "open_cells": 0,
            "start_point": None,
            "end_point": None,
        }

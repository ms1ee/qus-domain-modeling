"""Algorithm performance comparison and maze complexity evaluation."""
from __future__ import annotations

import statistics
import tracemalloc
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.common import (
    PATH_VALUE,
    bfs_distances,
    check_point_on_path,
    normalize_point,
    open_neighbors,
)
from config import (
    DEFAULT_ITERATIONS,
    DIFFICULTY_EXPERT_LABEL,
    DIFFICULTY_THRESHOLDS,
    SOLVER_ALGORITHMS,
)
from maze_validator import MazeValidator
from path_finder import PathFinder, normalize_solver_name


class PerformanceAnalyzer:
    """Compare pathfinding algorithms on the same maze."""

    def __init__(self, finder: Optional[PathFinder] = None) -> None:
        self.finder = finder or PathFinder()
        self.algorithms: List[str] = []
        self.iterations: int = DEFAULT_ITERATIONS

    @staticmethod
    def _normalize_algorithms(algorithms: Any) -> List[str]:
        if algorithms is None:
            algorithms = list(SOLVER_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        result: List[str] = []
        for name in algorithms:
            key = normalize_solver_name(name)
            if key not in result:
                result.append(key)
        return result

    @staticmethod
    def _normalize_iterations(iterations: Any) -> int:
        if iterations is None:
            return DEFAULT_ITERATIONS
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError("iterations must be an integer")
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        return int(iterations)

    def _peak_memory(self, algorithm: str, maze, start, end) -> Optional[int]:
        """Peak traced memory (bytes) for one solver run, or None if tracing is active."""
        if tracemalloc.is_tracing():
            return None
        tracemalloc.start()
        try:
            self.finder.solve(algorithm, maze, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            tracemalloc.stop()
        return int(peak)

    def compare_algorithms(
        self,
        maze_matrix,
        start_point,
        end_point,
        algorithms=None,
        iterations=None,
    ) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: uint8 maze.
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: list of "dfs", "bfs", "astar" (default: all).
            iterations: number of timed runs per algorithm (default 5).

        Returns:
            dict with keys: success, error, time_statistics,
            explored_node_comparison, path_length_comparison,
            space_complexity, recommendations (list[str]).
        """
        report: Dict[str, Any] = {
            "success": False,
            "error": None,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
        }
        try:
            errors = MazeValidator().check_format(maze_matrix)
            if errors:
                raise ValueError("; ".join(errors))
            maze = maze_matrix
            start = check_point_on_path(maze, start_point, "start_point")
            end = check_point_on_path(maze, end_point, "end_point")
            algs = self._normalize_algorithms(algorithms)
            runs = self._normalize_iterations(iterations)
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            return report

        self.algorithms = algs
        self.iterations = runs
        rows, cols = maze.shape
        lengths: Dict[str, Dict[str, Any]] = {}
        explored_mean: Dict[str, float] = {}

        for alg in algs:
            times: List[float] = []
            explored: List[int] = []
            last = None
            for _ in range(runs):
                out = self.finder.solve(alg, maze, start, end)
                if out["error"]:
                    report["error"] = out["error"]
                    return report
                times.append(out["search_time"])
                explored.append(out["explored_nodes_count"])
                last = out
            report["time_statistics"][alg] = {
                "mean": float(statistics.mean(times)),
                "min": float(min(times)),
                "max": float(max(times)),
                "std": float(statistics.pstdev(times)),
                "iterations": runs,
            }
            explored_mean[alg] = float(statistics.mean(explored))
            report["explored_node_comparison"][alg] = {
                "mean": explored_mean[alg],
                "min": int(min(explored)),
                "max": int(max(explored)),
            }
            lengths[alg] = {
                "path_length": int(last["path_length"]),
                "found": bool(last["found_solution"]),
                "extra_steps_vs_shortest": None,
            }
            report["space_complexity"][alg] = {
                "peak_memory_bytes": self._peak_memory(alg, maze, start, end),
                "visited_matrix_bytes": int(rows * cols),
            }

        found_lengths = [v["path_length"] for v in lengths.values() if v["found"]]
        shortest = min(found_lengths) if found_lengths else None
        for alg, entry in lengths.items():
            if entry["found"] and shortest is not None:
                entry["extra_steps_vs_shortest"] = entry["path_length"] - shortest
        report["path_length_comparison"] = lengths
        report["recommendations"] = self._recommend(
            algs, lengths, report["time_statistics"], explored_mean, report["space_complexity"]
        )
        report["success"] = True
        return report

    @staticmethod
    def _recommend(
        algs: List[str],
        lengths: Dict[str, Dict[str, Any]],
        time_stats: Dict[str, Dict[str, Any]],
        explored_mean: Dict[str, float],
        space: Dict[str, Dict[str, Any]],
    ) -> List[str]:
        recs: List[str] = []
        found = [a for a in algs if lengths[a]["found"]]
        if not found:
            return ["No compared algorithm found a path; check that start and end are connected."]

        shortest = min(lengths[a]["path_length"] for a in found)
        fastest = min(found, key=lambda a: time_stats[a]["mean"])
        recs.append(
            f"Fastest average search time: {fastest.upper()} "
            f"({time_stats[fastest]['mean'] * 1000:.3f} ms)."
        )

        if "bfs" in found:
            recs.append(
                f"BFS guarantees the shortest path (length {lengths['bfs']['path_length']}); "
                "use it when the optimal path is required, especially in mazes with many "
                "alternative routes."
            )

        if "astar" in found:
            if "bfs" in found and explored_mean.get("bfs", 0) > 0:
                ratio = explored_mean["astar"] / explored_mean["bfs"]
                if ratio < 1:
                    recs.append(
                        f"A* explored {(1 - ratio) * 100:.1f}% fewer nodes than BFS while "
                        "returning a path of the same optimal length; recommended for large "
                        "or complex mazes."
                    )
                else:
                    recs.append(
                        f"In this maze A* explored {(ratio - 1) * 100:.1f}% more nodes than BFS; "
                        "for small or simple mazes BFS is equally suitable, while A* "
                        "generally scales better on large complex mazes."
                    )
            else:
                recs.append(
                    "A* returns an optimal path with heuristic guidance; recommended for "
                    "complex mazes."
                )

        if "dfs" in found:
            dfs_len = lengths["dfs"]["path_length"]
            if dfs_len > shortest:
                pct = (dfs_len - shortest) / shortest * 100
                recs.append(
                    f"DFS path is {dfs_len - shortest} steps longer ({pct:.1f}%) than the "
                    "shortest path; use DFS only when any valid path suffices or memory is "
                    "constrained."
                )
            else:
                recs.append(
                    "DFS found a shortest path in this maze, but this is not guaranteed for "
                    "other mazes; prefer BFS or A* when optimality matters."
                )
            peaks = {
                a: space[a]["peak_memory_bytes"]
                for a in found
                if space[a]["peak_memory_bytes"] is not None
            }
            if peaks and min(peaks, key=peaks.get) == "dfs":
                recs.append("DFS used the least peak memory among the compared algorithms.")

        missing = [a for a in algs if not lengths[a]["found"]]
        if missing:
            recs.append(f"No path found by: {', '.join(m.upper() for m in missing)}.")
        return recs


class MazeComplexityEvaluator:
    """Score the complexity of a maze from its structure."""

    def evaluate(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Evaluate a maze.

        The score combines the path length between the endpoints, the number of
        branch points (open cells with 3+ open neighbours) and dead ends (open
        cells with exactly one open neighbour), plus a small term for open area.

        Returns:
            dict with keys: success, error, complexity_score (float), path_length
            (int, cells on the path), branch_count, dead_end_count,
            open_cell_count, difficulty_level (str), size.
        """
        out: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_count": 0,
            "dead_end_count": 0,
            "open_cell_count": 0,
            "difficulty_level": None,
            "size": None,
        }
        try:
            errors = MazeValidator().check_format(maze_matrix)
            if errors:
                raise ValueError("; ".join(errors))
            maze = maze_matrix
            open_positions = [
                (int(r), int(c)) for r, c in np.argwhere(maze == PATH_VALUE)
            ]
            if not open_positions:
                raise ValueError("maze has no open path cells")

            if start_point is None:
                start = list(open_positions[0])
            else:
                start = check_point_on_path(maze, start_point, "start_point")
            dist, order = bfs_distances(maze, start)
            if end_point is None:
                end = list(order[-1])
            else:
                end = check_point_on_path(maze, end_point, "end_point")
                if tuple(end) not in dist:
                    raise ValueError(f"end point {end} is not reachable from start point {start}")
            path_length = dist[tuple(end)] + 1

            branch = 0
            dead_end = 0
            for r, c in open_positions:
                degree = len(open_neighbors(maze, r, c))
                if degree >= 3:
                    branch += 1
                elif degree == 1:
                    dead_end += 1

            score = (
                path_length
                + 0.5 * (branch + dead_end)
                + 0.05 * len(open_positions)
            )
            difficulty = DIFFICULTY_EXPERT_LABEL
            for threshold, label in DIFFICULTY_THRESHOLDS:
                if score < threshold:
                    difficulty = label
                    break

            out.update(
                success=True,
                complexity_score=round(float(score), 2),
                path_length=int(path_length),
                branch_count=int(branch),
                dead_end_count=int(dead_end),
                open_cell_count=len(open_positions),
                difficulty_level=difficulty,
                size=[int(maze.shape[0]), int(maze.shape[1])],
            )
        except (TypeError, ValueError) as exc:
            out["error"] = str(exc)
        return out

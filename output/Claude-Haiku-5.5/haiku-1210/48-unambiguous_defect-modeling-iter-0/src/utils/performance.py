"""Algorithm performance comparison and maze complexity evaluation."""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Sequence

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import OPEN, check_maze_matrix
from config import ALGORITHMS, COMPLEXITY_WEIGHTS, DEFAULT_ITERATIONS, DIFFICULTY_THRESHOLDS
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Run several pathfinding algorithms repeatedly and summarise their behaviour."""

    def __init__(self) -> None:
        self.iterations: int = DEFAULT_ITERATIONS
        self._finder = PathFinder()

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Optional[Sequence[str]] = None,
        iterations: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Compare algorithms on one maze.

        Returns dict with time_statistics, explored_node_comparison,
        path_length_comparison, found_solution, recommendations (list[str]),
        and error (None on success).
        """
        algs = list(ALGORITHMS) if algorithms is None else algorithms
        iters = self.iterations if iterations is None else iterations
        try:
            if isinstance(algs, str) or not isinstance(algs, (list, tuple)) or not algs:
                raise ValueError("algorithms must be a non-empty list of algorithm names")
            names: List[str] = []
            for alg in algs:
                if not isinstance(alg, str) or alg.lower() not in ALGORITHMS:
                    raise ValueError(
                        f"unsupported algorithm {alg!r}; supported: {', '.join(ALGORITHMS)}"
                    )
                if alg.lower() not in names:
                    names.append(alg.lower())
            if isinstance(iters, bool) or not isinstance(iters, (int, np.integer)) or iters < 1:
                raise ValueError("iterations must be a positive integer")
        except ValueError as exc:
            return self._error(str(exc))

        time_stats: Dict[str, Dict[str, float]] = {}
        explored: Dict[str, int] = {}
        lengths: Dict[str, int] = {}
        found: Dict[str, bool] = {}
        for name in names:
            samples: List[float] = []
            result: Dict[str, Any] = {}
            for _ in range(int(iters)):
                result = self._finder.solve(name, maze_matrix, start_point, end_point)
                if result["error"]:
                    return self._error(result["error"])
                samples.append(result["search_time"])
            arr = np.asarray(samples, dtype=float)
            time_stats[name] = {
                "mean": float(arr.mean()),
                "min": float(arr.min()),
                "max": float(arr.max()),
                "iterations": int(iters),
            }
            explored[name] = int(result["explored_nodes_count"])
            lengths[name] = int(result["path_length"])
            found[name] = bool(result["found_solution"])

        return {
            "error": None,
            "time_statistics": time_stats,
            "explored_node_comparison": explored,
            "path_length_comparison": lengths,
            "found_solution": found,
            "recommendations": self._recommend(names, found, lengths, time_stats, explored),
        }

    @staticmethod
    def _recommend(
        names: List[str],
        found: Dict[str, bool],
        lengths: Dict[str, int],
        time_stats: Dict[str, Dict[str, float]],
        explored: Dict[str, int],
    ) -> List[str]:
        recs: List[str] = []
        solved = [n for n in names if found[n]]
        if not solved:
            return ["No algorithm found a path between the start and end points; check maze connectivity."]

        best_len = min(lengths[n] for n in solved)
        optimal = [n for n in solved if lengths[n] == best_len]
        fastest = min(optimal, key=lambda n: time_stats[n]["mean"])
        recs.append(
            f"Recommended algorithm: {fastest.upper()} (optimal path length {best_len}, "
            f"mean search time {time_stats[fastest]['mean']:.6f}s)."
        )
        if "astar" in solved and "bfs" in solved and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            recs.append(f"A* explored {ratio:.0%} of the nodes explored by BFS.")
        if "dfs" in solved and lengths["dfs"] > best_len:
            recs.append(
                f"DFS path is {lengths['dfs'] - best_len} steps longer than optimal; "
                "use BFS or A* when the shortest path matters."
            )
        unsolved = [n for n in names if not found[n]]
        for name in unsolved:
            recs.append(f"{name.upper()} did not find a path.")
        return recs

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {
            "error": message,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "recommendations": [],
        }


class ComplexityEvaluator:
    """Score a maze's structural complexity."""

    def __init__(self, weights: Optional[Dict[str, float]] = None) -> None:
        self.scoring_weights: Dict[str, float] = dict(COMPLEXITY_WEIGHTS if weights is None else weights)

    def evaluate(self, maze_matrix: Any) -> Dict[str, Any]:
        """Return complexity_score, path_length, branch_point_count, dead_end_count,
        difficulty_level, plus supporting statistics and error (None on success).

        The start is the first open cell and the end is the last open cell
        in row-major order.
        """
        errors = check_maze_matrix(maze_matrix)
        if errors:
            return self._error("; ".join(errors))
        walls = np.asarray(maze_matrix).astype(np.uint8)
        open_mask = walls == OPEN
        open_coords = np.argwhere(open_mask)
        if open_coords.size == 0:
            return self._error("maze contains no open cells")

        start = (int(open_coords[0][0]), int(open_coords[0][1]))
        end = (int(open_coords[-1][0]), int(open_coords[-1][1]))
        path_result = BFSSolver().solve(walls, start, end)
        path_length = int(path_result["path_length"]) if path_result["found_solution"] else 0

        padded = np.pad(open_mask, 1, mode="constant", constant_values=False).astype(np.int32)
        neighbours = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_mask = open_mask & (neighbours >= 3)
        dead_mask = open_mask & (neighbours == 1)
        branch_count = int(branch_mask.sum())
        dead_count = int(dead_mask.sum())
        open_count = int(open_mask.sum())

        w = self.scoring_weights
        score = (
            w.get("size", 0.0) * open_count / 100.0
            + w.get("path", 0.0) * path_length / 10.0
            + w.get("branch", 0.0) * branch_count / 10.0
            + w.get("dead_end", 0.0) * dead_count / 10.0
        )
        if score < DIFFICULTY_THRESHOLDS["easy"]:
            difficulty = "Easy"
        elif score < DIFFICULTY_THRESHOLDS["medium"]:
            difficulty = "Medium"
        else:
            difficulty = "Hard"

        return {
            "error": None,
            "complexity_score": round(float(score), 2),
            "path_length": path_length,
            "branch_point_count": branch_count,
            "dead_end_count": dead_count,
            "difficulty_level": difficulty,
            "open_cell_count": open_count,
            "maze_shape": [int(walls.shape[0]), int(walls.shape[1])],
            "start_point": list(start),
            "end_point": list(end),
            "reachable": bool(path_result["found_solution"]),
        }

    @staticmethod
    def _error(message: str) -> Dict[str, Any]:
        return {
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_point_count": 0,
            "dead_end_count": 0,
            "difficulty_level": None,
        }

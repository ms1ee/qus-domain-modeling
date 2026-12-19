"""Performance analysis: algorithm comparison and maze complexity evaluation."""

from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.bfs_solver import BFSSolver
from maze_validator import MazeValidator, open_neighbors, parse_point
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")
DEFAULT_ITERATIONS = 5


class PerformanceAnalyzer:
    """Compares search algorithms and scores maze complexity."""

    def __init__(self, iterations: int = DEFAULT_ITERATIONS,
                 algorithms: Optional[List[str]] = None) -> None:
        self.iterations = iterations
        self.algorithms = list(algorithms) if algorithms else list(SUPPORTED_ALGORITHMS)
        self._finder = PathFinder()

    @staticmethod
    def _normalize_algorithms(algorithms: Any) -> List[str]:
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise TypeError("algorithms must be a non-empty list of algorithm names")
        result: List[str] = []
        for name in algorithms:
            if not isinstance(name, str):
                raise TypeError(f"algorithm names must be strings, got {name!r}")
            key = name.strip().lower()
            if key not in SUPPORTED_ALGORITHMS:
                raise ValueError(
                    f"unsupported algorithm {name!r}; supported: {', '.join(SUPPORTED_ALGORITHMS)}"
                )
            if key not in result:
                result.append(key)
        return result

    @staticmethod
    def _normalize_iterations(iterations: Any) -> int:
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            raise TypeError(f"iterations must be an integer, got {iterations!r}")
        if iterations < 1:
            raise ValueError(f"iterations must be at least 1, got {iterations}")
        return int(iterations)

    @staticmethod
    def _stats(values: List[float]) -> Dict[str, float]:
        arr = np.asarray(values, dtype=float)
        return {"mean": float(arr.mean()), "min": float(arr.min()), "max": float(arr.max())}

    @staticmethod
    def _comparison_failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "algorithms": [],
            "iterations": 0,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "recommendations": [],
            "recommendation": "",
        }

    def compare_algorithms(self, maze_matrix: Any, start_point: Any, end_point: Any,
                           algorithms: Optional[List[str]] = None,
                           iterations: Optional[int] = None) -> Dict[str, Any]:
        """Run each algorithm several times and build a comparison report."""
        try:
            algo_list = self._normalize_algorithms(
                self.algorithms if algorithms is None else algorithms)
            iter_count = self._normalize_iterations(
                self.iterations if iterations is None else iterations)
        except (TypeError, ValueError) as exc:
            return self._comparison_failure(str(exc))

        maze, errors = MazeValidator().check_matrix(maze_matrix)
        if errors:
            return self._comparison_failure("invalid maze matrix: " + "; ".join(errors))
        try:
            start = parse_point(start_point, "start_point")
            end = parse_point(end_point, "end_point")
        except (TypeError, ValueError) as exc:
            return self._comparison_failure(str(exc))

        samples: Dict[str, List[Dict[str, Any]]] = {name: [] for name in algo_list}
        for _ in range(iter_count):
            for name in algo_list:
                result = self._finder.solve(name, maze, start, end)
                if result.get("error"):
                    return self._comparison_failure(result["error"])
                samples[name].append(result)

        time_stats: Dict[str, Dict[str, float]] = {}
        explored_stats: Dict[str, Dict[str, float]] = {}
        length_stats: Dict[str, Dict[str, Any]] = {}
        for name, runs in samples.items():
            time_stats[name] = self._stats([r["search_time"] for r in runs])
            explored_stats[name] = self._stats([r["explored_nodes_count"] for r in runs])
            length_stats[name] = self._stats([r["path_length"] for r in runs])
            length_stats[name]["found"] = all(r["found_solution"] for r in runs)

        recommendations = self._build_recommendations(algo_list, time_stats,
                                                      explored_stats, length_stats)
        return {
            "success": True,
            "error": None,
            "algorithms": algo_list,
            "iterations": iter_count,
            "time_statistics": time_stats,
            "explored_node_comparison": explored_stats,
            "path_length_comparison": length_stats,
            "recommendations": recommendations,
            "recommendation": " ".join(recommendations),
        }

    @staticmethod
    def _build_recommendations(algo_list: List[str], time_stats: Dict[str, Dict[str, float]],
                               explored: Dict[str, Dict[str, float]],
                               lengths: Dict[str, Dict[str, Any]]) -> List[str]:
        found = [a for a in algo_list if lengths[a]["found"]]
        if not found:
            return ["No algorithm found a path between start and end; "
                    "check the maze connectivity and the endpoints."]
        recs: List[str] = []
        best_length = min(lengths[a]["mean"] for a in found)
        optimal = [a for a in found if abs(lengths[a]["mean"] - best_length) < 1e-9]
        best_optimal = min(optimal, key=lambda a: explored[a]["mean"])
        recs.append(
            f"For the shortest path ({int(round(best_length))} cells) use '{best_optimal}': "
            f"it explores {explored[best_optimal]['mean']:.1f} nodes on average."
        )
        fastest = min(found, key=lambda a: time_stats[a]["mean"])
        recs.append(
            f"For the lowest search time use '{fastest}' "
            f"(mean {time_stats[fastest]['mean']:.6f} s)."
        )
        for name in found:
            if name not in optimal:
                recs.append(
                    f"'{name}' returns longer paths ({lengths[name]['mean']:.1f} cells "
                    f"vs optimal {best_length:.0f}); avoid it when optimality is required."
                )
        if "astar" in found and "bfs" in found and explored["bfs"]["mean"] > 0:
            ratio = explored["astar"]["mean"] / explored["bfs"]["mean"] * 100.0
            recs.append(f"'astar' explored {ratio:.1f}% of the nodes explored by 'bfs'.")
        return recs

    @staticmethod
    def _complexity_failure(message: str) -> Dict[str, Any]:
        return {
            "success": False,
            "error": message,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_point_count": 0,
            "dead_end_count": 0,
            "open_cell_count": 0,
            "difficulty_level": "unknown",
            "path_found": False,
        }

    @staticmethod
    def _difficulty(score: float) -> str:
        if score < 30:
            return "easy"
        if score < 50:
            return "medium"
        if score < 70:
            return "hard"
        return "expert"

    def evaluate_complexity(self, maze_matrix: Any, start_point: Any = None,
                            end_point: Any = None) -> Dict[str, Any]:
        """Score a maze's complexity from its solution length and topology.

        Score (0-100) = 100 * (0.4 * path_term + 0.3 * branch_term + 0.3 * dead_term), where
        path_term = min(1, path_length / (0.5 * open_cells)),
        branch_term = min(1, 4 * branch_points / open_cells),
        dead_term = min(1, 4 * dead_ends / open_cells).
        Difficulty: <30 easy, <50 medium, <70 hard, otherwise expert.
        Start/end default to the first and last passage cells in row-major order.
        """
        maze, errors = MazeValidator().check_matrix(maze_matrix)
        if errors:
            return self._complexity_failure("invalid maze matrix: " + "; ".join(errors))
        open_cells = np.argwhere(maze == 0)
        if open_cells.size == 0:
            return self._complexity_failure("maze contains no passage cells")
        try:
            if start_point is None:
                start = (int(open_cells[0][0]), int(open_cells[0][1]))
            else:
                start = parse_point(start_point, "start_point")
            if end_point is None:
                end = (int(open_cells[-1][0]), int(open_cells[-1][1]))
            else:
                end = parse_point(end_point, "end_point")
        except (TypeError, ValueError) as exc:
            return self._complexity_failure(str(exc))
        validator = MazeValidator()
        point_errors = validator.check_points(maze, start, end)
        if point_errors:
            return self._complexity_failure("; ".join(point_errors))

        open_count = int(len(open_cells))
        branch_count = 0
        dead_end_count = 0
        for r, c in open_cells:
            degree = len(open_neighbors(maze, (int(r), int(c))))
            if degree >= 3:
                branch_count += 1
            elif degree == 1:
                dead_end_count += 1

        solve = BFSSolver().solve(maze, start, end)
        path_length = int(solve["path_length"])
        path_term = min(1.0, path_length / max(1.0, 0.5 * open_count))
        branch_term = min(1.0, 4.0 * branch_count / open_count)
        dead_term = min(1.0, 4.0 * dead_end_count / open_count)
        score = round(100.0 * (0.4 * path_term + 0.3 * branch_term + 0.3 * dead_term), 2)

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": path_length,
            "branch_point_count": branch_count,
            "dead_end_count": dead_end_count,
            "open_cell_count": open_count,
            "difficulty_level": self._difficulty(score),
            "path_found": bool(solve["found_solution"]),
        }

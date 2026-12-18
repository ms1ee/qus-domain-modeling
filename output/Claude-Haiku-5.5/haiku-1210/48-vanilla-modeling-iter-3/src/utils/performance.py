"""Performance comparison of pathfinding algorithms and maze complexity scoring."""

import statistics
import tracemalloc
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.bfs_solver import BFSSolver
from algorithms.common import check_maze_array, open_neighbors, prepare_search
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": {
        "time": "O(V + E)",
        "space": "O(V): explicit stack, parent map and visited matrix",
    },
    "bfs": {
        "time": "O(V + E)",
        "space": "O(V): FIFO queue, parent map and visited matrix",
    },
    "astar": {
        "time": "O(E log V)",
        "space": "O(V): priority queue, g-score map and visited set",
    },
}

DEFAULT_ALGORITHMS = ["dfs", "bfs", "astar"]


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, iterations: int = 5) -> None:
        self.iterations = iterations
        self.space_complexity: str = "see SPACE_COMPLEXITY"
        self.finder = PathFinder()

    def compare_algorithms(
        self,
        maze_matrix: Any,
        start_point: Any,
        end_point: Any,
        algorithms: Optional[List[str]] = None,
        iterations: int = 5,
    ) -> Dict[str, Any]:
        """Run each algorithm `iterations` times and build a comparison report."""
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "algorithms": [],
            "time_statistics": {},
            "explored_node_counts": {},
            "path_lengths": {},
            "found": {},
            "space_complexity": {},
            "recommendations": [],
            "report": "",
        }
        try:
            if algorithms is None:
                algorithms = list(DEFAULT_ALGORITHMS)
            if isinstance(algorithms, str):
                algorithms = [algorithms]
            if not isinstance(algorithms, (list, tuple)):
                raise TypeError("algorithms must be a list of algorithm names")
            names: List[str] = []
            for algo in algorithms:
                if not isinstance(algo, str):
                    raise TypeError("algorithm names must be strings")
                key = algo.lower()
                if key not in SPACE_COMPLEXITY:
                    raise ValueError(f"unsupported algorithm {algo!r}; use dfs, bfs or astar")
                if key not in names:
                    names.append(key)
            if not names:
                raise ValueError("no algorithms specified")
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            message = check_maze_array(maze_matrix)
            if message is not None:
                raise ValueError(message)
            prepare_search(maze_matrix, start_point, end_point)

            for name in names:
                times: List[float] = []
                last: Dict[str, Any] = {}
                for _ in range(int(iterations)):
                    last = self.finder.solve(name, maze_matrix, start_point, end_point)
                    if last["error"]:
                        raise ValueError(last["error"])
                    times.append(float(last["search_time"]))
                result["time_statistics"][name] = {
                    "mean": statistics.fmean(times),
                    "min": min(times),
                    "max": max(times),
                    "stdev": statistics.pstdev(times) if len(times) > 1 else 0.0,
                    "runs": int(iterations),
                }
                result["explored_node_counts"][name] = int(last["explored_nodes_count"])
                result["path_lengths"][name] = int(last["path_length"])
                result["found"][name] = bool(last["found_solution"])
                result["space_complexity"][name] = dict(SPACE_COMPLEXITY[name]) | {
                    "peak_memory_bytes": self._peak_memory(name, maze_matrix, start_point, end_point)
                }

            result["algorithms"] = names
            result["recommendations"] = self._recommendations(result, names, int(iterations))
            result["report"] = self._build_report(result, names)
            result["success"] = True
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

    def _peak_memory(self, name: str, maze_matrix, start_point, end_point) -> int:
        was_tracing = tracemalloc.is_tracing()
        if not was_tracing:
            tracemalloc.start()
        try:
            tracemalloc.reset_peak()
            baseline = tracemalloc.get_traced_memory()[0]
            self.finder.solve(name, maze_matrix, start_point, end_point)
            peak = tracemalloc.get_traced_memory()[1]
            return int(max(0, peak - baseline))
        finally:
            if not was_tracing:
                tracemalloc.stop()

    @staticmethod
    def _recommendations(result: Dict[str, Any], names: List[str], iterations: int) -> List[str]:
        recs: List[str] = []
        found = [n for n in names if result["found"][n]]
        if not found:
            return ["No algorithm found a path; verify that start_point and end_point are connected."]

        mean_time = {n: result["time_statistics"][n]["mean"] for n in found}
        explored = {n: result["explored_node_counts"][n] for n in found}
        lengths = {n: result["path_lengths"][n] for n in found}
        shortest = min(lengths.values())

        fastest = min(found, key=lambda n: mean_time[n])
        recs.append(
            f"Fastest average search time: {fastest} ({mean_time[fastest]:.6f}s over {iterations} runs)."
        )
        fewest = min(found, key=lambda n: explored[n])
        recs.append(f"Fewest nodes explored: {fewest} ({explored[fewest]} nodes).")

        for n in found:
            if lengths[n] == shortest:
                recs.append(f"{n.upper()} returned a shortest path of length {lengths[n]}.")
            else:
                recs.append(
                    f"{n.upper()} path length {lengths[n]} exceeds the shortest length {shortest}; "
                    "use BFS or A* when optimality is required."
                )

        if "bfs" in found and "astar" in found:
            b_exp, a_exp = explored["bfs"], explored["astar"]
            if b_exp > 0 and a_exp < b_exp:
                ratio = 100.0 * a_exp / b_exp
                recs.append(
                    f"A* explored {a_exp} nodes versus BFS {b_exp} ({ratio:.1f}%); "
                    "prefer A* for large or complex mazes."
                )
            else:
                recs.append(
                    f"A* explored {a_exp} nodes versus BFS {b_exp}; on this maze BFS is competitive, "
                    "and BFS remains a simple choice for finding shortest paths in multi-path mazes."
                )

        recs.append(
            "General guidance: DFS suits single-path mazes with low memory use; "
            "BFS guarantees shortest paths in multi-path mazes; A* gives optimal paths with high efficiency on complex mazes."
        )
        return recs

    @staticmethod
    def _build_report(result: Dict[str, Any], names: List[str]) -> str:
        lines = ["Algorithm performance comparison", "=" * 34]
        header = f"{'algorithm':<10}{'mean(s)':>12}{'explored':>12}{'path_len':>12}{'found':>8}"
        lines.append(header)
        for n in names:
            ts = result["time_statistics"][n]
            lines.append(
                f"{n:<10}{ts['mean']:>12.6f}{result['explored_node_counts'][n]:>12}"
                f"{result['path_lengths'][n]:>12}{str(result['found'][n]):>8}"
            )
        lines.append("")
        lines.append("Space complexity:")
        for n in names:
            sc = result["space_complexity"][n]
            lines.append(f"  {n}: time {sc['time']}, space {sc['space']}, peak {sc['peak_memory_bytes']} bytes")
        lines.append("")
        lines.append("Recommendations:")
        for rec in result["recommendations"]:
            lines.append(f"  - {rec}")
        return "\n".join(lines)

    def evaluate_complexity(self, maze_matrix: Any, start_point: Any = None, end_point: Any = None) -> Dict[str, Any]:
        """Score maze complexity from path length, branch points, dead ends and size.

        Score = 0.5*path_length + 0.3*branch_points + 0.2*dead_ends + 0.02*open_cells.
        Difficulty: Easy (<20), Medium (<50), Hard (<100), Expert (>=100).
        """
        result: Dict[str, Any] = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_points": 0,
            "dead_ends": 0,
            "open_cells": 0,
            "difficulty_level": None,
            "start_point": None,
            "end_point": None,
        }
        try:
            message = check_maze_array(maze_matrix)
            if message is not None:
                raise ValueError(message)
            open_grid = np.asarray(maze_matrix) == 0
            coords = np.argwhere(open_grid)
            if coords.size == 0:
                raise ValueError("maze has no open (path) cells")
            if start_point is None:
                start_point = [int(coords[0][0]), int(coords[0][1])]
            if end_point is None:
                end_point = [int(coords[-1][0]), int(coords[-1][1])]
            open_grid, start, end = prepare_search(maze_matrix, start_point, end_point)

            solved = BFSSolver().solve(maze_matrix, start, end)
            path_length = solved.path_length if solved.found else 0

            branch = 0
            dead = 0
            for r, c in coords:
                degree = len(open_neighbors(open_grid, (int(r), int(c))))
                if degree >= 3:
                    branch += 1
                elif degree == 1:
                    dead += 1

            open_cells = int(coords.shape[0])
            score = round(0.5 * path_length + 0.3 * branch + 0.2 * dead + 0.02 * open_cells, 2)
            if score < 20:
                level = "Easy"
            elif score < 50:
                level = "Medium"
            elif score < 100:
                level = "Hard"
            else:
                level = "Expert"

            result.update(
                {
                    "success": True,
                    "complexity_score": float(score),
                    "path_length": int(path_length),
                    "branch_points": int(branch),
                    "dead_ends": int(dead),
                    "open_cells": open_cells,
                    "difficulty_level": level,
                    "start_point": [int(start[0]), int(start[1])],
                    "end_point": [int(end[0]), int(end[1])],
                }
            )
        except (TypeError, ValueError) as exc:
            result["error"] = str(exc)
        return result

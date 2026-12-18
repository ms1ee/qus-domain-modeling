"""Algorithm comparison and maze complexity evaluation."""

import tracemalloc
from typing import Any, Dict, List, Optional

import numpy as np

from algorithms.bfs_solver import solve as bfs_solve
from algorithms.common import open_grid_of, open_neighbors, check_point
from config import COMPLEXITY_WEIGHTS, DIFFICULTY_THRESHOLDS, DIFFICULTY_TOP_LABEL
from maze_validator import MazeValidator
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case: explicit stack plus parent/visited maps",
    "bfs": "O(V) worst case: queue plus parent/visited maps (frontier can be wide)",
    "astar": "O(V) worst case: open heap plus g-score/closed maps",
}


class PerformanceAnalyzer:
    """Compare pathfinding algorithms and evaluate maze complexity."""

    def __init__(self, path_finder: Optional[PathFinder] = None) -> None:
        self.path_finder = path_finder or PathFinder()
        self.validator = MazeValidator()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=5) -> Dict[str, Any]:
        """Run each algorithm ``iterations`` times and build a comparison report.

        Returns a dict with ``success``, ``error``, ``results`` (per algorithm:
        timing statistics, explored node count, path length, peak memory and
        space complexity), ``rankings`` and ``recommendations`` (list[str]).
        """
        failure = {"success": False, "error": None, "results": {}, "rankings": {}, "recommendations": []}
        try:
            errors = self.validator.check_format(maze_matrix)
            if errors:
                raise ValueError("; ".join(errors))
            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            names = list(algorithms) if algorithms is not None else ["dfs", "bfs", "astar"]
            if not names:
                raise ValueError("algorithms must contain at least one algorithm")
            keys: List[str] = []
            for name in names:
                if not isinstance(name, str) or name.strip().lower() not in PathFinder.ALGORITHMS:
                    raise ValueError(f"unsupported algorithm {name!r}; choose from {sorted(PathFinder.ALGORITHMS)}")
                key = name.strip().lower()
                if key not in keys:
                    keys.append(key)
            maze = np.asarray(maze_matrix)
            start = check_point(maze, start_point, "start_point")
            end = check_point(maze, end_point, "end_point")
        except (TypeError, ValueError) as exc:
            failure["error"] = str(exc)
            return failure

        results: Dict[str, Dict[str, Any]] = {}
        for key in keys:
            times, explored, lengths = [], [], []
            found_all = True
            for _ in range(int(iterations)):
                res = self.path_finder.solve(key, maze, start, end)
                if not res["success"]:
                    failure["error"] = res["error"]
                    return failure
                times.append(res["search_time"])
                explored.append(res["explored_nodes_count"])
                lengths.append(res["path_length"])
                found_all = found_all and res["found_solution"]

            was_tracing = tracemalloc.is_tracing()
            if not was_tracing:
                tracemalloc.start()
            tracemalloc.reset_peak() if hasattr(tracemalloc, "reset_peak") else None
            self.path_finder.solve(key, maze, start, end)
            _, peak = tracemalloc.get_traced_memory()
            if not was_tracing:
                tracemalloc.stop()

            results[key] = {
                "found_solution": bool(found_all),
                "avg_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
                "explored_nodes_count": float(np.mean(explored)),
                "path_length": int(lengths[0]),
                "peak_memory_bytes": int(peak),
                "space_complexity": SPACE_COMPLEXITY[key],
            }

        found = {k: v for k, v in results.items() if v["found_solution"]}
        rankings = {
            "by_avg_time": sorted(results, key=lambda k: results[k]["avg_search_time"]),
            "by_explored_nodes": sorted(results, key=lambda k: results[k]["explored_nodes_count"]),
            "by_path_length": sorted(results, key=lambda k: results[k]["path_length"]),
        }
        return {
            "success": True,
            "error": None,
            "start_point": [start[0], start[1]],
            "end_point": [end[0], end[1]],
            "iterations": int(iterations),
            "results": results,
            "rankings": rankings,
            "recommendations": self._build_recommendations(results, found),
        }

    @staticmethod
    def _build_recommendations(results: Dict[str, Dict[str, Any]], found: Dict[str, Dict[str, Any]]) -> List[str]:
        recs: List[str] = []
        if not found:
            recs.append("No algorithm found a path between start and end; check maze connectivity before choosing an algorithm.")
            return recs

        shortest = min(v["path_length"] for v in found.values())
        optimal = [k for k, v in found.items() if v["path_length"] == shortest]
        recs.append(f"Shortest path length is {shortest}; algorithms returning optimal paths here: {', '.join(optimal)}.")

        fastest = min(found, key=lambda k: found[k]["avg_search_time"])
        recs.append(f"Fastest on this maze: {fastest} (avg {found[fastest]['avg_search_time']:.6f}s).")

        if "bfs" in found and "astar" in found:
            bfs_explored = found["bfs"]["explored_nodes_count"]
            astar_explored = found["astar"]["explored_nodes_count"]
            if bfs_explored > 0:
                ratio = astar_explored / bfs_explored
                if ratio < 0.8:
                    recs.append(
                        f"A* explored {ratio:.0%} of the nodes BFS explored; prefer A* for large or complex mazes."
                    )
                else:
                    recs.append(
                        "A* explored a similar number of nodes to BFS on this maze; BFS is a simple choice for small multi-path mazes."
                    )
            if "bfs" in optimal and "astar" in optimal:
                recs.append("BFS and A* both guarantee the shortest path: use BFS for simplicity, A* for efficiency on large mazes.")

        if "dfs" in found:
            if found["dfs"]["path_length"] > shortest:
                extra = found["dfs"]["path_length"] - shortest
                recs.append(
                    f"DFS path is {extra} nodes longer than optimal; use DFS only when any single path is acceptable or memory is tight."
                )
            else:
                recs.append("DFS found an optimal path here, but this is not guaranteed; use BFS or A* when the shortest path matters.")

        low_mem = min(found, key=lambda k: found[k]["peak_memory_bytes"])
        recs.append(f"Lowest peak memory: {low_mem} ({found[low_mem]['peak_memory_bytes']} bytes).")

        missing = [k for k in results if k not in found]
        if missing:
            recs.append(f"Algorithms that did not find a path: {', '.join(missing)}.")
        return recs

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None) -> Dict[str, Any]:
        """Evaluate maze complexity.

        Score = 0.5*path_length + 1.0*branch_points + 0.5*dead_ends + 0.05*open_cells
        (weights from config). Difficulty is derived from score thresholds.
        Default start is the first open cell and default end the last open cell
        in row-major order.

        Returns ``success``, ``error``, ``complexity_score``, ``difficulty_level``
        and ``statistics`` (path_length, branch_points, dead_ends, open_cells, wall_cells, ...).
        """
        errors = self.validator.check_format(maze_matrix)
        if errors:
            return {"success": False, "error": "; ".join(errors), "complexity_score": None,
                    "difficulty_level": None, "statistics": None}
        maze = np.asarray(maze_matrix)
        open_grid = open_grid_of(maze)
        open_cells = [(r, c) for r in range(maze.shape[0]) for c in range(maze.shape[1]) if open_grid[r][c]]
        if not open_cells:
            return {"success": False, "error": "maze has no open (0) cells", "complexity_score": None,
                    "difficulty_level": None, "statistics": None}
        try:
            start = check_point(maze, start_point, "start_point") if start_point is not None else open_cells[0]
            end = check_point(maze, end_point, "end_point") if end_point is not None else open_cells[-1]
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc), "complexity_score": None,
                    "difficulty_level": None, "statistics": None}

        search = bfs_solve(maze, start, end)
        path_length = search["path_length"] if search["found_solution"] else 0

        branch_points = 0
        dead_ends = 0
        for node in open_cells:
            degree = sum(1 for _ in open_neighbors(open_grid, node))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        open_count = len(open_cells)
        wall_count = int(maze.size - open_count)
        w = COMPLEXITY_WEIGHTS
        score = round(
            w["path_length"] * path_length
            + w["branch_points"] * branch_points
            + w["dead_ends"] * dead_ends
            + w["open_cells"] * open_count,
            2,
        )
        difficulty = DIFFICULTY_TOP_LABEL
        for bound, label in DIFFICULTY_THRESHOLDS:
            if score < bound:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "difficulty_level": difficulty,
            "statistics": {
                "shape": [int(maze.shape[0]), int(maze.shape[1])],
                "start_point": [start[0], start[1]],
                "end_point": [end[0], end[1]],
                "path_found": bool(search["found_solution"]),
                "path_length": int(path_length),
                "branch_points": int(branch_points),
                "dead_ends": int(dead_ends),
                "open_cells": int(open_count),
                "wall_cells": wall_count,
            },
        }

"""Algorithm performance comparison and maze complexity evaluation."""

import numpy as np

from algorithms.common import (
    MazeError,
    bfs_distances,
    coerce_maze,
    open_neighbors,
    prepare_inputs,
)
from config import (
    BRANCH_WEIGHT,
    DEAD_END_WEIGHT,
    DEFAULT_DIFFICULTY,
    DEFAULT_ITERATIONS,
    DIFFICULTY_LEVELS,
    MAX_ITERATIONS,
    PATH,
    SCORE_SCALE,
    SOLVING_ALGORITHMS,
)
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self):
        self._finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=DEFAULT_ITERATIONS):
        """Run several pathfinding algorithms repeatedly and compare them.

        Args:
            maze_matrix: numpy array or list (0 path, 1 wall).
            start_point: [row, col].
            end_point: [row, col].
            algorithms: list of "dfs", "bfs", "astar" (default: all three).
            iterations: number of timed repetitions per algorithm (1..MAX_ITERATIONS).

        Returns:
            dict with keys: success, error, iterations, results (per-algorithm
            statistics), comparison (fastest, fewest_explored, shortest_path),
            recommendations (list of str).
        """
        result = {"success": False, "error": None, "iterations": iterations,
                  "results": {}, "comparison": {}, "recommendations": []}
        try:
            maze, start, end = prepare_inputs(maze_matrix, start_point, end_point)

            if algorithms is None:
                algorithms = list(SOLVING_ALGORITHMS)
            if isinstance(algorithms, (str, bytes)) or not isinstance(algorithms, (list, tuple)):
                raise MazeError("algorithms must be a list of algorithm names")
            names = []
            for name in algorithms:
                key = str(name).lower()
                if key not in SOLVING_ALGORITHMS:
                    raise MazeError(
                        f"unknown algorithm {name!r}; expected one of {SOLVING_ALGORITHMS}"
                    )
                if key not in names:
                    names.append(key)
            if not names:
                raise MazeError("algorithms list must not be empty")

            if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
                raise MazeError("iterations must be an integer")
            if iterations < 1 or iterations > MAX_ITERATIONS:
                raise MazeError(f"iterations must be between 1 and {MAX_ITERATIONS}")
            iterations = int(iterations)
            result["iterations"] = iterations

            per_algorithm = {}
            for name in names:
                times, explored = [], []
                last = None
                for _ in range(iterations):
                    res = self._finder.solve(name, maze, start, end)
                    if res["error"]:
                        raise MazeError(f"{name} failed: {res['error']}")
                    times.append(res["search_time"])
                    explored.append(res["explored_nodes_count"])
                    last = res
                times_arr = np.asarray(times, dtype=float)
                explored_arr = np.asarray(explored, dtype=float)
                per_algorithm[name] = {
                    "found_solution": bool(last["found_solution"]),
                    "path_length": int(last["path_length"]),
                    "avg_search_time": float(times_arr.mean()),
                    "std_search_time": float(times_arr.std()),
                    "min_search_time": float(times_arr.min()),
                    "max_search_time": float(times_arr.max()),
                    "avg_explored_nodes": float(explored_arr.mean()),
                }

            result["results"] = per_algorithm
            result["comparison"] = self._compare(per_algorithm)
            result["recommendations"] = self._recommend(per_algorithm, maze)
            result["success"] = True
        except MazeError as exc:
            result["error"] = str(exc)
        except Exception as exc:  # defensive
            result["error"] = f"unexpected analysis error: {exc}"
        return result

    @staticmethod
    def _compare(per_algorithm):
        found = {n: r for n, r in per_algorithm.items() if r["found_solution"]}
        if not found:
            return {"fastest": None, "fewest_explored": None, "shortest_path": None}
        fastest = min(found, key=lambda n: found[n]["avg_search_time"])
        fewest = min(found, key=lambda n: found[n]["avg_explored_nodes"])
        shortest_len = min(r["path_length"] for r in found.values())
        shortest = [n for n, r in found.items() if r["path_length"] == shortest_len]
        return {
            "fastest": fastest,
            "fewest_explored": fewest,
            "shortest_path": shortest,
            "shortest_path_length": shortest_len,
        }

    @staticmethod
    def _recommend(per_algorithm, maze):
        found = {n: r for n, r in per_algorithm.items() if r["found_solution"]}
        if not found:
            return ["No algorithm found a path; check endpoint positions and maze connectivity."]

        recs = []
        fastest = min(found, key=lambda n: found[n]["avg_search_time"])
        recs.append(
            f"Fastest on this maze: {fastest.upper()} "
            f"(avg {found[fastest]['avg_search_time'] * 1000:.3f} ms)."
        )

        shortest_len = min(r["path_length"] for r in found.values())
        optimal = [n for n, r in found.items() if r["path_length"] == shortest_len]
        recs.append(
            f"Shortest path length is {shortest_len} cells, found by: "
            f"{', '.join(n.upper() for n in optimal)}."
        )
        if "dfs" in found and found["dfs"]["path_length"] > shortest_len:
            recs.append("DFS path is not optimal here; use BFS or A* when path length matters.")

        best = min(optimal, key=lambda n: (found[n]["avg_explored_nodes"],
                                           found[n]["avg_search_time"]))
        recs.append(
            f"Recommended algorithm: {best.upper()} "
            "(optimal path with the fewest explored nodes among optimal solvers)."
        )
        if "astar" in found and "bfs" in found:
            bfs_nodes = found["bfs"]["avg_explored_nodes"]
            astar_nodes = found["astar"]["avg_explored_nodes"]
            if bfs_nodes > 0:
                ratio = astar_nodes / bfs_nodes
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes explored by BFS."
                )
        if maze.size > 2500 and "astar" in found:
            recs.append("Large maze: A* is preferred for scalability.")
        if maze.size <= 400 and "dfs" in found and len(found) == 1:
            recs.append("Small maze: any algorithm is acceptable; DFS uses the least memory.")
        return recs

    def evaluate_complexity(self, maze_matrix):
        """Evaluate structural complexity of a maze.

        The start is the first open cell in row-major order and the end is the
        reachable cell farthest from it. Branch points are open cells with three
        or more open neighbours; dead ends have exactly one.

        Returns:
            dict with keys: success, error, complexity_score, difficulty,
            statistics (path_length, branch_points, dead_ends, open_cells,
            wall_cells, reachable_cells, rows, cols).
        """
        result = {"success": False, "error": None, "complexity_score": None,
                  "difficulty": None, "statistics": {}}
        try:
            maze = coerce_maze(maze_matrix)
            rows, cols = maze.shape
            open_idx = np.argwhere(maze == PATH)
            if open_idx.shape[0] == 0:
                raise MazeError("maze has no open path cells")

            start = (int(open_idx[0, 0]), int(open_idx[0, 1]))
            dist = bfs_distances(maze, start)
            masked = np.where(dist >= 0, dist, -1)
            far_flat = int(np.argmax(masked))
            fr, fc = np.unravel_index(far_flat, dist.shape)
            path_length = int(dist[fr, fc]) + 1
            reachable_cells = int(np.count_nonzero(dist >= 0))

            branch_points = 0
            dead_ends = 0
            for r, c in open_idx:
                degree = len(open_neighbors(maze, int(r), int(c)))
                if degree >= 3:
                    branch_points += 1
                elif degree == 1:
                    dead_ends += 1

            raw = path_length + BRANCH_WEIGHT * branch_points + DEAD_END_WEIGHT * dead_ends
            score = round(raw / SCORE_SCALE, 2)
            difficulty = DEFAULT_DIFFICULTY
            for name, limit in DIFFICULTY_LEVELS:
                if score <= limit:
                    difficulty = name
                    break

            result.update(
                success=True,
                complexity_score=float(score),
                difficulty=difficulty,
                statistics={
                    "path_length": path_length,
                    "branch_points": int(branch_points),
                    "dead_ends": int(dead_ends),
                    "open_cells": int(open_idx.shape[0]),
                    "wall_cells": int(maze.size - open_idx.shape[0]),
                    "reachable_cells": reachable_cells,
                    "rows": int(rows),
                    "cols": int(cols),
                },
            )
        except MazeError as exc:
            result["error"] = str(exc)
        except Exception as exc:  # defensive
            result["error"] = f"unexpected complexity error: {exc}"
        return result

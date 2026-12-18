"""Algorithm performance comparison and maze complexity evaluation."""

import tracemalloc

import numpy as np

from algorithms.common import bfs_distances, open_neighbors, prepare_maze, resolve_open_point
from config import COMPLEXITY_WEIGHTS, DIFFICULTY_DEFAULT, DIFFICULTY_THRESHOLDS
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V) time worst case; O(V) memory for the stack and visited set",
    "bfs": "O(V + E) time; O(V) memory for the queue and parent map",
    "astar": "O(V log V) time with a heap; O(V) memory for open/closed sets and scores",
}


class PerformanceAnalyzer:
    """Compares solvers on a maze and evaluates maze complexity."""

    def __init__(self, path_finder=None):
        self.path_finder = path_finder or PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: 2-D maze matrix.
            start_point: [row, col] start.
            end_point: [row, col] end.
            algorithms: list of algorithm names ("dfs", "bfs", "astar").
            iterations: positive integer number of timed runs per algorithm.

        Returns:
            dict with success, error, time_performance, explored_nodes_comparison,
            path_length_comparison, space_complexity, and recommendations (list of str).
        """
        if not isinstance(algorithms, (list, tuple)) or len(algorithms) == 0:
            return self._error("algorithms must be a non-empty list of algorithm names")
        names = []
        for alg in algorithms:
            key = alg.strip().lower() if isinstance(alg, str) else None
            if key == "a*" or key == "a_star":
                key = "astar"
            if key not in PathFinder.SOLVERS:
                return self._error(f"unsupported algorithm {alg!r}; expected dfs, bfs or astar")
            if key not in names:
                names.append(key)
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) \
                or iterations < 1:
            return self._error(f"iterations must be a positive integer, got {iterations!r}")

        time_perf, explored_cmp, length_cmp, space = {}, {}, {}, {}
        for name in names:
            times, explored = [], []
            last = None
            for _ in range(int(iterations)):
                result = self.path_finder.solve(name, maze_matrix, start_point, end_point)
                if result.get("error"):
                    return self._error(f"{name}: {result['error']}")
                times.append(result["search_time"])
                explored.append(result["explored_nodes_count"])
                last = result

            tracemalloc.start()
            try:
                self.path_finder.solve(name, maze_matrix, start_point, end_point)
                _, peak = tracemalloc.get_traced_memory()
            finally:
                tracemalloc.stop()

            t_arr = np.array(times, dtype=float)
            e_arr = np.array(explored, dtype=float)
            time_perf[name] = {
                "mean_seconds": float(t_arr.mean()),
                "min_seconds": float(t_arr.min()),
                "max_seconds": float(t_arr.max()),
                "std_seconds": float(t_arr.std()),
            }
            explored_cmp[name] = {
                "mean_explored": float(e_arr.mean()),
                "min_explored": int(e_arr.min()),
                "max_explored": int(e_arr.max()),
            }
            length_cmp[name] = {
                "path_length": int(last["path_length"]),
                "found_solution": bool(last["found_solution"]),
            }
            space[name] = {
                "theoretical": SPACE_COMPLEXITY[name],
                "peak_memory_bytes": int(peak),
            }

        recommendations = self._build_recommendations(names, time_perf, explored_cmp,
                                                      length_cmp, space)
        return {
            "success": True,
            "error": None,
            "algorithms": names,
            "iterations": int(iterations),
            "time_performance": time_perf,
            "explored_nodes_comparison": explored_cmp,
            "path_length_comparison": length_cmp,
            "space_complexity": space,
            "recommendations": recommendations,
        }

    @staticmethod
    def _build_recommendations(names, time_perf, explored_cmp, length_cmp, space):
        recs = []
        found = [n for n in names if length_cmp[n]["found_solution"]]
        if not found:
            recs.append("No tested algorithm found a path; verify that start and end are connected.")
            return recs

        fastest = min(found, key=lambda n: time_perf[n]["mean_seconds"])
        recs.append(
            f"Fastest on this maze: {fastest.upper()} "
            f"(mean {time_perf[fastest]['mean_seconds']:.6f} s)."
        )
        fewest = min(found, key=lambda n: explored_cmp[n]["mean_explored"])
        recs.append(
            f"Fewest nodes explored: {fewest.upper()} "
            f"({explored_cmp[fewest]['mean_explored']:.1f} nodes on average)."
        )

        lengths = {n: length_cmp[n]["path_length"] for n in found}
        optimal = min(lengths.values())
        for n in found:
            if lengths[n] > optimal:
                recs.append(
                    f"{n.upper()} returned a path of length {lengths[n]}, longer than the "
                    f"shortest length {optimal}; use BFS or A* when the shortest path is required."
                )

        if "bfs" in found and "astar" in found:
            bfs_e = explored_cmp["bfs"]["mean_explored"]
            astar_e = explored_cmp["astar"]["mean_explored"]
            if bfs_e > 0 and astar_e < bfs_e:
                saving = 1.0 - astar_e / bfs_e
                recs.append(
                    f"A* explored {saving:.0%} fewer nodes than BFS; prefer A* for larger or "
                    "more complex mazes where search speed matters."
                )
            else:
                recs.append(
                    "BFS explored no more nodes than A* on this maze; BFS is a simple, "
                    "guaranteed-shortest choice for multi-path mazes."
                )

        if "dfs" in found:
            dfs_mem = space["dfs"]["peak_memory_bytes"]
            others = [space[n]["peak_memory_bytes"] for n in found if n != "dfs"]
            if others and dfs_mem <= min(others):
                recs.append(
                    "DFS used the least memory; it suits single-path mazes or memory-constrained "
                    "settings, but its path is not guaranteed to be shortest."
                )
        return recs

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate the complexity of a maze.

        The complexity score combines the normalised route length from start
        to end with the density of branch points (>= 3 open neighbours) and
        dead ends (exactly 1 open neighbour). Branch points and dead ends are
        reported separately and are not part of the route length.

        Returns:
            dict with success, error, complexity_score, difficulty,
            path_length, branch_points, dead_ends and statistics.
        """
        try:
            maze = prepare_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))

        open_idx = np.argwhere(maze == 0)
        open_cells = int(len(open_idx))
        if open_cells == 0:
            return self._error("maze has no path cells")

        try:
            if start_point is None:
                start = (int(open_idx[0][0]), int(open_idx[0][1]))
            else:
                start = resolve_open_point(maze, start_point, "start_point")
            distances = bfs_distances(maze, start)
            if end_point is None:
                end = max(distances, key=lambda cell: (distances[cell], -cell[0], -cell[1]))
            else:
                end = resolve_open_point(maze, end_point, "end_point")
                if end not in distances:
                    return self._error("end point is not reachable from start point")
        except (TypeError, ValueError) as exc:
            return self._error(str(exc))

        path_length = int(distances[end]) + 1
        branch_points = 0
        dead_ends = 0
        for r, c in open_idx:
            degree = len(open_neighbors(maze, (int(r), int(c))))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        weights = COMPLEXITY_WEIGHTS
        path_ratio = path_length / open_cells
        branch_density = branch_points / open_cells
        dead_density = dead_ends / open_cells
        raw = (weights["path"] * path_ratio
               + weights["branch"] * branch_density
               + weights["dead_end"] * dead_density)
        score = round(min(100.0, 100.0 * raw), 2)

        difficulty = DIFFICULTY_DEFAULT
        for threshold, label in DIFFICULTY_THRESHOLDS:
            if score < threshold:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "difficulty": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": {
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_cells,
                "maze_shape": [int(maze.shape[0]), int(maze.shape[1])],
                "start_point": [int(start[0]), int(start[1])],
                "end_point": [int(end[0]), int(end[1])],
            },
        }

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "algorithms": [],
            "iterations": 0,
            "time_performance": {},
            "explored_nodes_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
        }

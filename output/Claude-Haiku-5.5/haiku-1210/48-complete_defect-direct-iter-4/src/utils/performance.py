"""Performance comparison and maze complexity analysis."""

import numpy as np

from algorithms.bfs_solver import solve_bfs
from algorithms.common import normalize_point, prepare_search
from config import DEFAULT_CONFIG, OPEN, WALL
from path_finder import PathFinder


class PerformanceAnalyzer:
    """Compare search algorithms and evaluate maze complexity."""

    def __init__(self):
        self.finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=("dfs", "bfs", "astar"), iterations=5):
        """Run each algorithm several times and build a comparison report.

        Returns:
            dict with success, error, results (per-algorithm statistics),
            time_comparison, explored_nodes_comparison, path_length_comparison,
            fastest_algorithm, most_efficient_algorithm,
            shortest_path_algorithm and recommendations (list[str]).
        """
        report = {
            "success": False,
            "error": None,
            "results": {},
            "time_comparison": {},
            "explored_nodes_comparison": {},
            "path_length_comparison": {},
            "fastest_algorithm": None,
            "most_efficient_algorithm": None,
            "shortest_path_algorithm": None,
            "recommendations": [],
        }

        def fail(message):
            report["error"] = message
            report["recommendations"] = [f"Cannot compare algorithms: {message}"]
            return report

        try:
            grid, start, end = prepare_search(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return fail(str(exc))

        if isinstance(algorithms, str) or not isinstance(algorithms, (list, tuple)):
            return fail("algorithms must be a list or tuple of algorithm names")
        algs = []
        for name in algorithms:
            key = name.lower() if isinstance(name, str) else None
            if key not in PathFinder.SOLVERS:
                return fail(f"unsupported algorithm {name!r}")
            if key not in algs:
                algs.append(key)
        if not algs:
            return fail("at least one algorithm is required")

        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)):
            return fail("iterations must be an integer")
        if iterations < 1:
            return fail("iterations must be at least 1")
        iterations = int(iterations)

        for alg in algs:
            times, explored, lengths = [], [], []
            last = None
            for _ in range(iterations):
                res = self.finder.solve(alg, grid, start, end)
                if res["error"]:
                    return fail(f"{alg} failed: {res['error']}")
                times.append(res["search_time"])
                explored.append(res["explored_nodes_count"])
                lengths.append(res["path_length"])
                last = res
            report["results"][alg] = {
                "found_solution": bool(last["found_solution"]),
                "avg_search_time": float(np.mean(times)),
                "min_search_time": float(np.min(times)),
                "max_search_time": float(np.max(times)),
                "avg_explored_nodes": float(np.mean(explored)),
                "path_length": int(last["path_length"]),
                "iterations": iterations,
            }
            report["time_comparison"][alg] = float(np.mean(times))
            report["explored_nodes_comparison"][alg] = float(np.mean(explored))
            report["path_length_comparison"][alg] = int(last["path_length"])

        report["success"] = True
        results = report["results"]
        found = [a for a in algs if results[a]["found_solution"]]
        unfound = [a for a in algs if a not in found]

        if not found:
            report["recommendations"].append(
                "No algorithm found a path; verify that start and end are connected."
            )
            return report

        fastest = min(found, key=lambda a: report["time_comparison"][a])
        most_efficient = min(found, key=lambda a: report["explored_nodes_comparison"][a])
        shortest = min(found, key=lambda a: report["path_length_comparison"][a])
        best_len = report["path_length_comparison"][shortest]
        optimal = [a for a in found if report["path_length_comparison"][a] == best_len]
        report["fastest_algorithm"] = fastest
        report["most_efficient_algorithm"] = most_efficient
        report["shortest_path_algorithm"] = shortest

        recs = [
            f"Fastest average search time: {fastest} "
            f"({report['time_comparison'][fastest]:.6f} s).",
            f"Fewest explored nodes: {most_efficient} "
            f"({report['explored_nodes_comparison'][most_efficient]:.1f} nodes).",
            f"Shortest path length: {best_len} cells (found by {', '.join(optimal)}).",
        ]
        if "bfs" in optimal and "astar" in optimal:
            bfs_nodes = report["explored_nodes_comparison"]["bfs"]
            astar_nodes = report["explored_nodes_comparison"]["astar"]
            ratio = astar_nodes / max(bfs_nodes, 1.0)
            recs.append(
                f"A* explored {ratio:.0%} of the nodes explored by BFS while "
                "keeping the optimal path length."
            )
        if "dfs" in found and report["path_length_comparison"]["dfs"] > best_len:
            recs.append(
                "DFS found a longer path than the optimum; use it when memory is "
                "tight or any valid path is acceptable."
            )
        if "astar" in optimal:
            recommended = "astar"
            reason = "optimal path with the fewest search expansions among optimal solvers"
        elif "bfs" in optimal:
            recommended = "bfs"
            reason = "guaranteed shortest path"
        else:
            recommended = optimal[0]
            reason = "shortest path among the tested algorithms"
        recs.append(f"Recommended algorithm: {recommended} ({reason}).")
        if unfound:
            recs.append(f"No path found by: {', '.join(unfound)}.")
        report["recommendations"] = recs
        return report

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate how complex a maze is to solve.

        When start/end are omitted, the first and last open cells (row-major
        order) are used. The complexity score (0-100) combines the relative
        solution path length, the branch point density and the dead end
        density.

        Returns:
            dict with success, error, complexity_score, difficulty_level and
            statistics (path_found, path_length, branch_points, dead_ends, ...).
        """
        report = {
            "success": False,
            "error": None,
            "complexity_score": None,
            "difficulty_level": None,
            "statistics": {},
        }

        from algorithms.common import coerce_maze  # local import keeps top section short

        try:
            grid = coerce_maze(maze_matrix)
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            return report

        open_mask = grid == OPEN
        open_cells = int(open_mask.sum())
        if open_cells == 0:
            report["error"] = "maze contains no open cells"
            return report

        open_idx = np.argwhere(open_mask)
        try:
            if start_point is None:
                start = (int(open_idx[0][0]), int(open_idx[0][1]))
            else:
                start = normalize_point(start_point, grid.shape, "start_point")
                if grid[start] == WALL:
                    raise ValueError(f"start_point {list(start)} is a wall")
            if end_point is None:
                end = (int(open_idx[-1][0]), int(open_idx[-1][1]))
            else:
                end = normalize_point(end_point, grid.shape, "end_point")
                if grid[end] == WALL:
                    raise ValueError(f"end_point {list(end)} is a wall")
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            return report

        search = solve_bfs(grid, start, end)
        if search["error"]:
            report["error"] = search["error"]
            return report
        path_found = bool(search["found_solution"])
        path_length = int(search["path_length"]) if path_found else 0

        padded = np.pad(open_mask.astype(np.int32), 1, mode="constant", constant_values=0)
        neighbours = (
            padded[:-2, 1:-1] + padded[2:, 1:-1] + padded[1:-1, :-2] + padded[1:-1, 2:]
        )
        branch_points = int(np.count_nonzero(open_mask & (neighbours >= 3)))
        dead_ends = int(np.count_nonzero(open_mask & (neighbours == 1)))

        path_factor = min(1.0, 2.0 * path_length / open_cells)
        branch_factor = min(1.0, 5.0 * branch_points / open_cells)
        dead_factor = min(1.0, 5.0 * dead_ends / open_cells)
        score = round(100.0 * (0.5 * path_factor + 0.25 * branch_factor + 0.25 * dead_factor), 2)

        thresholds = DEFAULT_CONFIG["complexity_thresholds"]
        if score < thresholds["easy"]:
            level = "easy"
        elif score < thresholds["medium"]:
            level = "medium"
        elif score < thresholds["hard"]:
            level = "hard"
        else:
            level = "expert"

        report.update(
            success=True,
            complexity_score=float(score),
            difficulty_level=level,
            statistics={
                "shape": [int(grid.shape[0]), int(grid.shape[1])],
                "open_cells": open_cells,
                "wall_cells": int(grid.size - open_cells),
                "start_point": [int(start[0]), int(start[1])],
                "end_point": [int(end[0]), int(end[1])],
                "path_found": path_found,
                "path_length": path_length,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "path_ratio": float(path_length / open_cells),
            },
        )
        return report

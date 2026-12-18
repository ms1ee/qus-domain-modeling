"""Performance analysis: algorithm comparison and maze complexity assessment."""

import numpy as np

from algorithms._common import (
    check_endpoints,
    free_mask,
    free_neighbors,
    normalize_point,
    validate_grid,
)
from algorithms.bfs_solver import BFSSolver
from path_finder import PathFinder

SUPPORTED_ALGORITHMS = ("dfs", "bfs", "astar")


def _difficulty_level(score):
    if score < 15:
        return "Easy"
    if score < 35:
        return "Medium"
    if score < 60:
        return "Hard"
    return "Expert"


def _build_recommendations(all_names, found_names, time_stats, explored, lengths):
    if not found_names:
        return ["No algorithm found a path; check that the start and end points are "
                "open and connected."]
    recs = []
    missing = [n for n in all_names if n not in found_names]
    if missing:
        recs.append("No path found by: " + ", ".join(n.upper() for n in missing) + ".")

    fastest = min(found_names, key=lambda n: time_stats[n]["mean"])
    recs.append(f"Fastest on this maze: {fastest.upper()} "
                f"(mean {time_stats[fastest]['mean']:.6f} s).")
    fewest = min(found_names, key=lambda n: explored[n])
    recs.append(f"Fewest nodes explored: {fewest.upper()} "
                f"({explored[fewest]:.1f} nodes on average).")

    shortest = min(lengths[n] for n in found_names)
    optimal = [n for n in found_names if lengths[n] == shortest]
    recs.append(f"Shortest path length is {shortest}, found by: "
                + ", ".join(n.upper() for n in optimal) + ".")
    if "dfs" in found_names and lengths["dfs"] > shortest:
        recs.append("DFS paths are not guaranteed to be shortest; use BFS or A* when "
                    "optimality matters.")
    if "dfs" in found_names:
        recs.append("DFS uses the least memory and suits cases where any valid path "
                    "is sufficient.")
    if ("astar" in found_names and "bfs" in found_names
            and explored["astar"] <= 0.8 * explored["bfs"]):
        recs.append("A* explores substantially fewer nodes than BFS while keeping the "
                    "optimal path; recommended for large or complex mazes.")
    elif "bfs" in optimal:
        recs.append("BFS guarantees the shortest path with simple behaviour; suitable "
                    "for small or multi-path mazes.")

    best = min(optimal, key=lambda n: explored[n])
    recs.append(f"Overall recommendation: {best.upper()}.")
    return recs


class PerformanceAnalyzer:
    """Compares pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, default_iterations=3):
        self.iterations = default_iterations
        self.pathfinder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point,
                           algorithms=None, iterations=None):
        """Run each algorithm several times and build a comparison report.

        Returns dict with keys: success, error, time_statistics,
        explored_node_comparison, path_length_comparison, found_solution,
        recommendations (list[str]), iterations.
        """
        report = {
            "success": False,
            "error": None,
            "iterations": 0,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "found_solution": {},
            "recommendations": [],
        }
        try:
            grid = validate_grid(maze_matrix)
            iters = self.iterations if iterations is None else iterations
            if isinstance(iters, bool) or not isinstance(iters, (int, np.integer)) or iters < 1:
                raise ValueError(f"iterations must be a positive integer, got {iters!r}")
            iters = int(iters)
            names = list(SUPPORTED_ALGORITHMS) if algorithms is None else list(algorithms)
            if not names:
                raise ValueError("algorithms must contain at least one algorithm")
            normalized = []
            for algo in names:
                name = algo.strip().lower() if isinstance(algo, str) else None
                if name not in SUPPORTED_ALGORITHMS:
                    raise ValueError(f"unsupported algorithm {algo!r}")
                if name not in normalized:
                    normalized.append(name)
            start, end = check_endpoints(grid, start_point, end_point)
        except ValueError as exc:
            report["error"] = str(exc)
            return report

        report["iterations"] = iters
        times, explored, lengths, found = {}, {}, {}, {}
        for name in normalized:
            run_times, run_explored = [], []
            last = None
            for _ in range(iters):
                res = self.pathfinder.solve(name, grid, list(start), list(end))
                if not res["success"]:
                    report["error"] = res["error"]
                    return report
                run_times.append(res["search_time"])
                run_explored.append(res["explored_nodes_count"])
                last = res
            times[name] = {
                "mean": float(np.mean(run_times)),
                "min": float(np.min(run_times)),
                "max": float(np.max(run_times)),
                "runs": iters,
            }
            explored[name] = float(np.mean(run_explored))
            found[name] = bool(last["found_solution"])
            lengths[name] = int(last["path_length"])

        found_names = [n for n in normalized if found[n]]
        report["time_statistics"] = times
        report["explored_node_comparison"] = explored
        report["path_length_comparison"] = lengths
        report["found_solution"] = found
        report["recommendations"] = _build_recommendations(
            normalized, found_names, times, explored, lengths)
        report["success"] = True
        return report

    def assess_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Compute structural statistics and a complexity score for a maze.

        Default start is the first open cell (row-major) and default end is the
        last open cell. Score = 0.4*path_length + 0.3*branch_points
        + 0.3*dead_ends + 0.05*open_cells.

        Returns dict with keys: success, error, complexity_score, path_length,
        branch_point_count, dead_end_count, difficulty_level, open_cell_count,
        rows, cols, path_found.
        """
        result = {
            "success": False,
            "error": None,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_point_count": 0,
            "dead_end_count": 0,
            "difficulty_level": None,
            "open_cell_count": 0,
            "rows": 0,
            "cols": 0,
            "path_found": False,
        }
        try:
            grid = validate_grid(maze_matrix)
            free = free_mask(grid)
            open_cells = [(r, c) for r in range(grid.shape[0])
                          for c in range(grid.shape[1]) if grid[r, c] == 0]
            if not open_cells:
                raise ValueError("maze has no open path cells")
            s = normalize_point(start_point, "start_point") if start_point is not None \
                else open_cells[0]
            e = normalize_point(end_point, "end_point") if end_point is not None \
                else open_cells[-1]
            s, e = check_endpoints(grid, s, e)
        except ValueError as exc:
            result["error"] = str(exc)
            return result

        bfs = BFSSolver().solve(grid, list(s), list(e))
        branch = 0
        dead = 0
        for cell in open_cells:
            degree = len(free_neighbors(free, cell))
            if degree >= 3:
                branch += 1
            elif degree == 1:
                dead += 1

        path_length = bfs["path_length"] if bfs["found"] else 0
        score = (0.4 * path_length + 0.3 * branch + 0.3 * dead
                 + 0.05 * len(open_cells))
        score = round(float(score), 2)
        result.update({
            "success": True,
            "complexity_score": score,
            "path_length": int(path_length),
            "branch_point_count": int(branch),
            "dead_end_count": int(dead),
            "difficulty_level": _difficulty_level(score),
            "open_cell_count": len(open_cells),
            "rows": int(grid.shape[0]),
            "cols": int(grid.shape[1]),
            "path_found": bool(bfs["found"]),
        })
        return result

"""Algorithm performance comparison and maze complexity evaluation."""

import statistics
import tracemalloc

from algorithms.common import (
    normalize_point,
    neighbors,
    open_cell_list,
    prepare_search,
    validate_grid,
)
from config import DEFAULT_ITERATIONS, DIFFICULTY_THRESHOLDS, SOLVER_ALGORITHMS
from algorithms.common import normalize_algorithm
from path_finder import PathFinder

SPACE_COMPLEXITY = {
    "dfs": "O(V) worst case for the stack and visited set; usually the smallest frontier",
    "bfs": "O(V) for the queue and visited set; the frontier grows with distance",
    "astar": "O(V) for the open heap and g-score map; extra heap overhead per node",
}

LARGE_MAZE_CELLS = 2500


class PerformanceAnalyzer:
    """Compare solvers and evaluate maze complexity."""

    def __init__(self):
        self.finder = PathFinder()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms=None,
                           iterations=DEFAULT_ITERATIONS):
        """Run the chosen solvers repeatedly and build a comparison report.

        Parameters
        ----------
        maze_matrix : numpy.ndarray
            uint8 maze matrix.
        start_point, end_point : [row, col]
            Endpoints; None means top-left and bottom-right.
        algorithms : list[str], optional
            Subset of "dfs", "bfs", "astar". Defaults to all three.
        iterations : int
            Number of timed repetitions per algorithm (at least 1).

        Returns
        -------
        dict with success, time_performance, explored_nodes_comparison,
        path_length_comparison, space_complexity, summary, recommendations.
        """
        try:
            names = self._normalize_algorithms(algorithms)
            if isinstance(iterations, bool) or not isinstance(iterations, int) or iterations < 1:
                raise ValueError("iterations must be a positive integer")
            grid, start, end = self._resolve_endpoints(maze_matrix, start_point, end_point)
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc), "recommendations": []}

        times, explored, lengths, found, memory = {}, {}, {}, {}, {}
        for name in names:
            run_times = []
            last = None
            for _ in range(iterations):
                last = self.finder.solve(name, grid, start, end)
                run_times.append(last["search_time"])
            times[name] = {
                "mean": statistics.mean(run_times),
                "min": min(run_times),
                "max": max(run_times),
                "stdev": statistics.pstdev(run_times) if len(run_times) > 1 else 0.0,
                "iterations": iterations,
            }
            explored[name] = last["explored_nodes_count"]
            lengths[name] = last["path_length"]
            found[name] = last["found_solution"]
            memory[name] = self._peak_memory(name, grid, start, end)

        summary, recommendations = self._build_summary(
            names, times, explored, lengths, found, memory, grid
        )
        return {
            "success": True,
            "error": None,
            "algorithms": names,
            "iterations": iterations,
            "found_solution": found,
            "time_performance": times,
            "explored_nodes_comparison": explored,
            "path_length_comparison": lengths,
            "space_complexity": {
                "peak_memory_bytes": memory,
                "theoretical": {name: SPACE_COMPLEXITY[name] for name in names},
            },
            "summary": summary,
            "recommendations": recommendations,
        }

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Score the maze complexity.

        complexity_score = path_length + 2 * (branch_points + dead_ends).
        Branch points are open cells with three or more open neighbours and
        dead ends are open cells with exactly one open neighbour.
        """
        try:
            grid = validate_grid(maze_matrix)
            rows, cols = grid.shape
            start = normalize_point(
                [0, 0] if start_point is None else start_point, grid.shape, "start_point"
            )
            end = normalize_point(
                [rows - 1, cols - 1] if end_point is None else end_point, grid.shape, "end_point"
            )
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc), "complexity_score": None,
                    "difficulty_level": None, "path_length": 0, "branch_points": 0,
                    "dead_ends": 0, "statistics": {}}

        open_cells = open_cell_list(grid)
        branch_points = 0
        dead_ends = 0
        open_count = 0
        for row in range(rows):
            for col in range(cols):
                if not open_cells[row][col]:
                    continue
                open_count += 1
                degree = sum(1 for n_row, n_col in neighbors(rows, cols, row, col)
                             if open_cells[n_row][n_col])
                if degree == 1:
                    dead_ends += 1
                elif degree >= 3:
                    branch_points += 1

        path_length = 0
        path_found = False
        if open_cells[start[0]][start[1]] and open_cells[end[0]][end[1]]:
            result = self.finder.solve("bfs", grid, start, end)
            if result["found_solution"]:
                path_found = True
                path_length = result["path_length"]

        score = round(float(path_length + 2 * (branch_points + dead_ends)), 2)
        difficulty = self._difficulty(score)
        return {
            "success": True,
            "error": None,
            "complexity_score": score,
            "difficulty_level": difficulty,
            "path_length": path_length,
            "branch_points": branch_points,
            "dead_ends": dead_ends,
            "statistics": {
                "path_length": path_length,
                "path_found": path_found,
                "branch_points": branch_points,
                "dead_ends": dead_ends,
                "open_cells": open_count,
                "wall_cells": rows * cols - open_count,
                "maze_shape": [rows, cols],
                "start_point": list(start),
                "end_point": list(end),
            },
        }

    # ------------------------------------------------------------------ helpers

    @staticmethod
    def _difficulty(score):
        for limit, label in DIFFICULTY_THRESHOLDS:
            if score < limit:
                return label
        return "Very Hard"

    @staticmethod
    def _normalize_algorithms(algorithms):
        if algorithms is None:
            return list(SOLVER_ALGORITHMS)
        if isinstance(algorithms, str):
            algorithms = [algorithms]
        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            raise ValueError("algorithms must be a non-empty list of algorithm names")
        names = []
        for item in algorithms:
            name = normalize_algorithm(item, SOLVER_ALGORITHMS)
            if name not in names:
                names.append(name)
        return names

    @staticmethod
    def _resolve_endpoints(maze_matrix, start_point, end_point):
        grid = validate_grid(maze_matrix)
        rows, cols = grid.shape
        if start_point is None:
            start_point = [0, 0]
        if end_point is None:
            end_point = [rows - 1, cols - 1]
        return prepare_search(grid, start_point, end_point)

    def _peak_memory(self, name, grid, start, end):
        started_here = not tracemalloc.is_tracing()
        if started_here:
            tracemalloc.start()
        else:
            tracemalloc.reset_peak()
        try:
            self.finder.solve(name, grid, start, end)
            _, peak = tracemalloc.get_traced_memory()
        finally:
            if started_here:
                tracemalloc.stop()
        return int(peak)

    @staticmethod
    def _build_summary(names, times, explored, lengths, found, memory, grid):
        solved = [n for n in names if found[n]]
        summary = {
            "solved_by": solved,
            "fastest": None,
            "fewest_explored": None,
            "shortest_path": [],
            "lowest_memory": None,
        }
        recs = []
        cells = int(grid.size)

        if not solved:
            recs.append("No algorithm found a path. Check that start and end are open and connected.")
            return summary, recs

        min_len = min(lengths[n] for n in solved)
        shortest = [n for n in solved if lengths[n] == min_len]
        summary["shortest_path"] = shortest
        recs.append(
            f"Shortest path length is {min_len} cells, found by "
            f"{', '.join(n.upper() for n in shortest)}. BFS and A* guarantee this length; "
            f"use them when the shortest path is required."
        )

        if "dfs" in solved and lengths["dfs"] > min_len:
            recs.append(
                f"DFS returned a path of {lengths['dfs']} cells, "
                f"{lengths['dfs'] - min_len} longer than the shortest. "
                f"DFS suits single-path discovery with low memory, not optimality."
            )

        fastest = min(solved, key=lambda n: times[n]["mean"])
        summary["fastest"] = fastest
        recs.append(
            f"{fastest.upper()} had the lowest mean search time "
            f"({times[fastest]['mean'] * 1000:.3f} ms)."
        )

        fewest = min(solved, key=lambda n: explored[n])
        summary["fewest_explored"] = fewest
        recs.append(f"{fewest.upper()} explored the fewest nodes ({explored[fewest]}).")

        if "astar" in solved and "bfs" in solved and explored["bfs"] > 0:
            ratio = explored["astar"] / explored["bfs"]
            if ratio <= 0.8:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored; "
                    f"A* is recommended for complex or large mazes."
                )
            else:
                recs.append(
                    f"A* explored {ratio * 100:.1f}% of the nodes BFS explored on this maze; "
                    f"the heuristic saves little here, so BFS is an equally simple choice."
                )

        if len(solved) > 1:
            lowest_mem = min(solved, key=lambda n: memory[n])
            summary["lowest_memory"] = lowest_mem
            recs.append(
                f"{lowest_mem.upper()} used the least peak memory ({memory[lowest_mem]} bytes); "
                f"prefer DFS when memory is constrained."
            )

        if cells > LARGE_MAZE_CELLS and "astar" in solved:
            recs.append("For large mazes, A* is recommended for its reduced search effort.")

        return summary, recs

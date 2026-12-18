"""Algorithm performance comparison and maze complexity evaluation."""

import tracemalloc

import numpy as np

from algorithms.bfs_solver import BFSSolver
from common import check_open_point, normalize_point, open_neighbors, validate_maze_array
from path_finder import PathFinder


def _stats(values):
    return {
        "mean": float(sum(values) / len(values)),
        "min": float(min(values)),
        "max": float(max(values)),
    }


class PerformanceAnalyzer:
    """Compares pathfinding algorithms on a maze and produces recommendations."""

    SPACE_COMPLEXITY = {
        "dfs": "O(V): stack and visited matrix, typically small working set",
        "bfs": "O(V): queue and visited matrix, frontier can be large",
        "astar": "O(V): open set and g-score map, heuristic-guided frontier",
    }

    def __init__(self):
        self.iterations = 5
        self.algorithms = ["dfs", "bfs", "astar"]

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm repeatedly and return a performance comparison report."""
        error = self._error
        try:
            validate_maze_array(maze_matrix)
            start = normalize_point(start_point, "start_point")
            end = normalize_point(end_point, "end_point")
            check_open_point(maze_matrix, start, "start_point")
            check_open_point(maze_matrix, end, "end_point")
        except (TypeError, ValueError) as exc:
            return error(str(exc))

        if not isinstance(algorithms, (list, tuple)) or not algorithms:
            return error("algorithms must be a non-empty list of names")
        if isinstance(iterations, bool) or not isinstance(iterations, (int, np.integer)) or iterations < 1:
            return error("iterations must be a positive integer")
        names = []
        for name in algorithms:
            if not isinstance(name, str) or name.lower() not in PathFinder.SOLVERS:
                return error(f"unsupported algorithm {name!r}; choose 'dfs', 'bfs' or 'astar'")
            names.append(name.lower())

        finder = PathFinder()
        times, explored, lengths, found, memory = {}, {}, {}, {}, {}
        for name in names:
            t_list, e_list, l_list, f_list = [], [], [], []
            for _ in range(int(iterations)):
                result = finder.solve(name, maze_matrix, start, end)
                if not result["success"]:
                    return error(result["error"])
                t_list.append(result["search_time"])
                e_list.append(result["explored_nodes_count"])
                l_list.append(result["path_length"])
                f_list.append(result["found_solution"])
            was_tracing = tracemalloc.is_tracing()
            if not was_tracing:
                tracemalloc.start()
            tracemalloc.reset_peak()
            finder.solve(name, maze_matrix, start, end)
            _, peak = tracemalloc.get_traced_memory()
            if not was_tracing:
                tracemalloc.stop()

            times[name] = t_list
            explored[name] = e_list
            lengths[name] = l_list[0]
            found[name] = all(f_list)
            memory[name] = int(peak)

        time_stats = {n: {f"{k}_seconds": v for k, v in _stats(times[n]).items()} for n in names}
        explored_cmp = {n: _stats(explored[n]) for n in names}
        length_cmp = {n: {"path_length": lengths[n] if found[n] else 0, "found": found[n]} for n in names}
        space = {n: {"description": self.SPACE_COMPLEXITY[n], "peak_memory_bytes": memory[n]} for n in names}
        recommendations = self._recommendations(names, found, lengths, time_stats, explored_cmp, memory)

        return {
            "success": True,
            "error": None,
            "iterations": int(iterations),
            "maze_shape": list(maze_matrix.shape),
            "start_point": start,
            "end_point": end,
            "algorithms": names,
            "time_statistics": time_stats,
            "explored_node_comparison": explored_cmp,
            "path_length_comparison": length_cmp,
            "space_complexity": space,
            "recommendations": recommendations,
        }

    @staticmethod
    def _error(message):
        return {
            "success": False,
            "error": message,
            "iterations": 0,
            "time_statistics": {},
            "explored_node_comparison": {},
            "path_length_comparison": {},
            "space_complexity": {},
            "recommendations": [],
        }

    @staticmethod
    def _recommendations(names, found, lengths, time_stats, explored_cmp, memory):
        recs = []
        solved = [n for n in names if found[n]]
        if not solved:
            recs.append("No algorithm found a path between the start and end points; "
                        "check connectivity with MazeValidator before comparing.")
            return recs

        shortest = min(lengths[n] for n in solved)
        optimal = [n for n in solved if lengths[n] == shortest]
        recs.append(f"Shortest path length is {shortest} nodes; algorithms reaching it: {', '.join(optimal)}.")

        if "bfs" in solved:
            recs.append("BFS guarantees the shortest path and suits multi-path mazes "
                        "where the shortest route is required.")
        if "dfs" in solved and lengths["dfs"] > shortest:
            recs.append(f"DFS returned a path of {lengths['dfs']} nodes, longer than the shortest "
                        f"({shortest}); do not use DFS when the shortest path is required.")
        if "dfs" in solved:
            low = min(solved, key=lambda n: memory[n])
            if low == "dfs":
                recs.append("DFS used the least peak memory; it suits memory-constrained single-path searches.")

        if "bfs" in solved and "astar" in solved:
            bfs_explored = explored_cmp["bfs"]["mean"]
            astar_explored = explored_cmp["astar"]["mean"]
            ratio = astar_explored / bfs_explored if bfs_explored > 0 else 1.0
            if ratio < 0.8:
                recs.append(f"A* explored {ratio * 100:.0f}% of the nodes BFS explored; "
                            "prefer A* for large or complex mazes.")
            else:
                recs.append("A* explored nearly as many nodes as BFS on this maze; "
                            "BFS is sufficient for mazes of this size and structure.")

        fastest = min(solved, key=lambda n: time_stats[n]["mean_seconds"])
        recs.append(f"Fastest average search time on this maze: {fastest}.")
        return recs


class ComplexityAnalyzer:
    """Scores maze complexity from path length, branch points and dead ends."""

    DEFAULT_WEIGHTS = {"path_length": 1.0, "branch_points": 0.5, "dead_ends": 0.5}
    DIFFICULTY_THRESHOLDS = ((50.0, "easy"), (150.0, "medium"), (400.0, "hard"))

    def __init__(self, scoring_weights=None):
        self.scoring_weights = dict(self.DEFAULT_WEIGHTS)
        if scoring_weights:
            for key, value in scoring_weights.items():
                if key in self.scoring_weights:
                    self.scoring_weights[key] = float(value)

    def analyze(self, maze_matrix, start_point=None, end_point=None):
        """Return a complexity report dict with score, statistics and difficulty level."""
        try:
            validate_maze_array(maze_matrix)
            open_mask = maze_matrix == 0
            if not open_mask.any():
                raise ValueError("maze has no open paths")
            start = (normalize_point(start_point, "start_point") if start_point is not None
                     else [int(v) for v in np.argwhere(open_mask)[0]])
            end = (normalize_point(end_point, "end_point") if end_point is not None
                   else [int(v) for v in np.argwhere(open_mask)[-1]])
            check_open_point(maze_matrix, start, "start_point")
            check_open_point(maze_matrix, end, "end_point")
        except (TypeError, ValueError) as exc:
            return {"success": False, "error": str(exc), "complexity_score": 0.0,
                    "path_length": 0, "branch_points": 0, "dead_ends": 0, "difficulty_level": None}

        branch_points = 0
        dead_ends = 0
        for row, col in np.argwhere(open_mask):
            degree = len(open_neighbors(maze_matrix, int(row), int(col)))
            if degree >= 3:
                branch_points += 1
            elif degree == 1:
                dead_ends += 1

        result = BFSSolver().solve(maze_matrix, start, end)
        path_length = result["path_length"]
        w = self.scoring_weights
        score = round(w["path_length"] * path_length
                      + w["branch_points"] * branch_points
                      + w["dead_ends"] * dead_ends, 2)
        difficulty = "expert"
        for threshold, label in self.DIFFICULTY_THRESHOLDS:
            if score < threshold:
                difficulty = label
                break

        return {
            "success": True,
            "error": None,
            "complexity_score": float(score),
            "path_length": int(path_length),
            "path_found": bool(result["found_solution"]),
            "branch_points": int(branch_points),
            "dead_ends": int(dead_ends),
            "open_cells": int(open_mask.sum()),
            "difficulty_level": difficulty,
            "start_point": start,
            "end_point": end,
        }

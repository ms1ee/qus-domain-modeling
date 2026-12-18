"""Algorithm benchmarking, comparison reports and maze complexity analysis."""

from datetime import datetime

import numpy as np

from algorithms.bfs_solver import solve_bfs
from algorithms.common import is_integer, normalize_algorithm, parse_coordinate
from config import DEFAULT_ITERATIONS, DIFFICULTY_LEVELS, PATH, SOLVER_ALGORITHMS
from maze_validator import MazeValidator
from path_finder import PathFinder

DISPLAY_NAMES = {"dfs": "DFS", "bfs": "BFS", "astar": "A*"}

CHARACTERISTICS = {
    "dfs": "stack-based, low memory; does not guarantee the shortest path",
    "bfs": "queue-based; guarantees the shortest path, explores broadly",
    "astar": "heuristic-guided; guarantees the shortest path with fewer expansions",
}

USE_WHEN = {
    "dfs": "Recommended use for DFS (dfs): when any valid path is enough and memory is limited.",
    "bfs": "Recommended use for BFS (bfs): when you need the shortest path on a small or multi-path maze.",
    "astar": "Recommended use for A* (astar): when you need the shortest path on a large or complex maze.",
}


def _display(name):
    """Return 'Display (identifier)' for an algorithm name, e.g. 'A* (astar)'."""
    return f"{DISPLAY_NAMES.get(name, str(name))} ({name})"


class PerformanceAnalyzer:
    """Benchmarks pathfinding algorithms and evaluates maze complexity."""

    def __init__(self, iterations=DEFAULT_ITERATIONS):
        self.iterations = iterations
        self._validator = MazeValidator()

    def compare_algorithms(self, maze_matrix, start_point, end_point, algorithms, iterations):
        """Run each algorithm several times and build a comparison report.

        Args:
            maze_matrix: 2-D maze array.
            start_point: [row, col].
            end_point: [row, col].
            algorithms: list of algorithm names, e.g. ["dfs", "bfs", "astar"].
            iterations: number of timed runs per algorithm (>= 1).

        Returns:
            dict with success, results (per-algorithm statistics), comparison
            (tables and winners), recommendations (non-empty list[str]),
            recommendation (str, the overall recommendation), recommended_algorithm
            (str or None), generated_at, iterations and error (str or None).
        """
        report = {
            "success": False,
            "results": {},
            "comparison": {},
            "recommendations": [],
            "recommendation": "",
            "recommended_algorithm": None,
            "generated_at": datetime.now().isoformat(timespec="seconds"),
            "iterations": None,
            "error": None,
        }
        try:
            if not isinstance(algorithms, (list, tuple)) or not algorithms:
                raise ValueError(
                    "algorithms must be a non-empty list, e.g. ['dfs', 'bfs', 'astar']."
                )
            if not is_integer(iterations) or iterations < 1:
                raise ValueError(f"iterations must be a positive integer, got {iterations!r}.")
            names = []
            for algo in algorithms:
                name = normalize_algorithm(algo, SOLVER_ALGORITHMS)
                if name not in names:
                    names.append(name)
            errors = self._validator.validate_for_search(maze_matrix, start_point, end_point)
            if not errors["valid"]:
                raise ValueError("; ".join(errors["error_messages"]))

            finder = PathFinder()
            for name in names:
                report["results"][name] = self._benchmark(
                    finder, name, maze_matrix, start_point, end_point, int(iterations)
                )
            report["comparison"] = _build_comparison(report["results"])
            report["recommendations"] = _build_recommendations(
                report["results"], report["comparison"]
            )
            best = report["comparison"]["best"]
            report["recommended_algorithm"] = best
            report["recommendation"] = (
                f"Recommended algorithm: {_display(best)}." if best
                else report["recommendations"][0]
            )
            report.update(success=True, iterations=int(iterations))
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
            report["recommendations"] = [
                f"Comparison could not run: {exc}. Correct the inputs and retry; "
                "use valid open start and end cells in a 2-D 0/1 maze."
            ]
            report["recommendation"] = report["recommendations"][0]
        return report

    def evaluate_complexity(self, maze_matrix, start_point=None, end_point=None):
        """Evaluate maze complexity.

        If endpoints are omitted, the top-left-most open cell is the start and
        the bottom-right-most open cell is the end.

        Returns:
            dict with success, complexity_score (0-100 float), path_length,
            branch_point_count, dead_end_count, open_cell_count,
            difficulty_level (str) and error (str or None).
        """
        report = {
            "success": False,
            "complexity_score": 0.0,
            "path_length": 0,
            "branch_point_count": 0,
            "dead_end_count": 0,
            "open_cell_count": 0,
            "difficulty_level": None,
            "error": None,
        }
        try:
            problems = self._validator.check_format(maze_matrix)
            if problems:
                raise ValueError("; ".join(problems))
            maze = maze_matrix.astype(np.uint8)
            open_mask = maze == PATH
            open_count = int(np.count_nonzero(open_mask))
            if open_count == 0:
                raise ValueError("maze contains no open (0) cells.")

            if start_point is None or end_point is None:
                start, end = _default_endpoints(open_mask)
            else:
                start = parse_coordinate(start_point, "start_point")
                end = parse_coordinate(end_point, "end_point")
                errors = self._validator.validate_for_search(maze, list(start), list(end))
                if not errors["valid"]:
                    raise ValueError("; ".join(errors["error_messages"]))

            padded = np.pad(open_mask.astype(np.int32), 1)
            neighbor_count = (
                padded[:-2, 1:-1]
                + padded[2:, 1:-1]
                + padded[1:-1, :-2]
                + padded[1:-1, 2:]
            )[open_mask]
            dead_ends = int(np.count_nonzero(neighbor_count == 1))
            branches = int(np.count_nonzero(neighbor_count >= 3))

            path_result = solve_bfs(maze, start, end)
            path_length = int(path_result["path_length"])

            path_factor = min(1.0, 2.5 * path_length / open_count)
            dead_factor = min(1.0, 4.0 * dead_ends / open_count)
            branch_factor = min(1.0, 4.0 * branches / open_count)
            score = round(100.0 * (0.5 * path_factor + 0.25 * dead_factor + 0.25 * branch_factor), 2)

            report.update(
                success=True,
                complexity_score=float(score),
                path_length=path_length,
                branch_point_count=branches,
                dead_end_count=dead_ends,
                open_cell_count=open_count,
                difficulty_level=_difficulty_label(score),
            )
        except (TypeError, ValueError) as exc:
            report["error"] = str(exc)
        return report


def _default_endpoints(open_mask):
    coords = np.argwhere(open_mask)
    keys = [(int(r) + int(c), int(r), int(c)) for r, c in coords]
    start_key = min(keys)
    end_key = max(keys)
    return (start_key[1], start_key[2]), (end_key[1], end_key[2])


def _difficulty_label(score):
    for upper, label in DIFFICULTY_LEVELS:
        if score < upper:
            return label
    return DIFFICULTY_LEVELS[-1][1]


def _benchmark(finder, name, maze, start, end, iterations):
    times = []
    explored = []
    last = None
    for _ in range(iterations):
        last = finder.solve(name, maze, start, end)
        times.append(last["search_time"])
        explored.append(last["explored_nodes_count"])
    return {
        "algorithm": name,
        "iterations": iterations,
        "found_solution": bool(last["found_solution"]),
        "path_length": int(last["path_length"]),
        "explored_nodes_count": int(last["explored_nodes_count"]),
        "avg_search_time": sum(times) / len(times),
        "min_search_time": min(times),
        "max_search_time": max(times),
        "avg_explored_nodes": sum(explored) / len(explored),
    }


def _build_comparison(results):
    found = [name for name, res in results.items() if res["found_solution"]]
    comparison = {
        "found_by": found,
        "time_table": {n: r["avg_search_time"] for n, r in results.items()},
        "explored_table": {n: r["avg_explored_nodes"] for n, r in results.items()},
        "path_length_table": {n: r["path_length"] for n, r in results.items()},
        "fastest": None,
        "fewest_explored": None,
        "shortest_path": None,
        "best": None,
    }
    if found:
        comparison["fastest"] = min(found, key=lambda n: results[n]["avg_search_time"])
        comparison["fewest_explored"] = min(found, key=lambda n: results[n]["avg_explored_nodes"])
        comparison["shortest_path"] = min(results[n]["path_length"] for n in found)
        comparison["best"] = min(
            found,
            key=lambda n: (
                results[n]["path_length"],
                results[n]["avg_explored_nodes"],
                results[n]["avg_search_time"],
            ),
        )
    return comparison


def _build_recommendations(results, comparison):
    found = comparison["found_by"]
    recs = []

    # One status line and one recommended-use line per compared algorithm.
    for name, res in results.items():
        status = "found a path" if res["found_solution"] else "found no path"
        recs.append(
            f"{_display(name)} {status} with path length {res['path_length']}, "
            f"explored about {res['avg_explored_nodes']:.1f} nodes and took "
            f"{res['avg_search_time']:.6f}s on average; {CHARACTERISTICS.get(name, '')}."
        )
        recs.append(USE_WHEN.get(name, f"Recommended use for {_display(name)}."))

    if not found:
        recs.append(
            "No algorithm found a path. Check that start_point and end_point are open "
            "cells in the same connected region."
        )
        return recs

    optimal = comparison["shortest_path"]
    if "dfs" in results and results["dfs"]["found_solution"]:
        dfs_len = results["dfs"]["path_length"]
        if optimal and dfs_len > optimal:
            excess = 100.0 * (dfs_len - optimal) / optimal
            recs.append(
                f"DFS path is {excess:.1f}% longer than the optimal length {optimal}; "
                "use BFS or A* when the shortest path matters."
            )
        else:
            recs.append(
                "DFS found an optimal-length path on this maze, but it does not guarantee "
                "this in general; use DFS when any valid path is enough."
            )

    if "bfs" in results and "astar" in results and results["bfs"]["found_solution"] \
            and results["astar"]["found_solution"]:
        bfs_explored = results["bfs"]["avg_explored_nodes"]
        astar_explored = results["astar"]["avg_explored_nodes"]
        if bfs_explored > 0:
            ratio = astar_explored / bfs_explored
            if ratio < 0.8:
                recs.append(
                    f"A* (astar) explored {ratio * 100:.1f}% of the nodes BFS (bfs) explored; "
                    "prefer A* (astar) for large or complex mazes."
                )
            else:
                recs.append(
                    f"A* (astar) explored {ratio * 100:.1f}% of the nodes BFS (bfs) explored "
                    "on this maze; BFS (bfs) is sufficient for small mazes."
                )

    if "astar" in found:
        recs.append("Recommended algorithm for optimal paths: A* (astar).")
    elif "bfs" in found:
        recs.append("Recommended algorithm for optimal paths: BFS (bfs).")
    else:
        recs.append(
            "No optimal-path algorithm (BFS or A*) was run; include them to find shortest paths."
        )

    recs.append(f"Recommended algorithm: {_display(comparison['best'])}.")
    recs.append(f"Fastest algorithm on this maze: {_display(comparison['fastest'])}.")
    return [rec for rec in recs if rec]


def format_comparison_report(report):
    """Render a compare_algorithms report as a readable text table."""
    if not report.get("success"):
        return f"Comparison failed: {report.get('error')}"
    lines = [
        f"Performance comparison ({report['iterations']} iterations) "
        f"generated at {report['generated_at']}",
        f"{'algorithm':<10}{'found':<8}{'path_len':>10}{'explored':>12}{'avg_time(s)':>16}",
    ]
    for name, res in report["results"].items():
        lines.append(
            f"{DISPLAY_NAMES.get(name, name):<10}{str(res['found_solution']):<8}"
            f"{res['path_length']:>10}{res['avg_explored_nodes']:>12.1f}"
            f"{res['avg_search_time']:>16.6f}"
        )
    lines.append("Recommendations:")
    lines.extend(f"  - {rec}" for rec in report["recommendations"])
    return "\n".join(lines)

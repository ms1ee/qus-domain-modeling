"""Example driver: generate, solve, validate, analyze, and save a maze."""

from __future__ import annotations

import sys

from config import Config
from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import ComplexityEvaluator, PerformanceAnalyzer


def run_demo(output_path: str = "maze_demo.json") -> int:
    """Run an end-to-end demonstration. Returns a process exit code."""
    generator = MazeGenerator(seed=2024)
    result = generator.generate("dfs", Config.default_size)
    if not result["success"]:
        print(f"Generation failed: {result['error']}")
        return 1

    maze = result["maze_matrix"]
    start = result["start_point"]
    end = result["end_point"]
    print(f"Generated {maze.shape[0]}x{maze.shape[1]} maze in {result['generation_time']:.6f} s")
    print(f"Start: {start}  End: {end}")

    validation = MazeValidator().validate(maze, start, end)
    print(f"Validation passed: {validation['valid']}")

    finder = PathFinder()
    for name in Config.default_algorithms:
        solution = finder.solve(name, maze, start, end)
        if solution["error"]:
            print(f"{name}: error {solution['error']}")
            continue
        print(
            f"{name}: found={solution['found_solution']} length={solution['path_length']} "
            f"explored={solution['explored_nodes_count']} time={solution['search_time']:.6f} s"
        )

    analyzer = PerformanceAnalyzer(iterations=Config.default_iterations)
    report = analyzer.compare_algorithms(maze, start, end)
    if report["success"]:
        print(report["report_text"])
        for rec in report["recommendations"]:
            print(f"- {rec}")
    else:
        print(f"Performance analysis failed: {report['error']}")

    complexity = ComplexityEvaluator().evaluate(maze)
    if complexity["success"]:
        print(
            f"Complexity: score={complexity['complexity_score']} level={complexity['difficulty_level']} "
            f"path_length={complexity['path_length']} branch_points={complexity['branch_points']} "
            f"dead_ends={complexity['dead_ends']}"
        )

    saved = DataManager().save_maze(maze, output_path)
    if saved["success"]:
        print(f"Saved maze to {saved['file_path']} ({saved['file_size']} bytes)")
    else:
        print(f"Save failed: {saved['error']}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run_demo())

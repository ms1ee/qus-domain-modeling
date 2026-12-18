"""Command-line demonstration of the maze generation and solving system."""

from __future__ import annotations

import os
import sys
from typing import List, Optional

from config import Config
from maze_generator import MazeGenerator
from maze_validator import MazeValidator
from path_finder import PathFinder
from utils.data_manager import DataManager
from utils.performance import ComplexityEvaluator, PerformanceAnalyzer


def run_demo(output_dir: str = "mazes") -> int:
    """Generate, validate, solve, analyse and save a sample maze."""
    config = Config()
    generator = MazeGenerator()
    validator = MazeValidator()
    finder = PathFinder(astar_heuristic=config.get("astar_heuristic", "manhattan"))

    generated = generator.generate(
        config.get("default_algorithm", "dfs"),
        config.get("default_maze_size", 21),
        config.get("default_start_point", [0, 0]),
        seed=config.get("random_seed"),
    )
    if not generated["success"]:
        print(f"Generation failed: {generated['error']}")
        return 1

    maze = generated["maze_matrix"]
    start = generated["start_point"]
    end = generated["end_point"]
    print(f"Generated {maze.shape[0]}x{maze.shape[1]} maze in "
          f"{generated['generation_time']:.6f} s; start={start}, end={end}")

    validation = validator.validate(maze, start, end)
    print(f"Validation: valid={validation['valid']} errors={validation['error_messages']}")

    for algorithm in ("dfs", "bfs", "astar"):
        result = finder.solve(algorithm, maze, start, end)
        if result["error"]:
            print(f"{algorithm}: error: {result['error']}")
            continue
        print(f"{algorithm}: found={result['found_solution']} "
              f"length={result['path_length']} explored={result['explored_nodes_count']} "
              f"time={result['search_time']:.6f} s")

    analysis = PerformanceAnalyzer().compare_algorithms(
        maze, start, end, ["dfs", "bfs", "astar"], config.get("performance_iterations", 5)
    )
    if analysis["success"]:
        for line in analysis["recommendations"]:
            print(f"- {line}")
    else:
        print(f"Performance analysis failed: {analysis['error']}")

    complexity = ComplexityEvaluator().evaluate(maze)
    if complexity["success"]:
        print(f"Complexity: score={complexity['complexity_score']} "
              f"level={complexity['difficulty_level']} "
              f"branches={complexity['branch_points']} dead_ends={complexity['dead_ends']}")

    save_path = os.path.join(output_dir, "demo_maze.npy")
    saved = DataManager().save_maze(maze, save_path, {
        "size": [maze.shape[0], maze.shape[1]],
        "algorithm": generated["algorithm"],
        "start_point": start,
        "end_point": end,
    })
    if saved["success"]:
        print(f"Saved maze to {saved['file_path']} ({saved['file_size_bytes']} bytes)")
    else:
        print(f"Save failed: {saved['error']}")
    return 0


def main(argv: Optional[List[str]] = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    output_dir = args[0] if args else "mazes"
    return run_demo(output_dir)


if __name__ == "__main__":
    sys.exit(main())

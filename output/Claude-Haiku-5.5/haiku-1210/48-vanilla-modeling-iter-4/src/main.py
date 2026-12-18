"""Command-line demonstration of the maze generation, solving and analysis pipeline."""
from __future__ import annotations

import os

from maze_generator import MazeGenerator
from path_finder import PathFinder
from maze_validator import MazeValidator
from utils.data_manager import MazeDataManager
from utils.performance import MazeComplexityEvaluator, PerformanceAnalyzer


def run_demo(output_dir: str = os.path.join("evaluation", "outputs")) -> None:
    """Generate, validate, solve, analyse and save one maze per algorithm."""
    generator = MazeGenerator(seed=42)
    finder = PathFinder()
    validator = MazeValidator()
    manager = MazeDataManager()
    analyzer = PerformanceAnalyzer()
    evaluator = MazeComplexityEvaluator()

    for algorithm in ("dfs", "prim"):
        generated = generator.generate(algorithm, 21, [0, 0])
        if not generated["success"]:
            print(f"generation failed: {generated['error']}")
            continue
        maze = generated["maze_matrix"]
        start, end = generated["start_point"], generated["end_point"]
        print(f"[{algorithm}] shape={maze.shape} start={start} end={end} "
              f"time={generated['generation_time']:.6f}s")

        validation = validator.validate(maze, start, end)
        print(f"  validation valid={validation['valid']} errors={validation['error_messages']}")

        for solver in ("dfs", "bfs", "astar"):
            solved = finder.solve(solver, maze, start, end)
            print(f"  {solver}: length={solved['path_length']} "
                  f"explored={solved['explored_nodes_count']} "
                  f"time={solved['search_time']:.6f}s")

        report = analyzer.compare_algorithms(maze, start, end, ["dfs", "bfs", "astar"], 3)
        for line in report["recommendations"]:
            print(f"  recommendation: {line}")

        complexity = evaluator.evaluate(maze, start, end)
        print(f"  complexity: score={complexity['complexity_score']} "
              f"difficulty={complexity['difficulty_level']}")

        saved = manager.save_maze(
            maze, os.path.join(output_dir, f"maze_{algorithm}.npy"),
            {"generation_algorithm": algorithm, "custom_fields": {"seed": 42}},
        )
        print(f"  save: {saved['save_status']} size={saved['file_size']} bytes")


if __name__ == "__main__":
    run_demo()
